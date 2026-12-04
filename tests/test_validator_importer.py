import io
import json
from pathlib import Path

import pytest

from config import settings
from src.ingestion.importer import import_transactions
from src.ingestion.validator import validate_records
from src.services.access import AccessDenied

SAMPLE = Path(__file__).resolve().parent.parent / "data" / "sample"
GOOD = {"transaction_id": "TRX0001", "timestamp": "2026-11-01T10:00:00", "sender_account": "ACC001",
        "receiver_account": "ACC002", "beneficiary_id": "BEN001", "device_id": "DEV001", "amount": 100,
        "currency": "MAD", "transaction_type": "transfer", "status": "completed"}


def test_valid_record():
    assert not validate_records([dict(GOOD)], set()).errors


@pytest.mark.parametrize("change,field", [
    ({"amount": -5}, "amount"), ({"amount": 0}, "amount"), ({"currency": "XXX"}, "currency"),
    ({"timestamp": "pas-une-date"}, "timestamp"), ({"transaction_id": "ABC"}, "transaction_id"),
    ({"receiver_account": "ACC001"}, "receiver_account"), ({"sender_account": ""}, "sender_account"),
])
def test_invalid_field_detected(change, field):
    res = validate_records([{**GOOD, **change}], set())
    assert any(e["field"] == field for e in res.errors)


def test_duplicate_in_file_and_base():
    assert validate_records([dict(GOOD), dict(GOOD)], set()).errors
    assert validate_records([dict(GOOD)], {"TRX0001"}).errors


def test_import_sample_accepted(db):
    s = import_transactions(db, str(SAMPLE / "transactions.json"), "t.json", settings.ROLE_ADMIN)
    assert s["status"] == "accepted" and s["inserted"] >= 500
    assert db[settings.COL_TRANSACTIONS].count_documents({"synced": False}) == s["inserted"]


def test_import_csv_flat_columns(db):
    s = import_transactions(db, str(SAMPLE / "transactions.csv"), "t.csv", settings.ROLE_ADMIN)
    assert s["status"] == "accepted"
    assert "channel" in db[settings.COL_TRANSACTIONS].find_one()["context"]


def test_invalid_file_fully_rejected(db):
    s = import_transactions(db, str(SAMPLE / "transactions_invalid.csv"), "bad.csv", settings.ROLE_ADMIN)
    expected = json.loads((SAMPLE / "invalid_expected_errors.json").read_text(encoding="utf-8"))
    assert s["status"] == "rejected" and s["inserted"] == 0
    assert db[settings.COL_TRANSACTIONS].count_documents({}) == 0
    assert {(e["line"], e["field"]) for e in expected} <= {(e["line"], e["field"]) for e in s["errors"]}


def test_reimport_rejected_as_duplicates(loaded_db):
    s = import_transactions(loaded_db, str(SAMPLE / "transactions.json"), "t.json", settings.ROLE_ADMIN)
    assert s["status"] == "rejected"


def test_unreadable_and_unsupported(db):
    assert import_transactions(db, io.BytesIO(b"{pas du json"), "x.json", settings.ROLE_ADMIN)["status"] == "rejected"
    assert import_transactions(db, io.BytesIO(b"abc"), "x.txt", settings.ROLE_ADMIN)["status"] == "rejected"


def test_analyst_cannot_import(db):
    with pytest.raises(AccessDenied):
        import_transactions(db, str(SAMPLE / "transactions.json"), "t.json", settings.ROLE_ANALYST)


def test_imports_are_logged(db):
    import_transactions(db, str(SAMPLE / "transactions_invalid.csv"), "bad.csv", settings.ROLE_ADMIN)
    assert db[settings.COL_IMPORTS].count_documents({}) == 1
