"""CRUD des transactions (FRAUD-31) : validation, doublon, confirmation, synchro, alertes, audit, droits."""
from datetime import datetime

import pytest

from config import settings
from src.audit import repository as audit
from src.services import transaction_admin_service as svc
from src.services.access import AccessDenied
from src.services.analysis_service import run_analysis
from src.services.auth_service import CurrentUser

ADMIN = CurrentUser("admin", settings.ROLE_ADMIN)
ANALYST = CurrentUser("analyste", settings.ROLE_ANALYST)
NOW = datetime(2026, 12, 7, 9, 0, 0)

NEW = {"transaction_id": "TRX999001", "sender_account": "ACC901", "receiver_account": "ACC902",
       "beneficiary_id": "BEN902", "device_id": "DEV901", "amount": 150.5, "currency": "MAD",
       "timestamp": "2026-11-20T08:15:00", "transaction_type": "transfer", "status": "completed",
       "channel": "mobile"}


def _events(db, action):
    return audit.list_events(db, action=action)


def test_analyst_cannot_use_crud(loaded_db):
    tid = loaded_db[settings.COL_TRANSACTIONS].find_one()["transaction_id"]
    for call in (lambda: svc.search_transactions(loaded_db, ANALYST),
                 lambda: svc.get_transaction(loaded_db, ANALYST, tid),
                 lambda: svc.create_transaction(loaded_db, ANALYST, NEW),
                 lambda: svc.update_transaction(loaded_db, ANALYST, tid, {"amount": 1.0}, confirm=True),
                 lambda: svc.delete_transaction(loaded_db, ANALYST, tid, confirm=True),
                 lambda: svc.create_transaction(loaded_db, None, NEW)):
        with pytest.raises(AccessDenied):
            call()
    assert loaded_db[settings.COL_TRANSACTIONS].find_one({"transaction_id": tid})


def test_create_transaction(db):
    result = svc.create_transaction(db, ADMIN, {**NEW, "transaction_id": " trx999001 "}, now=NOW)
    doc = result["transaction"]
    assert doc["transaction_id"] == "TRX999001" and doc["synced"] is False
    assert doc["timestamp"] == datetime(2026, 11, 20, 8, 15) and doc["context"] == {"channel": "mobile"}
    assert doc["created_by"] == "admin" and result["warnings"] == [svc.WARN_SYNC]
    event = _events(db, audit.TRANSACTION_CREATE)[0]
    assert event["actor"] == "admin" and event["target"] == "TRX999001"


@pytest.mark.parametrize("field,value", [("amount", -5), ("amount", "abc"), ("sender_account", "X1"),
                                         ("timestamp", "20/11/2026"), ("currency", "GBP"),
                                         ("receiver_account", "ACC901"), ("device_id", "")])
def test_create_uses_import_validation(db, field, value):
    with pytest.raises(svc.TransactionValidationError) as exc:
        svc.create_transaction(db, ADMIN, {**NEW, field: value})
    assert exc.value.errors and db[settings.COL_TRANSACTIONS].count_documents({}) == 0
    assert _events(db, audit.TRANSACTION_CREATE) == []


def test_create_rejects_duplicate(loaded_db):
    existing = loaded_db[settings.COL_TRANSACTIONS].find_one()["transaction_id"]
    with pytest.raises(svc.TransactionValidationError) as exc:
        svc.create_transaction(loaded_db, ADMIN, {**NEW, "transaction_id": existing})
    assert exc.value.errors[0]["message"] == "Transaction déjà présente en base"


def test_search_filters_and_pagination(loaded_db):
    _, total = svc.search_transactions(loaded_db, ADMIN)
    assert total == loaded_db[settings.COL_TRANSACTIONS].count_documents({})
    page1, _ = svc.search_transactions(loaded_db, ADMIN, page=1, page_size=10)
    page2, _ = svc.search_transactions(loaded_db, ADMIN, page=2, page_size=10)
    assert len(page1) == 10 and not {t["transaction_id"] for t in page1} & {t["transaction_id"] for t in page2}

    sample = loaded_db[settings.COL_TRANSACTIONS].find_one({"transaction_type": "transfer"})
    items, _ = svc.search_transactions(loaded_db, ADMIN, {"account": sample["receiver_account"].lower()}, page_size=500)
    assert items and all(sample["receiver_account"] in (t["sender_account"], t["receiver_account"]) for t in items)
    items, _ = svc.search_transactions(loaded_db, ADMIN, {"transaction_types": ["transfer"], "statuses": ["completed"]},
                                       page_size=1000)
    assert items and all(t["transaction_type"] == "transfer" and t["status"] == "completed" for t in items)
    # Les caractères spéciaux sont échappés : aucune injection d'expression régulière
    assert svc.search_transactions(loaded_db, ADMIN, {"transaction_id": ".*"})[1] == 0


def test_update_requires_confirmation_and_resets_sync(loaded_db):
    col = loaded_db[settings.COL_TRANSACTIONS]
    tid = col.find_one()["transaction_id"]
    col.update_one({"transaction_id": tid}, {"$set": {"synced": True}})
    with pytest.raises(svc.ConfirmationRequired) as exc:
        svc.update_transaction(loaded_db, ADMIN, tid, {"amount": 4321.0})
    assert exc.value.impact["synced"] is True and col.find_one({"transaction_id": tid})["amount"] != 4321.0

    result = svc.update_transaction(loaded_db, ADMIN, tid, {"amount": 4321.0, "status": "failed"}, confirm=True,
                                    now=NOW)
    doc = col.find_one({"transaction_id": tid})
    assert doc["amount"] == 4321.0 and doc["status"] == "failed" and doc["synced"] is False
    assert doc["updated_by"] == "admin" and set(result["changed"]) == {"amount", "status"}
    assert svc.WARN_SYNC in result["warnings"]
    event = _events(loaded_db, audit.TRANSACTION_UPDATE)[0]
    assert event["target"] == tid and event["details"]["changes"]["amount"]["after"] == 4321.0


def test_update_validation_and_immutable_id(loaded_db):
    tid = loaded_db[settings.COL_TRANSACTIONS].find_one()["transaction_id"]
    with pytest.raises(svc.TransactionValidationError):
        svc.update_transaction(loaded_db, ADMIN, tid, {"amount": 0}, confirm=True)
    with pytest.raises(svc.TransactionValidationError):
        svc.update_transaction(loaded_db, ADMIN, tid, {"transaction_id": "TRX1"}, confirm=True)
    with pytest.raises(LookupError):
        svc.update_transaction(loaded_db, ADMIN, "TRX000000000", {"amount": 1.0}, confirm=True)
    unchanged = svc.update_transaction(loaded_db, ADMIN, tid, {}, confirm=True)
    assert unchanged["changed"] == {} and _events(loaded_db, audit.TRANSACTION_UPDATE) == []


def test_update_and_delete_report_referencing_alerts(loaded_db):
    run_analysis(loaded_db, settings.ROLE_ANALYST)
    alert = loaded_db[settings.COL_ALERTS].find_one()
    tid = alert["transaction_ids"][0]
    assert alert["alert_id"] in svc.impact(loaded_db, ADMIN, tid)["alert_ids"]

    result = svc.update_transaction(loaded_db, ADMIN, tid, {"status": "pending"}, confirm=True)
    assert alert["alert_id"] in result["alert_ids"] and any("alerte" in w for w in result["warnings"])

    loaded_db[settings.COL_TRANSACTIONS].update_one({"transaction_id": tid}, {"$set": {"synced": True}})
    with pytest.raises(svc.ConfirmationRequired):
        svc.delete_transaction(loaded_db, ADMIN, tid)
    assert loaded_db[settings.COL_TRANSACTIONS].count_documents({"transaction_id": tid}) == 1

    result = svc.delete_transaction(loaded_db, ADMIN, tid, confirm=True, now=NOW)
    assert loaded_db[settings.COL_TRANSACTIONS].count_documents({"transaction_id": tid}) == 0
    assert svc.WARN_DELETE_GRAPH in result["warnings"]
    assert loaded_db[settings.COL_ALERTS].find_one({"alert_id": alert["alert_id"]})["transaction_ids"] == \
        alert["transaction_ids"]  # les alertes ne sont jamais modifiées
    event = _events(loaded_db, audit.TRANSACTION_DELETE)[0]
    assert event["target"] == tid and event["details"]["was_synced"] is True
    assert alert["alert_id"] in event["details"]["alert_ids"] and event["details"]["before"]["transaction_id"] == tid
