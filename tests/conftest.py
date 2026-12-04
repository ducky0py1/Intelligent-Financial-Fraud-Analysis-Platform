import json
from pathlib import Path

import mongomock
import pytest

from config import settings
from scripts.init_mongo import ensure_indexes
from src.ingestion.importer import import_transactions

SAMPLE = Path(__file__).resolve().parent.parent / "data" / "sample"


@pytest.fixture
def db():
    d = mongomock.MongoClient().test_fraud
    ensure_indexes(d)
    return d


@pytest.fixture
def loaded_db(db):
    summary = import_transactions(db, str(SAMPLE / "transactions.json"), "transactions.json", settings.ROLE_ADMIN)
    assert summary["status"] == "accepted"
    return db


@pytest.fixture
def ground_truth():
    return json.loads((SAMPLE / "ground_truth.json").read_text(encoding="utf-8"))
