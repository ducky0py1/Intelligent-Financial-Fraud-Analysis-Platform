"""Journal d'audit (`audit_logs`) : qui a fait quoi, quand, avec quel résultat.

Ne jamais y écrire de mot de passe, d'empreinte de mot de passe ni de secret.
"""
from datetime import datetime

from config import settings

# Actions journalisées
LOGIN_SUCCESS = "login.success"
LOGIN_FAILURE = "login.failure"
LOGOUT = "logout"
SESSION_ENDED = "session.ended"
USER_CREATE = "user.create"
USER_UPDATE = "user.update"
TRANSACTION_CREATE = "transaction.create"
TRANSACTION_UPDATE = "transaction.update"
TRANSACTION_DELETE = "transaction.delete"

MAX_TARGET_LENGTH = 64


def log_event(db, action: str, actor: str, target: str | None = None, success: bool = True,
              details: dict | None = None, now: datetime | None = None) -> None:
    db[settings.COL_AUDIT].insert_one({
        "timestamp": now or datetime.now(),
        "action": action,
        "actor": str(actor)[:MAX_TARGET_LENGTH],
        "target": None if target is None else str(target)[:MAX_TARGET_LENGTH],
        "success": bool(success),
        "details": details or {},
    })


def list_events(db, action: str | None = None, actor: str | None = None, limit: int = 200) -> list[dict]:
    query = {}
    if action:
        query["action"] = action
    if actor:
        query["actor"] = actor
    return list(db[settings.COL_AUDIT].find(query, {"_id": 0}).sort("timestamp", -1).limit(limit))
