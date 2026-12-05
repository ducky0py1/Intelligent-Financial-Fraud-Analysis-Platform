"""Mots de passe : politique minimale et hachage bcrypt (jamais de mot de passe en clair en base)."""
import re

import bcrypt

from config import settings


class PasswordPolicyError(ValueError):
    """Mot de passe non conforme à la politique."""


def password_policy_errors(password) -> list[str]:
    """Retourne la liste des règles non respectées (vide si le mot de passe est conforme)."""
    if not isinstance(password, str):
        return ["Le mot de passe est obligatoire."]
    errors = []
    if len(password) < settings.PASSWORD_MIN_LENGTH:
        errors.append(f"Au moins {settings.PASSWORD_MIN_LENGTH} caractères.")
    if len(password.encode("utf-8")) > settings.PASSWORD_MAX_BYTES:
        errors.append(f"Au plus {settings.PASSWORD_MAX_BYTES} octets.")
    if not re.search(r"[^\W\d_]", password):
        errors.append("Au moins une lettre.")
    if not re.search(r"\d", password):
        errors.append("Au moins un chiffre.")
    return errors


def check_password_policy(password) -> None:
    errors = password_policy_errors(password)
    if errors:
        raise PasswordPolicyError("Mot de passe trop faible : " + " ".join(errors))


def hash_password(password: str) -> str:
    """Hache un mot de passe conforme (sel aléatoire inclus dans le résultat)."""
    check_password_policy(password)
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt(rounds=settings.BCRYPT_ROUNDS)).decode("ascii")


def verify_password(password, password_hash) -> bool:
    """Comparaison en temps constant (bcrypt) ; toute entrée invalide renvoie False."""
    if not isinstance(password, str) or not isinstance(password_hash, str):
        return False
    try:
        return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("ascii"))
    except ValueError:
        return False


_DUMMY_HASH = None


def dummy_hash() -> str:
    """Empreinte factice utilisée quand l'utilisateur n'existe pas : le temps de réponse
    reste comparable, ce qui évite de révéler l'existence d'un identifiant."""
    global _DUMMY_HASH
    if _DUMMY_HASH is None:
        _DUMMY_HASH = bcrypt.hashpw(b"x", bcrypt.gensalt(rounds=settings.BCRYPT_ROUNDS)).decode("ascii")
    return _DUMMY_HASH
