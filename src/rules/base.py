"""Contrat commun des règles de détection.

Une règle retourne une liste de DÉTECTIONS (dictionnaires) :
    {
      "rule_code": "R2", "rule_name": "Bénéficiaire commun",
      "entity_key": "beneficiary:BEN201:2026-11-04",      # sert au fingerprint (alertes répétées)
      "entities": {"accounts": [...], "devices": [...], "beneficiaries": [...]},
      "transaction_ids": [...],
      "explanation": "Phrase complète en français, sans balise.",
      "evidence": {"observed_value": 4, "threshold": 3, "window": "PT24H",
                   "window_start": datetime, "window_end": datetime, ...},   # dictionnaire plat
    }
Les règles ne produisent JAMAIS de mise en forme : la présentation relève de src/reports/.

Contexte `ctx` passé à `run` : {"db": base MongoDB, "neo4j": driver ou None,
                               "thresholds": seuils, "period": (début, fin) ou None}
"""


class BaseRule:
    code = ""
    name = ""

    def run(self, ctx: dict) -> list[dict]:  # pragma: no cover - interface
        raise NotImplementedError

    def threshold(self, ctx: dict) -> dict:
        return ctx["thresholds"][self.code]
