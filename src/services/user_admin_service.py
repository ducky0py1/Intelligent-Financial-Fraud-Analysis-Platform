"""Gestion des utilisateurs par l'administrateur (FRAUD-31).

Règles : pas de suppression physique (désactivation) ; un administrateur ne peut ni se désactiver
ni changer son propre rôle ; le dernier administrateur actif ne peut pas être retiré.
Chaque modification est tracée dans `audit_logs` (jamais le mot de passe ni son empreinte).
"""
from datetime import datetime

from config import settings
from src.audit import repository as audit
from src.auth import repository as users
from src.auth.passwords import hash_password
from src.services import auth_service
from src.services.access import ADMIN_ONLY, require_user


class UserNotFound(LookupError):
    pass


class UserRuleViolation(ValueError):
    """Action refusée par une règle de gestion (auto-désactivation, dernier administrateur…)."""


def list_users(db, actor) -> list[dict]:
    require_user(actor, *ADMIN_ONLY)
    return users.list_users(db)


def create_user(db, actor, username, password, role, now: datetime | None = None) -> dict:
    return auth_service.create_user(db, actor, username, password, role, now=now)


def _target(db, username) -> dict:
    user = users.get_user(db, users.normalize_username(username))
    if user is None:
        raise UserNotFound(f"Utilisateur « {username} » introuvable.")
    return user


def _is_last_active_admin(db, user: dict) -> bool:
    return (user["role"] == settings.ROLE_ADMIN and user.get("active", False)
            and auth_service.count_active_admins(db) <= 1)


def change_role(db, actor, username, new_role, now: datetime | None = None) -> dict:
    require_user(actor, *ADMIN_ONLY)
    now = now or datetime.now()
    auth_service.validate_role(new_role)
    user = _target(db, username)
    if user["role"] == new_role:
        return user
    if user["username"] == actor.username:
        raise UserRuleViolation("Vous ne pouvez pas modifier votre propre rôle.")
    if _is_last_active_admin(db, user):
        raise UserRuleViolation("Impossible de retirer le dernier administrateur actif.")
    users.update_user(db, user["username"], {"role": new_role})
    audit.log_event(db, audit.USER_UPDATE, actor.username, user["username"],
                    details={"field": "role", "before": user["role"], "after": new_role}, now=now)
    return users.get_user(db, user["username"])


def set_active(db, actor, username, active: bool, now: datetime | None = None) -> dict:
    require_user(actor, *ADMIN_ONLY)
    now = now or datetime.now()
    user = _target(db, username)
    if bool(user.get("active")) == bool(active):
        return user
    fields = {"active": bool(active)}
    if active:
        fields.update({"failed_attempts": 0, "locked_until": None})  # réactivation = compte déverrouillé
    else:
        if user["username"] == actor.username:
            raise UserRuleViolation("Vous ne pouvez pas désactiver votre propre compte.")
        if _is_last_active_admin(db, user):
            raise UserRuleViolation("Impossible de désactiver le dernier administrateur actif.")
    users.update_user(db, user["username"], fields)
    audit.log_event(db, audit.USER_UPDATE, actor.username, user["username"],
                    details={"field": "active", "before": bool(user.get("active")), "after": bool(active)}, now=now)
    return users.get_user(db, user["username"])


def reset_password(db, actor, username, new_password, now: datetime | None = None) -> dict:
    """Nouveau mot de passe choisi par l'administrateur (politique appliquée) ; déverrouille le compte."""
    require_user(actor, *ADMIN_ONLY)
    now = now or datetime.now()
    user = _target(db, username)
    password_hash = hash_password(new_password)  # PasswordPolicyError si trop faible
    users.update_user(db, user["username"], {"password_hash": password_hash, "failed_attempts": 0,
                                              "locked_until": None})
    audit.log_event(db, audit.USER_UPDATE, actor.username, user["username"],
                    details={"field": "password"}, now=now)
    return users.get_user(db, user["username"])


def list_audit_events(db, actor, action: str | None = None, actor_filter: str | None = None,
                      limit: int = 200) -> list[dict]:
    """Consultation du journal d'audit (lecture seule)."""
    require_user(actor, *ADMIN_ONLY)
    return audit.list_events(db, action=action or None, actor=(actor_filter or "").strip().lower() or None,
                             limit=limit)
