"""Initialise MongoDB : collections, validateurs $jsonSchema et index. Idempotent (relançable).

Usage : python scripts/init_mongo.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from pymongo import ASCENDING, DESCENDING  # noqa: E402

from config import settings  # noqa: E402

PRIORITIES = [settings.PRIORITY_HIGH, settings.PRIORITY_MEDIUM, settings.PRIORITY_LOW]

# --- Validateurs $jsonSchema --------------------------------------------------
TRANSACTIONS_SCHEMA = {
    "bsonType": "object",
    "required": ["transaction_id", "sender_account", "receiver_account", "beneficiary_id", "device_id",
                 "amount", "currency", "timestamp", "transaction_type", "status"],
    "properties": {
        "transaction_id": {"bsonType": "string", "pattern": "^TRX\\d+$"},
        "sender_account": {"bsonType": "string", "pattern": "^ACC\\d+$"},
        "receiver_account": {"bsonType": "string", "pattern": "^ACC\\d+$"},
        "beneficiary_id": {"bsonType": "string", "pattern": "^BEN\\d+$"},
        "device_id": {"bsonType": "string", "pattern": "^DEV\\d+$"},
        "amount": {"bsonType": "number", "minimum": 0, "exclusiveMinimum": True},
        "currency": {"enum": sorted(settings.ALLOWED_CURRENCIES)},
        "timestamp": {"bsonType": "date"},
        "transaction_type": {"enum": sorted(settings.ALLOWED_TYPES)},
        "status": {"enum": sorted(settings.ALLOWED_STATUSES)},
        "synced": {"bsonType": "bool"},
        "context": {  # document imbriqué (fonctionnalité MongoDB n°1)
            "bsonType": "object",
            "properties": {"channel": {"bsonType": "string"}, "ip_country": {"bsonType": "string"}},
        },
    },
}

ALERTS_SCHEMA = {
    "bsonType": "object",
    "required": ["alert_id", "analysis_id", "rule_code", "priority", "created_at"],
    "properties": {
        "alert_id": {"bsonType": "string", "pattern": "^ALT\\d+$"},
        "analysis_id": {"bsonType": "string", "pattern": "^RUN\\d+$"},
        "rule_code": {"enum": ["R1", "R2", "R3"]},
        "priority": {"enum": PRIORITIES},
        "involved_accounts": {"bsonType": "array", "items": {"bsonType": "string"}},   # tableaux
        "involved_devices": {"bsonType": "array", "items": {"bsonType": "string"}},
        "involved_beneficiaries": {"bsonType": "array", "items": {"bsonType": "string"}},
        "transaction_ids": {"bsonType": "array", "items": {"bsonType": "string"}},
        "evidence": {"bsonType": "object"},                 # valeurs observées et critères
        "thresholds_snapshot": {"bsonType": "object"},      # seuils en vigueur à l'analyse
        "created_at": {"bsonType": "date"},
    },
}

RUNS_SCHEMA = {
    "bsonType": "object",
    "required": ["analysis_id", "started_at", "status"],
    "properties": {
        "analysis_id": {"bsonType": "string", "pattern": "^RUN\\d+$"},
        "status": {"enum": ["running", "success", "failed"]},
        "started_at": {"bsonType": "date"},
        "alerts_count": {"bsonType": ["int", "long"]},
        "rules_executed": {"bsonType": "array"},
        "errors": {"bsonType": "array"},
        "thresholds_snapshot": {"bsonType": "object"},
        "sync_status": {"bsonType": ["object", "null"]},
    },
}

USERS_SCHEMA = {  # authentification (décision n°9) : jamais de mot de passe en clair
    "bsonType": "object",
    "required": ["username", "password_hash", "role", "active", "created_at", "failed_attempts"],
    "properties": {
        "username": {"bsonType": "string", "pattern": settings.USERNAME_PATTERN},
        "password_hash": {"bsonType": "string", "pattern": "^\\$2[aby]\\$"},  # empreinte bcrypt
        "role": {"enum": list(settings.ROLES)},
        "active": {"bsonType": "bool"},
        "created_at": {"bsonType": "date"},
        "created_by": {"bsonType": "string"},
        "last_login_at": {"bsonType": ["date", "null"]},
        "failed_attempts": {"bsonType": ["int", "long"], "minimum": 0},
        "locked_until": {"bsonType": ["date", "null"]},
    },
}

AUDIT_SCHEMA = {
    "bsonType": "object",
    "required": ["timestamp", "action", "actor", "success"],
    "properties": {
        "timestamp": {"bsonType": "date"},
        "action": {"bsonType": "string"},
        "actor": {"bsonType": "string"},
        "target": {"bsonType": ["string", "null"]},
        "success": {"bsonType": "bool"},
        "details": {"bsonType": "object"},
    },
}

VALIDATORS = {
    settings.COL_TRANSACTIONS: TRANSACTIONS_SCHEMA,
    settings.COL_ALERTS: ALERTS_SCHEMA,
    settings.COL_RUNS: RUNS_SCHEMA,
    settings.COL_USERS: USERS_SCHEMA,
    settings.COL_AUDIT: AUDIT_SCHEMA,
}


def ensure_collections(db) -> None:
    """Crée les collections avec validateur ; met à jour le validateur si elles existent déjà."""
    existing = set(db.list_collection_names())
    for name, schema in VALIDATORS.items():
        options = {"validator": {"$jsonSchema": schema}, "validationLevel": "strict", "validationAction": "error"}
        if name in existing:
            db.command({"collMod": name, **options})
        else:
            db.create_collection(name, **options)
    for name in (settings.COL_IMPORTS, settings.COL_COUNTERS):
        if name not in existing:
            db.create_collection(name)


def ensure_indexes(db) -> None:
    """Index utilisés par l'import, les règles, les filtres et les rapports PDF."""
    tx = db[settings.COL_TRANSACTIONS]
    tx.create_index([("transaction_id", ASCENDING)], unique=True, name="uniq_transaction_id")
    tx.create_index([("device_id", ASCENDING), ("timestamp", ASCENDING)], name="device_ts")
    tx.create_index([("beneficiary_id", ASCENDING), ("timestamp", ASCENDING)], name="beneficiary_ts")
    tx.create_index([("sender_account", ASCENDING), ("timestamp", ASCENDING)], name="sender_ts")
    tx.create_index([("synced", ASCENDING)], name="synced")

    alerts = db[settings.COL_ALERTS]
    alerts.create_index([("alert_id", ASCENDING)], unique=True, name="uniq_alert_id")
    alerts.create_index([("analysis_id", ASCENDING)], name="analysis_id")
    alerts.create_index([("fingerprint", ASCENDING)], name="fingerprint")
    alerts.create_index([("transaction_ids", ASCENDING)], name="transaction_ids")  # CRUD : alertes impactées
    alerts.create_index(
        [("rule_code", ASCENDING), ("priority_rank", DESCENDING), ("created_at", DESCENDING)],
        name="rule_priority_created",
    )

    runs = db[settings.COL_RUNS]
    runs.create_index([("analysis_id", ASCENDING)], unique=True, name="uniq_analysis_id")
    runs.create_index([("started_at", DESCENDING)], name="started_at_desc")

    db[settings.COL_USERS].create_index([("username", ASCENDING)], unique=True, name="uniq_username")

    audit = db[settings.COL_AUDIT]
    audit.create_index([("timestamp", DESCENDING)], name="timestamp_desc")
    audit.create_index([("action", ASCENDING), ("timestamp", DESCENDING)], name="action_timestamp")


def init_database(db) -> None:
    ensure_collections(db)
    ensure_indexes(db)


if __name__ == "__main__":
    from src.db.mongo_client import get_db

    database = get_db()
    init_database(database)
    print(f"Base « {database.name} » initialisée : collections {sorted(database.list_collection_names())}")
    for col in (settings.COL_TRANSACTIONS, settings.COL_ALERTS, settings.COL_RUNS, settings.COL_USERS,
                settings.COL_AUDIT):
        print(f"  index {col} : {sorted(database[col].index_information())}")
