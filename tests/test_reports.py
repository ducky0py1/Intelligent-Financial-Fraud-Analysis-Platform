import io
from datetime import datetime

import pypdf
import pytest

from config import settings
from src.reports.pdf_alert_report import build_alert_pdf
from src.reports.pdf_analysis_report import build_analysis_pdf
from src.reports.pdf_common import safe_filename
from src.services.access import AccessDenied
from src.services.analysis_service import run_analysis
from src.services.report_service import GRAPH_WARNING, get_alert_report, get_analysis_report

A = settings.ROLE_ANALYST
NOW = datetime(2026, 12, 3, 10, 0, 0)
META = {"generated_at": NOW, "generated_by": A, "report_id": "REP-TEST-0001", "app_version": "1.0"}


def _alert(**kw):
    base = {"alert_id": "ALT000001", "analysis_id": "RUN000001", "rule_code": "R2", "rule_name": "Bénéficiaire commun",
            "priority": "moyenne", "priority_rank": 2, "created_at": NOW,
            "description": "Le bénéficiaire BEN1 a reçu des fonds de 3 comptes ≥ seuil & <b>test</b>",
            "involved_accounts": ["ACC1", "ACC2", "ACC3"], "involved_devices": ["DEV1"],
            "involved_beneficiaries": ["BEN1"], "transaction_ids": [],
            "evidence": {"observed_value": 3, "threshold": 3, "window": "PT24H", "total_amount": {"MAD": 9000.0}},
            "thresholds_snapshot": {"R2": {"min_accounts": 3, "window_hours": 24}}}
    base.update(kw)
    return base


def _txs(n):
    return [{"transaction_id": f"TRX{i:04d}", "timestamp": datetime(2026, 11, 1, 10, i % 60), "sender_account": f"ACC{i}",
             "receiver_account": "ACC9", "amount": 100 + i, "currency": "MAD", "status": "completed"} for i in range(n)]


def _text(pdf):
    r = pypdf.PdfReader(io.BytesIO(pdf))
    return r, "\n".join(p.extract_text() for p in r.pages)


def test_alert_pdf_basic_content():
    pdf = build_alert_pdf(_alert(), _txs(3), None, META)
    r, t = _text(pdf)
    assert pdf.startswith(b"%PDF") and len(r.pages) == 1
    for needle in ("ALT000001", "MOYENNE", "Graphe indisponible", "fictives", "≥", "<b>test</b>", "24 heures"):
        assert needle in t, needle


def test_long_table_paginates_and_repeats_header():
    r, t = _text(build_alert_pdf(_alert(), _txs(60), None, META))
    assert len(r.pages) >= 2
    assert all("Statut" in p.extract_text() for p in r.pages[:2])
    assert all(f"Page {i + 1} / {len(r.pages)}" in p.extract_text() for i, p in enumerate(r.pages))


def test_transactions_limited_to_200():
    _, t = _text(build_alert_pdf(_alert(), _txs(230), None, META))
    assert "et 30 autres transactions" in t and "230 transaction(s)" in t


def test_repeat_mention_and_graph_image():
    from src.reports.charts import bar_chart_png
    png = bar_chart_png(["a", "b"], [1, 2], "t")
    _, t = _text(build_alert_pdf(_alert(), _txs(2), png, META, {"count": 2, "last": NOW}))
    assert "Alerte répétée" in t and "Graphe indisponible" not in t


def test_analysis_pdf_zero_alert_and_failed_run():
    run = {"analysis_id": "RUN000009", "status": "failed", "started_at": NOW, "ended_at": NOW, "triggered_by": A,
           "transactions_examined": 0, "rules_executed": [], "alerts_count": 0,
           "errors": [{"rule_code": "-", "message": "Analyse interrompue : X"}]}
    _, t = _text(build_analysis_pdf(run, [], {"total": 0}, None, META))
    assert "Aucune règle déclenchée" in t and "a échoué" in t and "non disponible" in t


def test_analysis_pdf_inconsistent_sync_warns():
    run = {"analysis_id": "RUN000001", "status": "success", "started_at": NOW, "ended_at": NOW, "triggered_by": A,
           "transactions_examined": 5, "rules_executed": ["R2"], "alerts_count": 0, "errors": []}
    sync = {"consistent": False, "mongo_count": 5, "neo4j_count": 3, "last_synced_at": NOW}
    _, t = _text(build_analysis_pdf(run, [], {"total": 0}, sync, META))
    assert "pas synchronisé" in t


def test_safe_filename_blocks_path_tricks():
    name = safe_filename("alerte", "../../etc/passwd", NOW)
    assert "/" not in name and ".." not in name and name.endswith(".pdf")


# ---- service (mongomock) ----
def test_service_alert_report_without_neo4j(loaded_db):
    run_analysis(loaded_db, A)
    res = get_alert_report(loaded_db, "ALT000002", A, None, NOW)
    assert res.pdf.startswith(b"%PDF") and res.warnings == [GRAPH_WARNING]
    assert res.filename == "alerte_ALT000002_2026-12-03.pdf"
    assert len(_text(res.pdf)[0].pages) >= 2          # 28 transactions


def test_service_graph_failure_does_not_block(loaded_db):
    class Broken: ...
    run_analysis(loaded_db, A)
    assert get_alert_report(loaded_db, "ALT000001", A, Broken(), NOW).warnings == [GRAPH_WARNING]


def test_service_analysis_report(loaded_db):
    run_analysis(loaded_db, A)
    res = get_analysis_report(loaded_db, "RUN000001", A, None, NOW)
    _, t = _text(res.pdf)
    assert "RUN000001" in t and "ALT000002" in t and res.filename == "analyse_RUN000001_2026-12-03.pdf"


def test_service_errors(loaded_db):
    run_analysis(loaded_db, A)
    with pytest.raises(LookupError):
        get_alert_report(loaded_db, "ALT999999", A)
    with pytest.raises(ValueError):
        get_alert_report(loaded_db, "x'; DROP", A)
    with pytest.raises(ValueError):
        get_analysis_report(loaded_db, "ALT000001", A)
    with pytest.raises(AccessDenied):
        get_alert_report(loaded_db, "ALT000001", settings.ROLE_ADMIN)
