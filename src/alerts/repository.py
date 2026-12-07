"""Lectures MongoDB des alertes, analyses et statistiques (agrégations).

Les rapports PDF et l'interface utilisent EXACTEMENT ces fonctions : un PDF est donc toujours
cohérent avec ce que voit l'analyste à l'écran.
"""
from datetime import datetime

from config import settings

# Champ utilisé pour le filtre « période »
PERIOD_EVENT = "event"        # date des faits (début de la fenêtre détectée)
PERIOD_CREATED = "created_at"  # date de l'analyse
_EVENT_FIELD = "evidence.window_start"


def build_match(rule_codes=None, priorities=None, date_from: datetime | None = None,
                date_to: datetime | None = None, period_on: str = PERIOD_EVENT,
                analysis_id: str | None = None) -> dict:
    """Filtres COMBINABLES : règle, période, priorité (+ analyse). Un filtre vide est ignoré."""
    match: dict = {}
    if rule_codes:
        match["rule_code"] = {"$in": list(rule_codes)}
    if priorities:
        match["priority"] = {"$in": list(priorities)}
    if analysis_id:
        match["analysis_id"] = analysis_id
    if date_from or date_to:
        field = _EVENT_FIELD if period_on == PERIOD_EVENT else "created_at"
        rng = {}
        if date_from:
            rng["$gte"] = date_from
        if date_to:
            rng["$lte"] = date_to
        match[field] = rng
    return match


def list_alerts(db, match: dict | None = None, limit: int = 100, skip: int = 0) -> tuple[list[dict], int]:
    """Alertes triées par priorité décroissante puis date décroissante, avec pagination."""
    col = db[settings.COL_ALERTS]
    match = match or {}
    total = col.count_documents(match)
    items = list(col.find(match, {"_id": 0}).sort([("priority_rank", -1), ("created_at", -1), ("alert_id", 1)])
                 .skip(skip).limit(limit))
    return items, total


def get_alert(db, alert_id: str) -> dict | None:
    return db[settings.COL_ALERTS].find_one({"alert_id": alert_id}, {"_id": 0})


def get_alert_with_transactions(db, alert_id: str) -> dict | None:
    """Alerte + ses transactions en UNE requête ($lookup sur le tableau `transaction_ids`)."""
    rows = list(db[settings.COL_ALERTS].aggregate([
        {"$match": {"alert_id": alert_id}},
        {"$lookup": {"from": settings.COL_TRANSACTIONS, "localField": "transaction_ids",
                     "foreignField": "transaction_id", "as": "transactions"}},
        {"$project": {"_id": 0, "transactions._id": 0}},
    ]))
    if not rows:
        return None
    alert = rows[0]
    alert["transactions"] = sorted(alert["transactions"], key=lambda t: (t["timestamp"], t["transaction_id"]))
    return alert


def repeat_info(db, fingerprint: str, exclude_analysis_id: str | None = None) -> dict:
    """Alerte déjà vue dans des analyses précédentes (même fingerprint) : {count, last}."""
    match: dict = {"fingerprint": fingerprint}
    if exclude_analysis_id:
        match["analysis_id"] = {"$ne": exclude_analysis_id}
    rows = list(db[settings.COL_ALERTS].aggregate([
        {"$match": match},
        {"$group": {"_id": "$fingerprint", "n": {"$sum": 1}, "last": {"$max": "$created_at"}}},
    ]))
    return {"count": rows[0]["n"], "last": rows[0]["last"]} if rows else {"count": 0, "last": None}


def alert_stats(db, match: dict | None = None, top: int = 5) -> dict:
    """Statistiques en UN passage ($facet) : par règle, priorité, jour + top comptes / appareils."""
    pipeline = []
    if match:
        pipeline.append({"$match": match})
    day = {"$dateToString": {"format": "%Y-%m-%d", "date": {"$ifNull": ["$evidence.window_start", "$created_at"]}}}
    pipeline.append({"$facet": {
        "total": [{"$count": "n"}],
        "by_rule": [{"$group": {"_id": "$rule_code", "n": {"$sum": 1}}}, {"$sort": {"_id": 1}}],
        "by_priority": [{"$group": {"_id": "$priority", "n": {"$sum": 1}}}],
        "by_day": [{"$group": {"_id": day, "n": {"$sum": 1}}}, {"$sort": {"_id": 1}}],
        "top_accounts": [{"$unwind": "$involved_accounts"},
                         {"$group": {"_id": "$involved_accounts", "n": {"$sum": 1}}},
                         {"$sort": {"n": -1, "_id": 1}}, {"$limit": top}],
        "top_devices": [{"$unwind": "$involved_devices"},
                        {"$group": {"_id": "$involved_devices", "n": {"$sum": 1}}},
                        {"$sort": {"n": -1, "_id": 1}}, {"$limit": top}],
    }})
    facet = next(iter(db[settings.COL_ALERTS].aggregate(pipeline)), {})
    total = facet.get("total", [])
    order = {p: i for i, p in enumerate([settings.PRIORITY_HIGH, settings.PRIORITY_MEDIUM, settings.PRIORITY_LOW])}
    return {
        "total": total[0]["n"] if total else 0,
        "by_rule": facet.get("by_rule", []),
        "by_priority": sorted(facet.get("by_priority", []), key=lambda x: order.get(x["_id"], 9)),
        "by_day": facet.get("by_day", []),
        "top_accounts": facet.get("top_accounts", []),
        "top_devices": facet.get("top_devices", []),
    }


def list_runs(db, limit: int = 50) -> list[dict]:
    return list(db[settings.COL_RUNS].find({}, {"_id": 0}).sort("started_at", -1).limit(limit))


def get_run(db, analysis_id: str) -> dict | None:
    return db[settings.COL_RUNS].find_one({"analysis_id": analysis_id}, {"_id": 0})


def latest_run(db) -> dict | None:
    runs = list_runs(db, 1)
    return runs[0] if runs else None


def transactions_for_account(db, account_id: str, limit: int = 50) -> list[dict]:
    """Transactions d'un compte (émetteur) triées par date : utilise l'index (sender_account, timestamp)."""
    return list(db[settings.COL_TRANSACTIONS].find({"sender_account": account_id}, {"_id": 0})
                .sort("timestamp", -1).limit(limit))


def transaction_stats(db) -> dict:
    col = db[settings.COL_TRANSACTIONS]
    return {"total": col.count_documents({}), "not_synced": col.count_documents({"synced": False})}


def alerts_referencing_transaction(db, transaction_id: str) -> list[str]:
    """Identifiants des alertes qui citent cette transaction (champ tableau `transaction_ids`)."""
    return [a["alert_id"] for a in db[settings.COL_ALERTS].find({"transaction_ids": transaction_id},
                                                                {"_id": 0, "alert_id": 1}).sort("alert_id", 1)]
