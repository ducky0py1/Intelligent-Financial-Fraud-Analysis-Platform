"""Générateur de transactions FICTIVES, reproductible (graine fixe).

Produit dans data/sample/ :
  transactions.json          jeu principal (≥ 500 transactions : bruit normal + scénarios de fraude étiquetés)
  transactions.csv           même contenu à plat (colonnes channel / ip_country)
  transactions_clean.json    bruit normal uniquement (S-PDF-clean : une analyse doit produire 0 alerte)
  transactions_invalid.csv   fichier volontairement invalide (tests d'import)
  ground_truth.json          scénarios injectés (positifs ET négatifs) pour valider les règles

Convention : le bénéficiaire BENxxx correspond au compte ACCxxx.
Aucune donnée réelle : tous les identifiants sont synthétiques.

Usage : python data/generate_data.py [--seed 42]
"""
import argparse
import csv
import json
import sys
from collections import defaultdict
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import random  # noqa: E402

OUT_DIR = Path(__file__).resolve().parent / "sample"
START = datetime(2026, 10, 15, 8, 0, 0)
END = datetime(2026, 11, 30, 20, 0, 0)
N_NOISE = 450
H24 = timedelta(hours=24)


def ben(acc: str) -> str:
    return "BEN" + acc[3:]


def dev(acc: str) -> str:
    return "DEV" + acc[3:]


class Builder:
    def __init__(self, seed: int):
        self.rng = random.Random(seed)
        self.tx: list[dict] = []
        self.by_ben: dict[str, list[tuple[datetime, str]]] = defaultdict(list)

    # Garde-fou : le bruit ne doit jamais ressembler à un motif R2 (≥ 3 comptes distincts vers un
    # même bénéficiaire en 24 h). On limite à 2 émetteurs distincts dans ±24 h.
    def safe(self, receiver: str, ts: datetime, sender: str) -> bool:
        senders = {s for t, s in self.by_ben[ben(receiver)] if abs(t - ts) < H24}
        senders.add(sender)
        return len(senders) <= 2

    def add(self, ts, sender, receiver, device=None, amount=None, ttype="transfer", status="completed",
            currency="MAD", scenario=None, enforce=True) -> bool:
        if enforce and not self.safe(receiver, ts, sender):
            return False
        r = self.rng
        amount = amount if amount is not None else round(r.lognormvariate(6.5, 0.8) / 10) * 10
        self.tx.append({
            "sender_account": sender, "receiver_account": receiver, "beneficiary_id": ben(receiver),
            "device_id": device or dev(sender), "amount": max(50, min(int(amount), 50000)),
            "currency": currency, "timestamp": ts, "transaction_type": ttype, "status": status,
            "context": {"channel": r.choice(["mobile", "web", "web", "mobile", "atm"]),
                        "ip_country": "MA" if r.random() < 0.93 else r.choice(["FR", "ES", "DE"])},
            "_scn": scenario,
        })
        self.by_ben[ben(receiver)].append((ts, sender))
        return True

    def noise(self, n: int) -> None:
        r = self.rng
        senders = [f"ACC{i:03d}" for i in range(1, 51)]        # 50 émetteurs
        receivers = [f"ACC{i:03d}" for i in range(51, 71)]     # 20 récepteurs qui n'émettent jamais
        secondary = set(r.sample(senders, 5))                   # ~10 % des comptes ont un 2e appareil
        added, attempts = 0, 0
        while added < n and attempts < n * 30:
            attempts += 1
            s, rc = r.choice(senders), r.choice(receivers)
            ts = START + timedelta(seconds=r.randint(0, int((END - START).total_seconds())))
            device = f"DEV{int(s[3:]) + 1000}" if s in secondary and r.random() < 0.4 else None
            roll = r.random()
            status = "completed" if roll < 0.92 else ("pending" if roll < 0.97 else "failed")
            currency = r.choices(["MAD", "EUR", "USD"], weights=[90, 6, 4])[0]
            ttype = "transfer" if r.random() < 0.8 else "payment"
            if self.add(ts, s, rc, device=device, ttype=ttype, status=status, currency=currency,
                        scenario=None):
                added += 1

    def scenarios(self) -> list[dict]:
        r = self.rng
        defs: list[dict] = []
        noise_recv = [f"ACC{i:03d}" for i in range(51, 71)]
        t0 = START + timedelta(days=20, hours=1)

        def scn(sid, rule, expected, entity, note):
            defs.append({"scenario_id": sid, "rule": rule, "expected_alert": expected, "entity": entity,
                         "description": note})

        # S-R1 : un appareil utilisé par 4 comptes en ~12 jours
        for k, acc in enumerate(["ACC101", "ACC102", "ACC103", "ACC104"]):
            for j in range(3):
                ts = START + timedelta(days=3 + k * 2 + j * 3, hours=r.randint(0, 10))
                while not self.add(ts, acc, r.choice(noise_recv), device="DEV900", scenario="S-R1-positive"):
                    ts += timedelta(hours=30)
        scn("S-R1-positive", "R1", True, "DEV900", "4 comptes distincts sur l'appareil DEV900")
        # Cas limite R1 : 2 comptes seulement (sous le seuil)
        for acc in ["ACC111", "ACC112"]:
            ts = START + timedelta(days=9, hours=r.randint(0, 8))
            while not self.add(ts, acc, r.choice(noise_recv), device="DEV910", scenario="S-R1-below"):
                ts += timedelta(hours=30)
        scn("S-R1-below", "R1", False, "DEV910", "2 comptes sur un appareil (sous le seuil de 3)")

        # S-R2 : 4 comptes -> même bénéficiaire en 5 h
        for k, (acc, off) in enumerate(zip(["ACC121", "ACC122", "ACC123", "ACC124"], [0, 1, 2.5, 5])):
            self.add(t0 + timedelta(hours=off), acc, "ACC201", amount=r.choice([4800, 4900, 5000, 4950]),
                     scenario="S-R2-positive", enforce=False)
        scn("S-R2-positive", "R2", True, "BEN201", "4 comptes vers BEN201 en moins de 24 h")
        # Cas limite R2 : 4 comptes mais espacés de plus de 24 h chacun
        for k, acc in enumerate(["ACC125", "ACC126", "ACC127", "ACC128"]):
            self.add(t0 + timedelta(days=k * 2, hours=3), acc, "ACC202", scenario="S-R2-spread", enforce=False)
        scn("S-R2-spread", "R2", False, "BEN202", "4 comptes vers BEN202 mais espacés de plus de 24 h")
        # Cas limite R2 : 2 comptes seulement
        for acc in ["ACC181", "ACC182"]:
            self.add(t0 + timedelta(hours=7), acc, "ACC204", scenario="S-R2-below", enforce=False)
        scn("S-R2-below", "R2", False, "BEN204", "2 comptes vers BEN204 (sous le seuil de 3)")
        # S-PDF-long : ~12 comptes -> même bénéficiaire (28 transactions) pour tester la pagination du PDF
        long_accounts = [f"ACC{i}" for i in range(161, 173)]
        base = START + timedelta(days=30, hours=2)
        for i, acc in enumerate(long_accounts):
            self.add(base + timedelta(minutes=40 * i), acc, "ACC203", amount=r.choice([1500, 2500, 3000]),
                     scenario="S-PDF-long", enforce=False)
        for _ in range(16):
            acc = r.choice(long_accounts)
            self.add(base + timedelta(minutes=r.randint(0, 19 * 60)), acc, "ACC203",
                     amount=r.choice([1500, 2500, 3000]), scenario="S-PDF-long", enforce=False)
        scn("S-PDF-long", "R2", True, "BEN203", "12 comptes vers BEN203, 28 transactions (pagination PDF)")

        # S-R3 : chaîne A->B->C->D en 13 h
        chain = ["ACC131", "ACC132", "ACC133", "ACC134"]
        for (a, b), off in zip(zip(chain, chain[1:]), [0, 6, 13]):
            self.add(t0 + timedelta(days=4, hours=off), a, b, amount=9000, scenario="S-R3-positive", enforce=False)
        scn("S-R3-positive", "R3", True, "ACC131>ACC132>ACC133>ACC134", "chaîne de 3 transferts en 13 h")
        # Cas limite R3 : chaîne de 2 transferts seulement
        chain = ["ACC141", "ACC142", "ACC143"]
        for (a, b), off in zip(zip(chain, chain[1:]), [0, 5]):
            self.add(t0 + timedelta(days=6, hours=off), a, b, amount=7000, scenario="S-R3-short", enforce=False)
        scn("S-R3-short", "R3", False, "ACC141>ACC142>ACC143", "chaîne de 2 transferts (sous le seuil de 3)")
        # Cas limite R3 : chaîne trop lente (30 h entre chaque transfert)
        chain = ["ACC151", "ACC152", "ACC153", "ACC154"]
        for (a, b), off in zip(zip(chain, chain[1:]), [0, 30, 60]):
            self.add(t0 + timedelta(days=8, hours=off), a, b, amount=6000, scenario="S-R3-slow", enforce=False)
        scn("S-R3-slow", "R3", False, "ACC151>ACC152>ACC153>ACC154", "chaîne de 3 transferts étalée sur 60 h")
        # Cas limite R3 : ordre temporel incohérent (chaque saut est antérieur au précédent)
        chain = ["ACC191", "ACC192", "ACC193", "ACC194"]
        for (a, b), off in zip(zip(chain, chain[1:]), [10, 5, 0]):
            self.add(t0 + timedelta(days=10, hours=off), a, b, amount=5000, scenario="S-R3-disordered",
                     enforce=False)
        scn("S-R3-disordered", "R3", False, "ACC191>ACC192>ACC193>ACC194", "chaîne dont l'ordre temporel est inversé")
        return defs


def build(seed: int = 42, with_scenarios: bool = True):
    b = Builder(seed)
    b.noise(N_NOISE)
    defs = b.scenarios() if with_scenarios else []
    b.tx.sort(key=lambda t: (t["timestamp"], t["sender_account"]))
    for i, t in enumerate(b.tx, start=1):
        t["transaction_id"] = f"TRX{i:04d}"
    truth = []
    for d in defs:
        rows = [t for t in b.tx if t["_scn"] == d["scenario_id"]]
        truth.append({**d, "transaction_ids": [t["transaction_id"] for t in rows],
                      "accounts": sorted({t["sender_account"] for t in rows}),
                      "nb_transactions": len(rows)})
    return b.tx, truth


def _to_json_rows(tx):
    rows = []
    for t in tx:
        row = {k: v for k, v in t.items() if k != "_scn"}
        row["timestamp"] = row["timestamp"].isoformat()
        rows.append({"transaction_id": row.pop("transaction_id"), **row})
    return rows


COLUMNS = ["transaction_id", "sender_account", "receiver_account", "beneficiary_id", "device_id", "amount",
           "currency", "timestamp", "transaction_type", "status", "channel", "ip_country"]


def _flat(row: dict) -> dict:
    flat = {k: row.get(k) for k in COLUMNS}
    flat["channel"] = row.get("context", {}).get("channel")
    flat["ip_country"] = row.get("context", {}).get("ip_country")
    return flat


def write_csv(path: Path, rows: list[dict]) -> None:
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=COLUMNS)
        w.writeheader()
        w.writerows(_flat(r) for r in rows)


def build_invalid(rows: list[dict]) -> tuple[list[dict], list[dict]]:
    """~25 lignes dont 7 volontairement fautives. Retourne (lignes, erreurs attendues)."""
    sample = [_flat(r) for r in rows[:25]]
    expected = []

    def corrupt(idx, field, value, label):
        sample[idx][field] = value
        expected.append({"line": idx + 2, "field": field, "problem": label})

    corrupt(2, "sender_account", "", "champ obligatoire manquant")
    corrupt(5, "amount", "-120", "montant négatif")
    corrupt(8, "timestamp", "2026-13-45T25:61:00", "date mal formée")
    corrupt(11, "currency", "XXX", "devise inconnue")
    corrupt(14, "transaction_id", "TRX-12", "format d'identifiant invalide")
    sample[17]["receiver_account"] = sample[17]["sender_account"]
    expected.append({"line": 19, "field": "receiver_account", "problem": "émetteur = récepteur"})
    sample[20]["transaction_id"] = sample[3]["transaction_id"]
    expected.append({"line": 22, "field": "transaction_id", "problem": "doublon dans le fichier"})
    return sample, expected


def main(seed: int = 42) -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    tx, truth = build(seed)
    rows = _to_json_rows(tx)
    (OUT_DIR / "transactions.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
    write_csv(OUT_DIR / "transactions.csv", rows)
    (OUT_DIR / "ground_truth.json").write_text(json.dumps(truth, ensure_ascii=False, indent=1), encoding="utf-8")

    clean_tx, _ = build(seed, with_scenarios=False)
    (OUT_DIR / "transactions_clean.json").write_text(
        json.dumps(_to_json_rows(clean_tx), ensure_ascii=False, indent=1), encoding="utf-8")

    invalid_rows, expected_errors = build_invalid(rows)
    with open(OUT_DIR / "transactions_invalid.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=COLUMNS)
        w.writeheader()
        w.writerows(invalid_rows)
    (OUT_DIR / "invalid_expected_errors.json").write_text(
        json.dumps(expected_errors, ensure_ascii=False, indent=1), encoding="utf-8")

    print(f"{len(rows)} transactions (dont {sum(t['nb_transactions'] for t in truth)} de scénarios), "
          f"{len(clean_tx)} dans le jeu sans motif, {len(invalid_rows)} lignes dans le fichier invalide.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--seed", type=int, default=42)
    main(parser.parse_args().seed)
