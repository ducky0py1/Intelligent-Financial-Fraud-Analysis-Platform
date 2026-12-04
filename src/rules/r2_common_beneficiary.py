"""R2 : bénéficiaire commun.

Plusieurs comptes distincts (≥ seuil) transfèrent vers le même bénéficiaire dans une fenêtre
glissante (24 h par défaut).

Deux temps :
  1. Pré-filtre par AGRÉGATION MongoDB ($match, $group, $addToSet, $size) : bénéficiaires ayant reçu
     des transferts d'au moins `min_accounts` comptes distincts sur la période analysée ;
  2. Fenêtre glissante exacte sur les transactions triées de chaque candidat (index
     (beneficiary_id, timestamp)), fusion des fenêtres qui se chevauchent en un seul épisode.
"""
from datetime import timedelta

from config import settings
from src.rules.base import BaseRule


def _fmt_amount(total: float) -> str:
    text = f"{total:,.2f}".replace(",", " ")
    return text[:-3] if text.endswith(".00") else text


class CommonBeneficiaryRule(BaseRule):
    code = "R2"
    name = settings.RULE_NAMES["R2"]

    def run(self, ctx: dict) -> list[dict]:
        db = ctx["db"]
        cfg = self.threshold(ctx)
        k = int(cfg["min_accounts"])
        window = timedelta(hours=int(cfg["window_hours"]))

        match = {"transaction_type": "transfer", "status": "completed"}
        if ctx.get("period"):
            start, end = ctx["period"]
            match["timestamp"] = {"$gte": start, "$lt": end}

        candidates = db[settings.COL_TRANSACTIONS].aggregate([
            {"$match": match},
            {"$group": {"_id": "$beneficiary_id", "accounts": {"$addToSet": "$sender_account"}}},
            {"$addFields": {"nb_accounts": {"$size": "$accounts"}}},
            {"$match": {"nb_accounts": {"$gte": k}}},
            {"$sort": {"_id": 1}},
        ])

        detections = []
        for cand in candidates:
            txs = list(db[settings.COL_TRANSACTIONS].find(
                {**match, "beneficiary_id": cand["_id"]}).sort("timestamp", 1))
            detections.extend(self._episodes(cand["_id"], txs, k, window, cfg))
        return detections

    def _episodes(self, beneficiary, txs, k, window, cfg) -> list[dict]:
        n = len(txs)
        intervals = []  # (i, j, nb_comptes) : transactions i..j tiennent dans une fenêtre qui atteint le seuil
        j = 0
        for i in range(n):
            while j < n and txs[j]["timestamp"] - txs[i]["timestamp"] <= window:
                j += 1
            senders = {t["sender_account"] for t in txs[i:j]}
            if len(senders) >= k:
                intervals.append((i, j - 1, len(senders)))
        if not intervals:
            return []

        merged = []  # fusion des intervalles qui se chevauchent
        for i, j2, nb in intervals:
            if merged and i <= merged[-1][1]:
                prev = merged[-1]
                merged[-1] = (prev[0], max(prev[1], j2), max(prev[2], nb))
            else:
                merged.append((i, j2, nb))

        out = []
        for i, j2, observed in merged:
            group = txs[i:j2 + 1]
            accounts = sorted({t["sender_account"] for t in group})
            devices = sorted({t["device_id"] for t in group})
            totals: dict[str, float] = {}
            for t in group:
                totals[t["currency"]] = totals.get(t["currency"], 0) + t["amount"]
            total_text = " + ".join(f"{_fmt_amount(v)} {c}" for c, v in sorted(totals.items()))
            start, end = group[0]["timestamp"], group[-1]["timestamp"]
            hours = int(cfg["window_hours"])
            explanation = (
                f"Le bénéficiaire {beneficiary} a reçu des transferts de {observed} comptes distincts "
                f"en {hours} heures (seuil : {cfg['min_accounts']}), pour un total de {total_text} "
                f"répartis sur {len(group)} transactions."
            )
            out.append({
                "rule_code": self.code, "rule_name": self.name,
                "entity_key": f"beneficiary:{beneficiary}:{start:%Y-%m-%d}",
                "entities": {"accounts": accounts, "devices": devices, "beneficiaries": [beneficiary]},
                "transaction_ids": [t["transaction_id"] for t in group],
                "explanation": explanation,
                "evidence": {
                    "observed_value": observed, "threshold": int(cfg["min_accounts"]),
                    "window": f"PT{hours}H", "window_start": start, "window_end": end,
                    "distinct_accounts_total": len(accounts), "transactions_count": len(group),
                    "total_amount": {c: round(v, 2) for c, v in totals.items()},
                },
            })
        return out
