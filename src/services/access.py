"""Contrôle des rôles côté SERVICE (pas seulement en masquant les boutons dans l'interface)."""
from config import settings


class AccessDenied(PermissionError):
    pass


def require_role(role: str, *allowed: str) -> None:
    if role not in allowed:
        raise AccessDenied(
            f"Action non autorisée pour le rôle « {role} » (rôles autorisés : {', '.join(allowed)})."
        )


ADMIN_ONLY = (settings.ROLE_ADMIN,)
ANALYST_ONLY = (settings.ROLE_ANALYST,)
