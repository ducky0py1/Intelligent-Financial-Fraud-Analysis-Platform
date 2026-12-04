"""Connexion MongoDB (PyMongo).

Pour les tests et le développement sans serveur, une URI "mongomock://" utilise une base simulée
en mémoire (jamais pour la démonstration réelle).
"""
from config import settings

_MOCK_CLIENT = None


def get_client(uri: str | None = None):
    uri = uri or settings.MONGO_URI
    if uri.startswith("mongomock://"):
        global _MOCK_CLIENT
        import mongomock

        if _MOCK_CLIENT is None:
            _MOCK_CLIENT = mongomock.MongoClient()
        return _MOCK_CLIENT
    from pymongo import MongoClient

    return MongoClient(uri, serverSelectionTimeoutMS=3000)


def get_db(uri: str | None = None, name: str | None = None):
    return get_client(uri)[name or settings.MONGO_DB]


def ping(db) -> bool:
    db.client.admin.command("ping")
    return True
