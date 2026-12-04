"""Test de fumée de l'interface Streamlit (AppTest) avec une base simulée en mémoire."""
from pathlib import Path

from streamlit.testing.v1 import AppTest  # noqa: E402

from config import settings  # noqa: E402
from scripts.init_mongo import ensure_indexes  # noqa: E402
from src.db.mongo_client import get_db  # noqa: E402
from src.ingestion.importer import import_transactions  # noqa: E402

APP = str(Path(__file__).resolve().parent.parent / "app" / "streamlit_app.py")
SAMPLE = Path(__file__).resolve().parent.parent / "data" / "sample" / "transactions.json"


def test_full_analyst_flow(monkeypatch):
    monkeypatch.setattr(settings, "MONGO_URI", "mongomock://")
    db = get_db()
    db.client.drop_database(db.name)
    ensure_indexes(db)
    import_transactions(db, str(SAMPLE), "t.json", settings.ROLE_ADMIN)
    at = AppTest.from_file(APP, default_timeout=60).run()
    assert not at.exception and at.header[0].value == "Import des transactions"
    at.selectbox[0].select(settings.ROLE_ANALYST).run()
    next(b for b in at.button if "Lancer" in b.label).click().run()
    assert not at.exception and any("2 alerte" in s.value for s in at.success)
    at.sidebar.radio[0].set_value("Alertes").run()
    next(b for b in at.button if b.label == "Voir le détail").click().run()
    assert not at.exception and at.header[0].value == "Détail d'une alerte"
    next(b for b in at.button if "Préparer" in b.label).click().run()
    assert not at.exception and any("sans le graphe" in w.value for w in at.warning)
    for page in ("Historique", "Règles"):
        at.sidebar.radio[0].set_value(page).run()
        assert not at.exception
