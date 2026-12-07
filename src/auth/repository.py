"""Accès MongoDB à la collection `users` (requêtes paramétrées, aucune logique métier)."""
from datetime import datetime

from pymongo import ReturnDocument

from config import settings

PUBLIC_FIELDS = {"_id": 0, "password_hash": 0}


def normalize_username(username) -> str:
    return str(username or "").strip().lower()


def _col(db):
    return db[settings.COL_USERS]


def get_user(db, username: str, with_hash: bool = False) -> dict | None:
    projection = {"_id": 0} if with_hash else PUBLIC_FIELDS
    return _col(db).find_one({"username": username}, projection)


def insert_user(db, doc: dict) -> None:
    _col(db).insert_one(dict(doc))


def count_users(db, query: dict) -> int:
    return _col(db).count_documents(query)


def register_failure(db, username: str) -> int:
    """Incrémente le compteur d'échecs et retourne sa nouvelle valeur (opération atomique)."""
    doc = _col(db).find_one_and_update({"username": username}, {"$inc": {"failed_attempts": 1}},
                                       projection={"failed_attempts": 1},
                                       return_document=ReturnDocument.AFTER)
    return int((doc or {}).get("failed_attempts", 0))


def lock_user(db, username: str, until: datetime) -> None:
    _col(db).update_one({"username": username}, {"$set": {"locked_until": until, "failed_attempts": 0}})


def register_success(db, username: str, now: datetime) -> None:
    _col(db).update_one({"username": username},
                        {"$set": {"last_login_at": now, "failed_attempts": 0, "locked_until": None}})


def list_users(db) -> list[dict]:
    return list(_col(db).find({}, PUBLIC_FIELDS).sort("username", 1))


def update_user(db, username: str, fields: dict) -> None:
    _col(db).update_one({"username": username}, {"$set": fields})
