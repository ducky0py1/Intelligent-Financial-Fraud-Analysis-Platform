"""Connexion Neo4j minimale (fichier du Membre B : à étendre).

Retourne None si Neo4j n'est pas configuré ou injoignable : l'application et les rapports PDF
doivent continuer à fonctionner sans graphe.
"""
from config import settings


def get_driver():
    if not settings.NEO4J_PASSWORD:
        return None
    try:
        from neo4j import GraphDatabase

        driver = GraphDatabase.driver(
            settings.NEO4J_URI, auth=(settings.NEO4J_USER, settings.NEO4J_PASSWORD)
        )
        driver.verify_connectivity()
        return driver
    except Exception:
        return None
