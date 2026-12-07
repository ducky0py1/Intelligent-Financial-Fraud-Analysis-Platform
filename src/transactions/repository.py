"""Accès MongoDB aux transactions pour l'administration (recherche et écritures unitaires).

Toutes les valeurs saisies passent dans des filtres paramétrés ; les recherches par préfixe
échappent le texte (`re.escape`) avant de construire l'expression régulière.
"""
import re
from datetime import datetime

from config import settings

SORT = [("timestamp", -1), ("transaction_id", 1)]


def _col(db):
    return db[settings.COL_TRANSACTIONS]


def build_query(transaction_id: str | None = None, account: str | None = None, device_id: str | None = None,
                beneficiary_id: str | None = None, date_from: datetime | None = None,
                date_to: datetime | None = None, transaction_types=None, statuses=None,
                synced: bool | None = None) -> dict:
    """Filtres combinables ; un filtre vide est ignoré. `account` = émetteur OU récepteur."""
    query: dict = {}
    if transaction_id and transaction_id.strip():
        query["transaction_id"] = {"$regex": "^" + re.escape(transaction_id.strip().upper())}
    if account and account.strip():
        acc = account.strip().upper()
        query["$or"] = [{"sender_account": acc}, {"receiver_account": acc}]
    if device_id and device_id.strip():
        query["device_id"] = device_id.strip().upper()
    if beneficiary_id and beneficiary_id.strip():
        query["beneficiary_id"] = beneficiary_id.strip().upper()
    if date_from or date_to:
        query["timestamp"] = {k: v for k, v in (("$gte", date_from), ("$lte", date_to)) if v}
    if transaction_types:
        query["transaction_type"] = {"$in": list(transaction_types)}
    if statuses:
        query["status"] = {"$in": list(statuses)}
    if synced is not None:
        query["synced"] = synced
    return query


def search(db, query: dict, limit: int = 50, skip: int = 0) -> tuple[list[dict], int]:
    col = _col(db)
    total = col.count_documents(query)
    return list(col.find(query, {"_id": 0}).sort(SORT).skip(skip).limit(limit)), total


def get(db, transaction_id: str) -> dict | None:
    return _col(db).find_one({"transaction_id": transaction_id}, {"_id": 0})


def insert(db, doc: dict) -> None:
    _col(db).insert_one(dict(doc))


def update(db, transaction_id: str, set_fields: dict, unset_fields: list[str] = ()) -> None:
    change = {"$set": set_fields}
    if unset_fields:
        change["$unset"] = {f: "" for f in unset_fields}
    _col(db).update_one({"transaction_id": transaction_id}, change)


def delete(db, transaction_id: str) -> int:
    return _col(db).delete_one({"transaction_id": transaction_id}).deleted_count
