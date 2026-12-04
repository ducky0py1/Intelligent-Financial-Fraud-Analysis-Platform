"""Moteur de règles : exécute toutes les règles disponibles, règle par règle.

Une règle en échec n'arrête pas les autres : l'erreur est consignée dans `errors`.
R1 et R3 (Neo4j, Membre B) sont chargées dynamiquement : si leur module n'existe pas encore,
elles sont simplement listées dans `skipped`.
Retourne aussi `thresholds_snapshot` (copie des seuils utilisés) pour l'enregistrer dans l'analyse
et dans chaque alerte.
"""
import copy
import importlib
import logging

from config import settings
from src.rules.r2_common_beneficiary import CommonBeneficiaryRule

log = logging.getLogger(__name__)

# (code, module, classe) : R1 et R3 sont fournies par le Membre B
OPTIONAL_RULES = [
    ("R1", "src.rules.r1_shared_device", "SharedDeviceRule"),
    ("R3", "src.rules.r3_transfer_chain", "TransferChainRule"),
]


def load_rules() -> tuple[list, list[str]]:
    rules, skipped = [], []
    for code, module, cls in OPTIONAL_RULES:
        try:
            rules.append(getattr(importlib.import_module(module), cls)())
        except (ImportError, AttributeError):
            skipped.append(code)
    rules.append(CommonBeneficiaryRule())
    rules.sort(key=lambda r: r.code)
    return rules, skipped


def run_rules(ctx: dict, rules: list | None = None) -> dict:
    skipped: list[str] = []
    if rules is None:
        rules, skipped = load_rules()
    thresholds = ctx.get("thresholds") or copy.deepcopy(settings.THRESHOLDS)
    ctx = {**ctx, "thresholds": thresholds}

    detections, errors, executed = [], [], []
    for rule in rules:
        executed.append(rule.code)
        try:
            for det in rule.run(ctx):
                det.setdefault("rule_code", rule.code)
                det.setdefault("rule_name", rule.name)
                detections.append(det)
        except Exception as exc:  # une règle en échec n'arrête pas les autres
            log.exception("Règle %s en échec", rule.code)
            errors.append({"rule_code": rule.code,
                           "message": f"{type(exc).__name__} : la règle {rule.code} n'a pas pu s'exécuter"})
    return {"detections": detections, "errors": errors, "rules_executed": executed,
            "skipped": skipped, "thresholds_snapshot": copy.deepcopy(thresholds)}
