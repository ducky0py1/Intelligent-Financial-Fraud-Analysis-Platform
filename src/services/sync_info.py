"""Accès tolérant à l'état de synchronisation MongoDB → Neo4j (module du Membre B).

Contrat attendu : src.sync.mongo_to_neo4j.get_sync_status(db, driver)
  → {"last_synced_at": datetime|None, "mongo_count": int, "neo4j_count": int, "consistent": bool}
Si le module est absent ou Neo4j injoignable : retourne None (le rapport affichera « non disponible »).
"""


def safe_sync_status(db, neo4j_driver):
    try:
        from src.sync.mongo_to_neo4j import get_sync_status
    except ImportError:
        return None
    try:
        try:
            return get_sync_status(db, neo4j_driver)
        except TypeError:
            return get_sync_status()
    except Exception:
        return None
