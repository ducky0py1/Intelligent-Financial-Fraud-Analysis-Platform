"""Orchestration d'une analyse (Analyste) :

  1. créer un `analysis_run` (statut running)
  2. exécuter le moteur de règles
  3. créer les alertes (fingerprint, evidence, thresholds_snapshot, priorité)
  4. mettre à jour le run (nombre de transactions, d'alertes, statut success/failed, erreurs, sync_status)
"""
import copy
import hashlib
from datetime import datetime

from pymongo.errors import PyMongoError

from config import settings
from src.alerts.priority import assign_priorities
from src.db.ids import next_id
from src.rules.engine import run_rules
from src.services.access import ANALYST_ONLY, require_role
from src.services.sync_info import safe_sync_status


def make_fingerprint(rule_code: str, entity_key: str) -> str:
    """Identifie une même situation détectée lors de plusieurs analyses (alertes répétées)."""
    return hashlib.sha1(f"{rule_code}|{entity_key}".encode("utf-8")).hexdigest()[:16]


def run_analysis(db, role: str, period: tuple | None = None, rules: list | None = None,
                 neo4j_driver=None, thresholds: dict | None = None, now: datetime | None = None) -> dict:
    """Lance une analyse et retourne le document `analysis_runs` mis à jour."""
    require_role(role, *ANALYST_ONLY)
    now = now or datetime.now()
    thresholds = copy.deepcopy(thresholds or settings.THRESHOLDS)
    runs = db[settings.COL_RUNS]

    tx_filter = {}
    if period:
        tx_filter["timestamp"] = {"$gte": period[0], "$lt": period[1]}

    analysis_id = next_id(db, "runs", "RUN")
    run = {
        "analysis_id": analysis_id, "started_at": now, "status": "running", "triggered_by": role,
        "transactions_examined": 0, "rules_executed": [], "alerts_count": 0, "errors": [],
        "thresholds_snapshot": thresholds, "sync_status": None,
    }
    runs.insert_one(dict(run))

    try:
        run["transactions_examined"] = db[settings.COL_TRANSACTIONS].count_documents(tx_filter)
        result = run_rules({"db": db, "neo4j": neo4j_driver, "thresholds": thresholds, "period": period}, rules)
        detections = assign_priorities(result["detections"])

        alerts = []
        for det in detections:
            ents = det["entities"]
            alerts.append({
                "alert_id": next_id(db, "alerts", "ALT"), "analysis_id": analysis_id,
                "rule_code": det["rule_code"], "rule_name": det["rule_name"],
                "priority": det["priority"], "priority_rank": det["priority_rank"],
                "description": det["explanation"],
                "involved_accounts": ents.get("accounts", []), "involved_devices": ents.get("devices", []),
                "involved_beneficiaries": ents.get("beneficiaries", []),
                "transaction_ids": det["transaction_ids"],
                "fingerprint": make_fingerprint(det["rule_code"], det["entity_key"]),
                "evidence": det["evidence"], "thresholds_snapshot": result["thresholds_snapshot"],
                "created_at": now,
            })
        if alerts:
            db[settings.COL_ALERTS].insert_many(alerts)

        errors = list(result["errors"])
        for code in result["skipped"]:
            errors.append({"rule_code": code, "message": f"Règle {code} non disponible (module absent) : ignorée"})
        executed = result["rules_executed"]
        all_failed = bool(executed) and len(result["errors"]) == len(executed)
        run.update({
            "rules_executed": executed, "alerts_count": len(alerts), "errors": errors,
            "status": "failed" if all_failed else "success",
            "sync_status": safe_sync_status(db, neo4j_driver),
        })
    except (PyMongoError, Exception) as exc:  # le run est toujours clôturé, sans trace technique brute
        run.update({"status": "failed", "errors": run["errors"] + [
            {"rule_code": "-", "message": f"Analyse interrompue : {type(exc).__name__}"}]})

    run["ended_at"] = datetime.now() if now is None else max(now, datetime.now())
    update = {k: v for k, v in run.items() if k != "analysis_id"}
    try:
        runs.update_one({"analysis_id": analysis_id}, {"$set": update})
    except PyMongoError:
        pass
    return run
