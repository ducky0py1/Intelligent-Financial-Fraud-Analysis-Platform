"""Validation des transactions importées.

Retourne un rapport d'erreurs structuré : liste de {line, field, message}.
Le résumé {read, inserted, rejected} est produit par importer.py.
"""
import math
import re
from dataclasses import dataclass, field
from datetime import datetime

from config import settings

REQUIRED_FIELDS = ["transaction_id", "sender_account", "receiver_account", "beneficiary_id", "device_id",
                   "amount", "currency", "timestamp", "transaction_type", "status"]
ID_PATTERNS = {
    "transaction_id": re.compile(r"^TRX\d+$"),
    "sender_account": re.compile(r"^ACC\d+$"),
    "receiver_account": re.compile(r"^ACC\d+$"),
    "beneficiary_id": re.compile(r"^BEN\d+$"),
    "device_id": re.compile(r"^DEV\d+$"),
}
ID_EXAMPLES = {"transaction_id": "TRX0001", "sender_account": "ACC001", "receiver_account": "ACC002",
               "beneficiary_id": "BEN002", "device_id": "DEV001"}


@dataclass
class ValidationResult:
    valid: list = field(default_factory=list)    # documents normalisés (utilisables si errors est vide)
    errors: list = field(default_factory=list)   # [{line, field, message}]


def _blank(value) -> bool:
    return value is None or (isinstance(value, str) and value.strip() == "")


def parse_timestamp(value) -> datetime:
    if isinstance(value, datetime):
        return value
    text = str(value).strip().replace("Z", "+00:00")
    parsed = datetime.fromisoformat(text)
    return parsed.replace(tzinfo=None) if parsed.tzinfo else parsed


def validate_records(records: list[dict], existing_ids=frozenset(), first_line: int = 2) -> ValidationResult:
    """Valide une liste de dictionnaires. `first_line` = numéro de la 1re ligne de données
    dans le fichier (2 pour un CSV avec en-tête)."""
    result = ValidationResult()
    seen: dict[str, int] = {}

    for index, record in enumerate(records):
        line = first_line + index
        before = len(result.errors)

        def err(field_name, message):
            result.errors.append({"line": line, "field": field_name, "message": message})

        # 1. Champs obligatoires
        for name in REQUIRED_FIELDS:
            if _blank(record.get(name)):
                err(name, "Champ obligatoire manquant")
        if len(result.errors) > before:
            continue

        doc = {k: (v.strip() if isinstance(v, str) else v) for k, v in record.items()}

        # 2. Format des identifiants
        for name, pattern in ID_PATTERNS.items():
            if not pattern.match(str(doc[name])):
                err(name, f"Format invalide « {doc[name]} » (attendu : {ID_EXAMPLES[name]})")

        # 3. Montant
        try:
            amount = float(doc["amount"])
            if not math.isfinite(amount) or amount <= 0:
                err("amount", f"Le montant doit être strictement positif (reçu : {doc['amount']})")
            else:
                doc["amount"] = amount
        except (TypeError, ValueError):
            err("amount", f"Montant non numérique : « {doc['amount']} »")

        # 4. Date ISO
        try:
            doc["timestamp"] = parse_timestamp(doc["timestamp"])
        except (TypeError, ValueError):
            err("timestamp", f"Date invalide : « {doc['timestamp']} » (format ISO attendu : 2026-11-18T10:30:00)")

        # 5. Valeurs autorisées
        for name, allowed in (("currency", settings.ALLOWED_CURRENCIES),
                              ("transaction_type", settings.ALLOWED_TYPES),
                              ("status", settings.ALLOWED_STATUSES)):
            if doc[name] not in allowed:
                err(name, f"Valeur « {doc[name]} » non autorisée (autorisées : {', '.join(sorted(allowed))})")

        # 6. Émetteur ≠ récepteur
        if doc["sender_account"] == doc["receiver_account"]:
            err("receiver_account", "L'émetteur et le récepteur doivent être différents")

        # 7. Doublons (dans le fichier, puis en base)
        tid = doc["transaction_id"]
        if tid in seen:
            err("transaction_id", f"Doublon dans le fichier (déjà présent à la ligne {seen[tid]})")
        else:
            seen[tid] = line
            if tid in existing_ids:
                err("transaction_id", "Transaction déjà présente en base")

        # 8. Contexte imbriqué (facultatif) : channel / ip_country à plat ou sous-document « context »
        context = dict(doc.get("context") or {})
        for key in ("channel", "ip_country"):
            if not _blank(doc.get(key)):
                context[key] = str(doc[key]).strip()

        if len(result.errors) == before:
            clean = {k: doc[k] for k in REQUIRED_FIELDS}
            if context:
                clean["context"] = context
            result.valid.append(clean)

    return result
