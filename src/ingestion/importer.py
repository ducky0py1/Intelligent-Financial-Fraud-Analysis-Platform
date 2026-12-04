"""Import des transactions (Administrateur) : lecture → validation → insertion MongoDB.

Règle (décision n°4) : REJET COMPLET du fichier si une seule erreur ; rien n'est inséré.
Le résumé retourné est le format d'entrée du futur PDF d'import (bonus) :
    {import_id, filename, status, read, inserted, rejected, errors:[{line, field, message}], imported_at}
"""
import io
import json
from datetime import datetime

import pandas as pd
from pymongo.errors import BulkWriteError, PyMongoError

from config import settings
from src.db.ids import next_id
from src.ingestion.validator import validate_records
from src.services.access import ADMIN_ONLY, require_role

MAX_LOGGED_ERRORS = 50
MAX_FILE_BYTES = 20 * 1024 * 1024


class ImportReadError(Exception):
    """Fichier illisible ou format non supporté."""


def read_records(source, filename: str) -> tuple[list[dict], int]:
    """Lit un CSV ou un JSON. Retourne (enregistrements, numéro de la 1re ligne de données)."""
    raw = source.read() if hasattr(source, "read") else open(source, "rb").read()
    if isinstance(raw, str):
        raw = raw.encode("utf-8")
    if len(raw) > MAX_FILE_BYTES:
        raise ImportReadError("Fichier trop volumineux (maximum 20 Mo)")
    name = filename.lower()
    try:
        if name.endswith(".csv"):
            df = pd.read_csv(io.BytesIO(raw), dtype=str, keep_default_na=False, encoding="utf-8-sig")
            return df.to_dict(orient="records"), 2
        if name.endswith(".json"):
            data = json.loads(raw.decode("utf-8-sig"))
            if isinstance(data, dict):
                data = data.get("transactions", [])
            if not isinstance(data, list) or not all(isinstance(r, dict) for r in data):
                raise ImportReadError("Le JSON doit contenir une liste d'objets (transactions)")
            return data, 1
    except ImportReadError:
        raise
    except Exception as exc:
        raise ImportReadError(f"Fichier illisible : {type(exc).__name__}") from exc
    raise ImportReadError("Format non supporté (extensions acceptées : .csv, .json)")


def _summary(import_id, filename, status, read, inserted, errors, now) -> dict:
    rejected = len({e["line"] for e in errors}) if status == "rejected" else 0
    return {"import_id": import_id, "filename": filename, "status": status, "read": read,
            "inserted": inserted, "rejected": rejected, "errors": errors, "imported_at": now}


def import_transactions(db, source, filename: str, role: str, now: datetime | None = None) -> dict:
    """Importe un fichier. `status` ∈ accepted / rejected / failed."""
    require_role(role, *ADMIN_ONLY)
    now = now or datetime.now()
    collection = db[settings.COL_TRANSACTIONS]
    try:
        import_id = next_id(db, "imports", "IMP")
        try:
            records, first_line = read_records(source, filename)
        except ImportReadError as exc:
            summary = _summary(import_id, filename, "rejected", 0, 0,
                               [{"line": 0, "field": "", "message": str(exc)}], now)
            summary["rejected"] = 0
            _log(db, summary)
            return summary

        ids = [str(r.get("transaction_id", "")).strip() for r in records]
        existing = {d["transaction_id"] for d in
                    collection.find({"transaction_id": {"$in": ids}}, {"transaction_id": 1})}
        result = validate_records(records, existing_ids=existing, first_line=first_line)

        if result.errors or not records:
            errors = result.errors or [{"line": 0, "field": "", "message": "Le fichier ne contient aucune transaction"}]
            summary = _summary(import_id, filename, "rejected", len(records), 0, errors, now)
            _log(db, summary)
            return summary

        docs = [{**d, "synced": False, "import_id": import_id, "imported_at": now} for d in result.valid]
        try:
            collection.insert_many(docs, ordered=True)
        except BulkWriteError:
            # Course improbable (doublon créé entre la validation et l'insertion) : on annule ce lot
            collection.delete_many({"import_id": import_id})
            summary = _summary(import_id, filename, "rejected", len(records), 0,
                               [{"line": 0, "field": "transaction_id",
                                 "message": "Doublon détecté pendant l'insertion : import annulé"}], now)
            _log(db, summary)
            return summary
        summary = _summary(import_id, filename, "accepted", len(records), len(docs), [], now)
        _log(db, summary)
        return summary
    except PyMongoError as exc:
        return {"import_id": None, "filename": filename, "status": "failed", "read": 0, "inserted": 0,
                "rejected": 0, "imported_at": now,
                "errors": [{"line": 0, "field": "",
                            "message": f"MongoDB indisponible ({type(exc).__name__}). Rien n'a été inséré."}]}


def _log(db, summary: dict) -> None:
    """Journalise chaque import (lues / insérées / rejetées)."""
    entry = {k: v for k, v in summary.items() if k != "errors"}
    entry["errors_sample"] = summary["errors"][:MAX_LOGGED_ERRORS]
    entry["errors_total"] = len(summary["errors"])
    db[settings.COL_IMPORTS].insert_one(entry)
