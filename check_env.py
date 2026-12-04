"""Vérifie l'environnement : MongoDB, Neo4j et génération PDF (accents + symboles).

Usage : python check_env.py
Doit afficher « MongoDB OK / Neo4j OK / PDF OK » sur les deux ordinateurs.
"""
import sys

import matplotlib

matplotlib.use("Agg")  # rendu sans écran

from config import settings  # noqa: E402


def check_mongo() -> bool:
    try:
        from src.db.mongo_client import get_db, ping

        ping(get_db())
        print("MongoDB OK")
        return True
    except Exception as exc:
        print(f"MongoDB ERREUR : {type(exc).__name__} (vérifier MONGO_URI et que le serveur est démarré)")
        return False


def check_neo4j() -> bool:
    if not settings.NEO4J_PASSWORD:
        print("Neo4j NON CONFIGURÉ (renseigner NEO4J_PASSWORD dans .env) : vérification ignorée")
        return True
    try:
        from src.db.neo4j_client import get_driver

        driver = get_driver()
        if driver is None:
            raise RuntimeError("connexion impossible")
        driver.close()
        print("Neo4j OK")
        return True
    except Exception as exc:
        print(f"Neo4j ERREUR : {type(exc).__name__} (vérifier NEO4J_URI / identifiants)")
        return False


def check_pdf() -> bool:
    try:
        from src.reports.pdf_common import build_simple_pdf

        data = build_simple_pdf("Test PDF", "Éàù ≥ 3 → MAD")
        assert data[:4] == b"%PDF"
        print("PDF OK")
        return True
    except Exception as exc:
        print(f"PDF ERREUR : {type(exc).__name__}: {exc} (police DejaVu présente dans assets/fonts ?)")
        return False


if __name__ == "__main__":
    results = [check_mongo(), check_neo4j(), check_pdf()]
    sys.exit(0 if all(results) else 1)
