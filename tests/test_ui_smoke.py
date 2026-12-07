"""Test de fumée de l'interface Streamlit (AppTest) avec une base simulée en mémoire."""
from pathlib import Path

from streamlit.testing.v1 import AppTest  # noqa: E402

from config import settings  # noqa: E402
from scripts.init_mongo import ensure_indexes  # noqa: E402
from src.db.mongo_client import get_db  # noqa: E402
from src.ingestion.importer import import_transactions  # noqa: E402
from src.services import auth_service  # noqa: E402
from tests.conftest import make_password  # noqa: E402

APP = str(Path(__file__).resolve().parent.parent / "app" / "streamlit_app.py")
SAMPLE = Path(__file__).resolve().parent.parent / "data" / "sample" / "transactions.json"


def _login(at, username, password):
    at.text_input(key="login_username").set_value(username)
    at.text_input(key="login_password").set_value(password)
    at.button(key="login_submit").click().run()
    assert not at.exception


def test_full_analyst_flow(monkeypatch):
    monkeypatch.setattr(settings, "MONGO_URI", "mongomock://")
    db = get_db()
    db.client.drop_database(db.name)
    ensure_indexes(db)
    import_transactions(db, str(SAMPLE), "t.json", settings.ROLE_ADMIN)
    admin_pwd, analyst_pwd = make_password(), make_password()
    admin = auth_service.bootstrap_admin(db, "admin", admin_pwd)
    auth_service.create_user(db, auth_service.CurrentUser(admin["username"], admin["role"]),
                             "analyste", analyst_pwd, settings.ROLE_ANALYST)

    at = AppTest.from_file(APP, default_timeout=60).run()
    assert not at.exception and at.header[0].value == "Connexion"
    _login(at, "admin", make_password())  # mauvais mot de passe : message neutre, on reste sur la connexion
    assert at.error[0].value == auth_service.GENERIC_LOGIN_ERROR and at.header[0].value == "Connexion"
    _login(at, "admin", admin_pwd)
    assert at.header[0].value == "Import des transactions"
    at.button(key="logout").click().run()
    assert not at.exception and at.header[0].value == "Connexion"
    _login(at, "analyste", analyst_pwd)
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


def test_admin_pages(monkeypatch):
    """Pages d'administration (FRAUD-31) : affichage, création d'une transaction, garde-fou sur soi-même."""
    monkeypatch.setattr(settings, "MONGO_URI", "mongomock://")
    db = get_db()
    db.client.drop_database(db.name)
    ensure_indexes(db)
    import_transactions(db, str(SAMPLE), "t.json", settings.ROLE_ADMIN)
    admin_pwd = make_password()
    auth_service.bootstrap_admin(db, "admin", admin_pwd)

    at = AppTest.from_file(APP, default_timeout=60).run()
    _login(at, "admin", admin_pwd)
    for page, header in (("Transactions", "Transactions"), ("Utilisateurs", "Utilisateurs"),
                         ("Journal d'audit", "Journal d'audit")):
        at.sidebar.radio[0].set_value(page).run()
        assert not at.exception and at.header[0].value == header

    at.sidebar.radio[0].set_value("Transactions").run()
    at.text_input(key="new_tid").set_value("TRX999777")
    for key, value in (("new_sender", "ACC901"), ("new_receiver", "ACC902"), ("new_benef", "BEN902"),
                       ("new_device", "DEV901"), ("new_timestamp", "2026-11-20T08:15:00")):
        at.text_input(key=key).set_value(value)
    at.number_input(key="new_amount").set_value(120.0)
    at.button(key="tx_create_submit").click().run()
    assert not at.exception and any("TRX999777" in s.value for s in at.success)
    assert db[settings.COL_TRANSACTIONS].find_one({"transaction_id": "TRX999777"})["synced"] is False

    at.text_input(key="edit_tid").set_value("TRX999777").run()
    at.button(key="tx_delete_submit").click().run()  # sans confirmation : refus
    assert not at.exception and db[settings.COL_TRANSACTIONS].find_one({"transaction_id": "TRX999777"})

    at.sidebar.radio[0].set_value("Utilisateurs").run()
    at.button(key="toggle_active").click().run()  # « admin » ne peut pas se désactiver
    assert not at.exception and any("propre compte" in e.value for e in at.error)
