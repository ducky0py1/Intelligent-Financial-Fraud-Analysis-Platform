"""Crée un compte Administrateur. Le mot de passe est demandé AU CLAVIER (jamais en argument,
jamais dans le code, dans Git ni dans .env).

Usage : python -m scripts.create_admin
"""
import getpass
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from config import settings  # noqa: E402
from src.auth.passwords import PasswordPolicyError, password_policy_errors  # noqa: E402
from src.services import auth_service  # noqa: E402

MAX_TRIES = 3


def main(db=None, input_fn=input, getpass_fn=getpass.getpass, out=print) -> int:
    if db is None:
        from scripts.init_mongo import init_database
        from src.db.mongo_client import get_db

        db = get_db()
        init_database(db)  # garantit l'index unique sur `username`

    out("Création d'un compte Administrateur")
    if auth_service.count_active_admins(db) > 0:
        answer = input_fn("Un administrateur actif existe déjà. Créer un administrateur supplémentaire ? (o/N) : ")
        if answer.strip().lower() not in ("o", "oui"):
            out("Abandon : aucun compte créé.")
            return 1

    try:
        username = auth_service.validate_username(input_fn("Identifiant : "))
    except ValueError as exc:
        out(str(exc))
        return 1

    out(f"Politique : au moins {settings.PASSWORD_MIN_LENGTH} caractères, une lettre et un chiffre.")
    for _ in range(MAX_TRIES):
        password = getpass_fn("Mot de passe : ")
        errors = password_policy_errors(password)
        if errors:
            out("Mot de passe trop faible : " + " ".join(errors))
            continue
        if getpass_fn("Confirmez le mot de passe : ") != password:
            out("Les deux saisies sont différentes.")
            continue
        try:
            auth_service.bootstrap_admin(db, username, password)
        except (auth_service.UserAlreadyExists, PasswordPolicyError, ValueError) as exc:
            out(str(exc))
            return 1
        out(f"Administrateur « {username} » créé.")
        return 0
    out("Trop d'essais : aucun compte créé.")
    return 1


if __name__ == "__main__":
    sys.exit(main())
