"""Priorités des alertes (décision n°6).

R1 = moyenne, R2 = moyenne, R3 = élevée ; si au moins 2 règles DIFFÉRENTES touchent une même entité
(compte, appareil ou bénéficiaire), la priorité devient élevée.
Une priorité est un niveau d'attention pour l'analyste : JAMAIS une probabilité de fraude.
"""
from collections import defaultdict

from config import settings


def _entities(detection: dict) -> set[str]:
    ents = detection.get("entities", {})
    return ({f"acc:{a}" for a in ents.get("accounts", [])}
            | {f"dev:{d}" for d in ents.get("devices", [])}
            | {f"ben:{b}" for b in ents.get("beneficiaries", [])})


def assign_priorities(detections: list[dict]) -> list[dict]:
    """Ajoute `priority` et `priority_rank` à chaque détection (modifie et retourne la liste)."""
    rules_by_entity: dict[str, set[str]] = defaultdict(set)
    for det in detections:
        for ent in _entities(det):
            rules_by_entity[ent].add(det["rule_code"])

    for det in detections:
        priority = settings.PRIORITY_BY_RULE.get(det["rule_code"], settings.PRIORITY_LOW)
        if any(len(rules_by_entity[e]) >= 2 for e in _entities(det)):
            priority = settings.PRIORITY_HIGH
        det["priority"] = priority
        det["priority_rank"] = settings.PRIORITY_RANK[priority]
    return detections
