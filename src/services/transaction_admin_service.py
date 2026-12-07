"""CRUD des transactions (Administrateur, FRAUD-31).

- Mêmes règles de validation que l'import (`validate_records`) + validateur $jsonSchema MongoDB.
- `transaction_id` n'est jamais modifiable (clé de la synchronisation Neo4j, décision n°5).
- Modification → `synced=False` : la synchronisation (Membre B) la reprojettera dans Neo4j.
- Suppression → MongoDB seulement ; le nœud reste dans Neo4j tant que le graphe n'est pas resynchronisé
  (avertissement retourné, décision n°15).
- Modification et suppression exigent `confirm=True` ; chaque écriture est tracée dans `audit_logs`.
- Les alertes ne sont jamais modifiées (résultats d'analyse) : on signale seulement celles qui sont concernées.
"""
from datetime import datetime

from pymongo.errors import DuplicateKeyError, WriteError

from src.alerts.repository import alerts_referencing_transaction
from src.audit import repository as audit
from src.ingestion.validator import REQUIRED_FIELDS, validate_records
from src.services.access import ADMIN_ONLY, require_user
from src.transactions import repository as tx_repo

EDITABLE_FIELDS = [f for f in REQUIRED_FIELDS if f != "transaction_id"] + ["channel", "ip_country"]
PAGE_SIZE = 50

WARN_SYNC = ("Le graphe Neo4j doit être resynchronisé : la transaction est marquée « non synchronisée » "
             "et sera reprise à la prochaine synchronisation.")
WARN_DELETE_GRAPH = ("Cette transaction avait déjà été synchronisée : elle reste présente dans Neo4j "
                     "tant que le graphe n'a pas été nettoyé et resynchronisé.")


class TransactionValidationError(ValueError):
    """Saisie invalide ; `errors` = [{line, field, message}] comme pour l'import."""

    def __init__(self, errors: list[dict]):
        self.errors = errors
        super().__init__(" ; ".join(f"{e['field'] or 'transaction'} : {e['message']}" for e in errors))


class ConfirmationRequired(Exception):
    """Action sensible non confirmée ; `impact` décrit ce qui sera touché."""

    def __init__(self, impact: dict):
        self.impact = impact
        super().__init__("Confirmation requise avant de modifier ou supprimer cette transaction.")


class TransactionNotFound(LookupError):
    pass


def _flat(doc: dict) -> dict:
    """Document stocké → enregistrement « à plat » (format accepté par validate_records)."""
    record = {k: doc.get(k) for k in REQUIRED_FIELDS}
    for key in ("channel", "ip_country"):
        value = (doc.get("context") or {}).get(key)
        if value:
            record[key] = value
    return record


def _validate(record: dict, existing_ids=frozenset()) -> dict:
    result = validate_records([record], existing_ids=existing_ids, first_line=1)
    if result.errors:
        raise TransactionValidationError(result.errors)
    return result.valid[0]


def _require_found(db, transaction_id: str) -> dict:
    doc = tx_repo.get(db, str(transaction_id or "").strip())
    if doc is None:
        raise TransactionNotFound(f"Transaction « {transaction_id} » introuvable.")
    return doc


# --- Lecture ----------------------------------------------------------------------
def search_transactions(db, actor, filters: dict | None = None, page: int = 1,
                        page_size: int = PAGE_SIZE) -> tuple[list[dict], int]:
    require_user(actor, *ADMIN_ONLY)
    query = tx_repo.build_query(**(filters or {}))
    return tx_repo.search(db, query, limit=page_size, skip=(max(1, page) - 1) * page_size)


def get_transaction(db, actor, transaction_id: str) -> dict:
    require_user(actor, *ADMIN_ONLY)
    return _require_found(db, transaction_id)


def impact(db, actor, transaction_id: str) -> dict:
    """Ce qu'une modification ou une suppression touchera : alertes citant la transaction, état de synchro."""
    require_user(actor, *ADMIN_ONLY)
    doc = _require_found(db, transaction_id)
    return {"transaction_id": doc["transaction_id"], "synced": bool(doc.get("synced")),
            "alert_ids": alerts_referencing_transaction(db, doc["transaction_id"])}


# --- Écritures --------------------------------------------------------------------
def create_transaction(db, actor, record: dict, now: datetime | None = None) -> dict:
    require_user(actor, *ADMIN_ONLY)
    now = now or datetime.now()
    tid = str(record.get("transaction_id") or "").strip().upper()
    record = {**record, "transaction_id": tid}
    existing = {tid} if tid and tx_repo.get(db, tid) else frozenset()
    clean = _validate(record, existing)
    doc = {**clean, "synced": False, "created_by": actor.username, "created_at": now}
    try:
        tx_repo.insert(db, doc)
    except DuplicateKeyError as exc:
        raise TransactionValidationError([{"line": 1, "field": "transaction_id",
                                           "message": "Transaction déjà présente en base"}]) from exc
    except WriteError as exc:  # validateur $jsonSchema côté MongoDB
        raise TransactionValidationError([{"line": 1, "field": "",
                                           "message": "Refusée par le validateur MongoDB"}]) from exc
    audit.log_event(db, audit.TRANSACTION_CREATE, actor.username, tid, details={"after": clean}, now=now)
    return {"transaction": tx_repo.get(db, tid), "warnings": [WARN_SYNC]}


def update_transaction(db, actor, transaction_id: str, changes: dict, confirm: bool = False,
                       now: datetime | None = None) -> dict:
    require_user(actor, *ADMIN_ONLY)
    now = now or datetime.now()
    current = _require_found(db, transaction_id)
    tid = current["transaction_id"]
    unknown = set(changes) - set(EDITABLE_FIELDS)
    if unknown:
        raise TransactionValidationError([{"line": 1, "field": f, "message": "Champ non modifiable"}
                                          for f in sorted(unknown)])
    before = _flat(current)
    merged = {**before, **changes, "transaction_id": tid}
    clean = _validate(merged)  # pas de contrôle de doublon : même identifiant

    after = _flat(clean)
    diff = {k: {"before": before.get(k), "after": after.get(k)}
            for k in sorted(set(before) | set(after)) if before.get(k) != after.get(k)}
    if not diff:
        return {"transaction": current, "changed": {}, "alert_ids": [], "warnings": ["Aucune modification."]}

    info = impact(db, actor, tid)
    if not confirm:
        raise ConfirmationRequired(info)

    set_fields = {**clean, "synced": False, "updated_by": actor.username, "updated_at": now}
    unset = [] if "context" in clean else ["context"]
    try:
        tx_repo.update(db, tid, set_fields, unset)
    except WriteError as exc:
        raise TransactionValidationError([{"line": 1, "field": "",
                                           "message": "Refusée par le validateur MongoDB"}]) from exc
    audit.log_event(db, audit.TRANSACTION_UPDATE, actor.username, tid,
                    details={"changes": diff, "alert_ids": info["alert_ids"]}, now=now)
    return {"transaction": tx_repo.get(db, tid), "changed": diff, "alert_ids": info["alert_ids"],
            "warnings": _alert_warnings(info["alert_ids"]) + [WARN_SYNC]}


def delete_transaction(db, actor, transaction_id: str, confirm: bool = False, now: datetime | None = None) -> dict:
    require_user(actor, *ADMIN_ONLY)
    now = now or datetime.now()
    current = _require_found(db, transaction_id)
    tid = current["transaction_id"]
    info = impact(db, actor, tid)
    if not confirm:
        raise ConfirmationRequired(info)
    tx_repo.delete(db, tid)
    audit.log_event(db, audit.TRANSACTION_DELETE, actor.username, tid,
                    details={"before": _flat(current), "was_synced": info["synced"],
                             "alert_ids": info["alert_ids"]}, now=now)
    warnings = _alert_warnings(info["alert_ids"])
    if info["synced"]:
        warnings.append(WARN_DELETE_GRAPH)
    return {"transaction_id": tid, "alert_ids": info["alert_ids"], "warnings": warnings}


def _alert_warnings(alert_ids: list[str]) -> list[str]:
    if not alert_ids:
        return []
    return [f"{len(alert_ids)} alerte(s) citent cette transaction ({', '.join(alert_ids[:10])}"
            f"{'…' if len(alert_ids) > 10 else ''}) : elles ne sont pas modifiées ; "
            "relancez une analyse pour obtenir des résultats à jour."]
