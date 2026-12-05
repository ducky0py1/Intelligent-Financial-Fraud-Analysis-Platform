"""Authentification (décision n°9) : connexion, verrouillage temporaire, session, création d'utilisateur.

- Le message d'échec est TOUJOURS le même (utilisateur inconnu, mot de passe faux, compte verrouillé
  ou désactivé) ; la cause réelle n'est écrite que dans le journal d'audit.
- Le rôle n'est jamais choisi par l'utilisateur : il est relu en base à chaque reprise de session,
  puis transmis aux services qui le contrôlent avec `require_role`.
"""
import re
from dataclasses import dataclass
from datetime import datetime, timedelta

from pymongo.errors import DuplicateKeyError

from config import settings
from src.audit import repository as audit
from src.auth import repository as users
from src.auth.passwords import dummy_hash, hash_password, verify_password
from src.services.access import ADMIN_ONLY, require_user

GENERIC_LOGIN_ERROR = (
    "Identifiant ou mot de passe incorrect. "
    f"Après {settings.AUTH_MAX_FAILED_ATTEMPTS} échecs, l'accès est suspendu {settings.AUTH_LOCK_MINUTES} minutes."
)
SCRIPT_ACTOR = "script:create_admin"


@dataclass(frozen=True)
class CurrentUser:
    username: str
    role: str


class AuthenticationError(Exception):
    """Échec de connexion ; le message est volontairement neutre."""

    def __init__(self):
        super().__init__(GENERIC_LOGIN_ERROR)


class SessionEnded(Exception):
    """La session n'est plus valide (inactivité, compte désactivé ou supprimé)."""


class UserAlreadyExists(ValueError):
    pass


# --- Connexion ----------------------------------------------------------------
def authenticate(db, username, password, now: datetime | None = None) -> CurrentUser:
    now = now or datetime.now()
    name = users.normalize_username(username)
    user = users.get_user(db, name, with_hash=True) if name else None

    if user is None:
        verify_password(password, dummy_hash())  # temps de réponse comparable
        _fail(db, name, "unknown_user", now)
    if not user.get("active", False):
        verify_password(password, dummy_hash())
        _fail(db, name, "inactive", now)
    locked_until = user.get("locked_until")
    if locked_until and locked_until > now:
        verify_password(password, dummy_hash())
        _fail(db, name, "locked", now)

    if not verify_password(password, user.get("password_hash")):
        attempts = users.register_failure(db, name)
        if attempts >= settings.AUTH_MAX_FAILED_ATTEMPTS:
            users.lock_user(db, name, now + timedelta(minutes=settings.AUTH_LOCK_MINUTES))
            _fail(db, name, "wrong_password_now_locked", now, attempts)
        _fail(db, name, "wrong_password", now, attempts)

    users.register_success(db, name, now)
    audit.log_event(db, audit.LOGIN_SUCCESS, actor=name, target=name, now=now)
    return CurrentUser(username=name, role=user["role"])


def _fail(db, name: str, reason: str, now: datetime, attempts: int | None = None):
    details = {"reason": reason}
    if attempts is not None:
        details["failed_attempts"] = attempts
    audit.log_event(db, audit.LOGIN_FAILURE, actor=name or "(vide)", target=name or None,
                    success=False, details=details, now=now)
    raise AuthenticationError()


# --- Session ------------------------------------------------------------------
def new_session(user: CurrentUser, now: datetime | None = None) -> dict:
    now = now or datetime.now()
    return {"username": user.username, "login_at": now, "last_activity": now}


def is_session_expired(session: dict, now: datetime | None = None) -> bool:
    now = now or datetime.now()
    last = session.get("last_activity")
    return last is None or now - last > timedelta(minutes=settings.SESSION_IDLE_MINUTES)


def resume_session(db, session: dict, now: datetime | None = None) -> CurrentUser:
    """Valide la session à chaque rechargement de page et retourne l'utilisateur à jour (rôle relu en base).
    Lève SessionEnded si elle a expiré ou si le compte n'est plus actif."""
    now = now or datetime.now()
    name = session.get("username", "")
    if is_session_expired(session, now):
        audit.log_event(db, audit.SESSION_ENDED, actor=name, target=name, details={"reason": "idle_timeout"}, now=now)
        raise SessionEnded(f"Session expirée après {settings.SESSION_IDLE_MINUTES} minutes d'inactivité. "
                           "Veuillez vous reconnecter.")
    user = users.get_user(db, name)
    if user is None or not user.get("active", False):
        audit.log_event(db, audit.SESSION_ENDED, actor=name, target=name, details={"reason": "account_inactive"},
                        now=now)
        raise SessionEnded("Votre session a été fermée. Veuillez vous reconnecter.")
    session["last_activity"] = now
    return CurrentUser(username=name, role=user["role"])


def logout(db, session: dict | None, now: datetime | None = None) -> None:
    if session and session.get("username"):
        audit.log_event(db, audit.LOGOUT, actor=session["username"], target=session["username"], now=now)


# --- Création d'utilisateur -----------------------------------------------------
def validate_username(username) -> str:
    name = users.normalize_username(username)
    if not re.fullmatch(settings.USERNAME_PATTERN, name):
        raise ValueError("Identifiant invalide : 3 à 32 caractères parmi a-z, 0-9, « . », « _ » et « - ».")
    return name


def validate_role(role) -> str:
    if role not in settings.ROLES:
        raise ValueError(f"Rôle inconnu (rôles possibles : {', '.join(settings.ROLES)}).")
    return role


def _insert_user(db, username, password, role, created_by: str, now: datetime) -> dict:
    name = validate_username(username)
    validate_role(role)
    password_hash = hash_password(password)  # lève PasswordPolicyError si trop faible
    if users.get_user(db, name) is not None:
        raise UserAlreadyExists(f"L'identifiant « {name} » existe déjà.")
    doc = {"username": name, "password_hash": password_hash, "role": role, "active": True,
           "created_at": now, "created_by": created_by, "last_login_at": None,
           "failed_attempts": 0, "locked_until": None}
    try:
        users.insert_user(db, doc)
    except DuplicateKeyError as exc:  # course entre la vérification et l'insertion
        raise UserAlreadyExists(f"L'identifiant « {name} » existe déjà.") from exc
    audit.log_event(db, audit.USER_CREATE, actor=created_by, target=name, details={"role": role}, now=now)
    return users.get_user(db, name)


def create_user(db, actor: CurrentUser, username, password, role, now: datetime | None = None) -> dict:
    """Création par un administrateur connecté (contrôle du rôle côté service)."""
    require_user(actor, *ADMIN_ONLY)
    return _insert_user(db, username, password, role, actor.username, now or datetime.now())


def count_active_admins(db) -> int:
    return users.count_users(db, {"role": settings.ROLE_ADMIN, "active": True})


def bootstrap_admin(db, username, password, now: datetime | None = None) -> dict:
    """Création d'un administrateur par le script local `scripts/create_admin.py` (accès direct à la base)."""
    return _insert_user(db, username, password, settings.ROLE_ADMIN, SCRIPT_ACTOR, now or datetime.now())
