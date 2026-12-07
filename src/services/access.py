"""Contrôle des rôles côté SERVICE (pas seulement en masquant les boutons dans l'interface)."""
from config import settings


class AccessDenied(PermissionError):
    pass


def require_role(role: str, *allowed: str) -> None:
    if role not in allowed:
        raise AccessDenied(
            f"Action non autorisée pour le rôle « {role} » (rôles autorisés : {', '.join(allowed)})."
        )


def require_user(user, *allowed: str) -> None:
    """Variante pour les services qui reçoivent l'utilisateur authentifié (objet avec `.role`)."""
    if user is None or not getattr(user, "role", None):
        raise AccessDenied("Authentification requise.")
    require_role(user.role, *allowed)


ADMIN_ONLY = (settings.ROLE_ADMIN,)
ANALYST_ONLY = (settings.ROLE_ANALYST,)
