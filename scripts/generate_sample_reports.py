"""Génère des PDF d'exemple dans docs/samples/ à partir des données fictives (base simulée en mémoire).
Usage : python -m scripts.generate_sample_reports"""
from pathlib import Path

import mongomock

from config import settings
from scripts.init_mongo import ensure_indexes
from src.ingestion.importer import import_transactions
from src.services.analysis_service import run_analysis
from src.services.report_service import get_alert_report, get_analysis_report

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "docs" / "samples"


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    db = mongomock.MongoClient().samples
    ensure_indexes(db)
    import_transactions(db, str(ROOT / "data/sample/transactions.json"), "transactions.json", settings.ROLE_ADMIN)
    run = run_analysis(db, settings.ROLE_ANALYST)
    for res in (get_alert_report(db, "ALT000001", settings.ROLE_ANALYST),
                get_alert_report(db, "ALT000002", settings.ROLE_ANALYST),
                get_analysis_report(db, run["analysis_id"], settings.ROLE_ANALYST)):
        (OUT / res.filename).write_bytes(res.pdf)
        print("écrit :", OUT / res.filename)


if __name__ == "__main__":
    main()
