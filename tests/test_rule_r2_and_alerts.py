from datetime import datetime
from pathlib import Path

import pytest

from config import settings
from src.alerts import repository as repo
from src.ingestion.importer import import_transactions
from src.services.access import AccessDenied
from src.services.analysis_service import run_analysis

SAMPLE = Path(__file__).resolve().parent.parent / "data" / "sample"
A = settings.ROLE_ANALYST


def _r2(alerts):
    return {a["involved_beneficiaries"][0]: a for a in alerts if a["rule_code"] == "R2"}


def test_r2_matches_ground_truth(loaded_db, ground_truth):
    run = run_analysis(loaded_db, A)
    assert run["status"] == "success"
    found = _r2(list(loaded_db[settings.COL_ALERTS].find()))
    for sc in (s for s in ground_truth if s["rule"] == "R2"):
        if sc["expected_alert"]:
            assert sc["entity"] in found, sc["scenario_id"]
            assert set(sc["transaction_ids"]) == set(found[sc["entity"]]["transaction_ids"])
        else:
            assert sc["entity"] not in found, sc["scenario_id"]


def test_alert_is_explainable(loaded_db):
    run_analysis(loaded_db, A)
    a = loaded_db[settings.COL_ALERTS].find_one({"involved_beneficiaries": "BEN201"})
    ev = a["evidence"]
    assert ev["observed_value"] >= ev["threshold"] == 3 and ev["window"] == "PT24H"
    assert a["thresholds_snapshot"]["R2"]["min_accounts"] == 3
    assert a["priority"] == settings.PRIORITY_MEDIUM and a["priority_rank"] == 2


def test_clean_dataset_gives_zero_alert(db):
    import_transactions(db, str(SAMPLE / "transactions_clean.json"), "c.json", settings.ROLE_ADMIN)
    run = run_analysis(db, A)
    assert run["alerts_count"] == 0 and run["status"] == "success"


def test_threshold_change_changes_result(loaded_db):
    import copy
    th = copy.deepcopy(settings.THRESHOLDS)
    th["R2"]["min_accounts"] = 5
    run_analysis(loaded_db, A, thresholds=th)
    assert set(_r2(list(loaded_db[settings.COL_ALERTS].find()))) == {"BEN203"}


def test_repeat_analysis_flagged_as_repeated(loaded_db):
    run_analysis(loaded_db, A)
    run_analysis(loaded_db, A)
    a = loaded_db[settings.COL_ALERTS].find_one({"analysis_id": "RUN000002"})
    assert repo.repeat_info(loaded_db, a["fingerprint"], "RUN000002")["count"] == 1


def test_only_analyst_runs_analysis(loaded_db):
    with pytest.raises(AccessDenied):
        run_analysis(loaded_db, settings.ROLE_ADMIN)


def test_filters_sorting_and_stats(loaded_db):
    run_analysis(loaded_db, A)
    alerts, total = repo.list_alerts(loaded_db)
    assert total == 2 and [a["priority_rank"] for a in alerts] == sorted([a["priority_rank"] for a in alerts], reverse=True)
    assert repo.list_alerts(loaded_db, repo.build_match(["R3"]))[1] == 0
    assert repo.list_alerts(loaded_db, repo.build_match(["R2"], [settings.PRIORITY_MEDIUM]))[1] == 2
    assert repo.list_alerts(loaded_db, repo.build_match(date_from=datetime(2030, 1, 1)))[1] == 0
    st = repo.alert_stats(loaded_db)
    assert st["total"] == 2 and st["by_rule"][0]["_id"] == "R2"


def test_alert_with_transactions_lookup(loaded_db):
    run_analysis(loaded_db, A)
    a = repo.get_alert_with_transactions(loaded_db, "ALT000002")
    assert len(a["transactions"]) == len(a["transaction_ids"])


def test_run_closed_when_engine_crashes(loaded_db):
    class Boom:
        code = "R9"
        def run(self, ctx):
            raise RuntimeError("boom")
    run = run_analysis(loaded_db, A, rules=[Boom()])
    assert run["status"] == "failed" and run.get("ended_at")
    assert loaded_db[settings.COL_RUNS].find_one({"analysis_id": run["analysis_id"]})["status"] == "failed"
