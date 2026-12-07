"""Authentification (FRAUD-28) : hachage, politique, connexion, verrouillage, session, droits, audit."""
from datetime import datetime, timedelta

import pytest

from config import settings
from scripts import create_admin
from src.audit import repository as audit
from src.auth.passwords import PasswordPolicyError, check_password_policy, hash_password, verify_password
from src.ingestion.importer import import_transactions
from src.services import auth_service
from src.services.access import AccessDenied
from src.services.analysis_service import run_analysis
from tests.conftest import SAMPLE, make_password

NOW = datetime(2026, 12, 5, 10, 0, 0)


@pytest.fixture
def admin_pwd():
    return make_password()


@pytest.fixture
def admin(db, admin_pwd):
    auth_service.bootstrap_admin(db, "admin", admin_pwd, now=NOW)
    return auth_service.CurrentUser("admin", settings.ROLE_ADMIN)


@pytest.fixture
def analyst_pwd(db, admin):
    pwd = make_password()
    auth_service.create_user(db, admin, "analyste", pwd, settings.ROLE_ANALYST, now=NOW)
    return pwd


def _events(db, action):
    return audit.list_events(db, action=action)


# --- Mots de passe ----------------------------------------------------------------
def test_hash_is_salted_and_verifiable():
    pwd = make_password()
    h1, h2 = hash_password(pwd), hash_password(pwd)
    assert h1 != h2 and pwd not in h1 and h1.startswith("$2")
    assert verify_password(pwd, h1) and verify_password(pwd, h2)
    assert not verify_password(pwd + "x", h1)
    assert not verify_password(None, h1) and not verify_password(pwd, "pas-un-hash")


@pytest.mark.parametrize("weak", ["a1b2c3", "abcdefghij", "1234567890", "", None, "é" * 40 + "1"])
def test_password_policy_rejects_weak(weak):
    with pytest.raises(PasswordPolicyError):
        check_password_policy(weak)


def test_password_policy_accepts_minimum():
    check_password_policy("abcdefg1")  # 8 caractères, une lettre, un chiffre


# --- Création d'utilisateurs ----------------------------------------------------------
def test_bootstrap_admin_stores_hash_only(db, admin, admin_pwd):
    doc = db[settings.COL_USERS].find_one({"username": "admin"})
    assert doc["role"] == settings.ROLE_ADMIN and doc["active"] is True
    assert doc["password_hash"] != admin_pwd and admin_pwd not in str(doc)
    assert doc["failed_attempts"] == 0 and doc["locked_until"] is None
    event = _events(db, audit.USER_CREATE)[0]
    assert event["actor"] == auth_service.SCRIPT_ACTOR and event["target"] == "admin"
    assert admin_pwd not in str(event) and doc["password_hash"] not in str(event)


def test_create_user_requires_admin_role(db, admin, analyst_pwd):
    analyst = auth_service.CurrentUser("analyste", settings.ROLE_ANALYST)
    with pytest.raises(AccessDenied):
        auth_service.create_user(db, analyst, "autre", make_password(), settings.ROLE_ANALYST)
    with pytest.raises(AccessDenied):
        auth_service.create_user(db, None, "autre", make_password(), settings.ROLE_ANALYST)
    assert db[settings.COL_USERS].count_documents({"username": "autre"}) == 0


def test_create_user_validation(db, admin, analyst_pwd):
    with pytest.raises(auth_service.UserAlreadyExists):
        auth_service.create_user(db, admin, " Analyste ", make_password(), settings.ROLE_ANALYST)
    with pytest.raises(ValueError):
        auth_service.create_user(db, admin, "x", make_password(), settings.ROLE_ANALYST)
    with pytest.raises(ValueError):
        auth_service.create_user(db, admin, "nouveau", make_password(), "Superviseur")
    with pytest.raises(PasswordPolicyError):
        auth_service.create_user(db, admin, "nouveau", "court1", settings.ROLE_ANALYST)
    assert db[settings.COL_USERS].count_documents({}) == 2


# --- Connexion ------------------------------------------------------------------------
def test_login_success(db, admin, analyst_pwd):
    user = auth_service.authenticate(db, "  ANALYSTE ", analyst_pwd, now=NOW)
    assert user == auth_service.CurrentUser("analyste", settings.ROLE_ANALYST)
    assert db[settings.COL_USERS].find_one({"username": "analyste"})["last_login_at"] == NOW
    event = _events(db, audit.LOGIN_SUCCESS)[0]
    assert event["actor"] == "analyste" and event["success"] is True


def test_login_failures_share_the_same_message(db, admin, analyst_pwd):
    messages = []
    for username, password in (("analyste", make_password()), ("inconnu", analyst_pwd), ("", "")):
        with pytest.raises(auth_service.AuthenticationError) as exc:
            auth_service.authenticate(db, username, password, now=NOW)
        messages.append(str(exc.value))
    assert len(set(messages)) == 1 and messages[0] == auth_service.GENERIC_LOGIN_ERROR
    reasons = {e["details"]["reason"] for e in _events(db, audit.LOGIN_FAILURE)}
    assert reasons == {"wrong_password", "unknown_user"}
    assert all(e["success"] is False for e in _events(db, audit.LOGIN_FAILURE))


def test_lockout_after_max_failures(db, admin, analyst_pwd):
    for _ in range(settings.AUTH_MAX_FAILED_ATTEMPTS):
        with pytest.raises(auth_service.AuthenticationError):
            auth_service.authenticate(db, "analyste", make_password(), now=NOW)
    doc = db[settings.COL_USERS].find_one({"username": "analyste"})
    assert doc["locked_until"] == NOW + timedelta(minutes=settings.AUTH_LOCK_MINUTES)

    # Même le bon mot de passe est refusé pendant le verrouillage, avec le même message
    with pytest.raises(auth_service.AuthenticationError):
        auth_service.authenticate(db, "analyste", analyst_pwd, now=NOW + timedelta(minutes=5))
    assert _events(db, audit.LOGIN_FAILURE)[0]["details"]["reason"] == "locked"

    # Après le délai, la connexion fonctionne et les compteurs sont remis à zéro
    later = NOW + timedelta(minutes=settings.AUTH_LOCK_MINUTES + 1)
    assert auth_service.authenticate(db, "analyste", analyst_pwd, now=later).username == "analyste"
    doc = db[settings.COL_USERS].find_one({"username": "analyste"})
    assert doc["failed_attempts"] == 0 and doc["locked_until"] is None


def test_success_resets_failed_attempts(db, admin, analyst_pwd):
    for _ in range(settings.AUTH_MAX_FAILED_ATTEMPTS - 1):
        with pytest.raises(auth_service.AuthenticationError):
            auth_service.authenticate(db, "analyste", make_password(), now=NOW)
    auth_service.authenticate(db, "analyste", analyst_pwd, now=NOW)
    with pytest.raises(auth_service.AuthenticationError):
        auth_service.authenticate(db, "analyste", make_password(), now=NOW)
    assert db[settings.COL_USERS].find_one({"username": "analyste"})["locked_until"] is None


def test_inactive_user_refused(db, admin, analyst_pwd):
    db[settings.COL_USERS].update_one({"username": "analyste"}, {"$set": {"active": False}})
    with pytest.raises(auth_service.AuthenticationError):
        auth_service.authenticate(db, "analyste", analyst_pwd, now=NOW)
    assert _events(db, audit.LOGIN_FAILURE)[0]["details"]["reason"] == "inactive"


# --- Session --------------------------------------------------------------------------
def test_session_idle_expiry(db, admin, analyst_pwd):
    user = auth_service.authenticate(db, "analyste", analyst_pwd, now=NOW)
    session = auth_service.new_session(user, now=NOW)
    t1 = NOW + timedelta(minutes=settings.SESSION_IDLE_MINUTES - 1)
    assert auth_service.resume_session(db, session, now=t1) == user
    assert session["last_activity"] == t1  # l'activité prolonge la session
    with pytest.raises(auth_service.SessionEnded):
        auth_service.resume_session(db, session, now=t1 + timedelta(minutes=settings.SESSION_IDLE_MINUTES + 1))
    assert _events(db, audit.SESSION_ENDED)[0]["details"]["reason"] == "idle_timeout"


def test_session_reads_role_and_status_from_database(db, admin, analyst_pwd):
    session = auth_service.new_session(auth_service.authenticate(db, "analyste", analyst_pwd, now=NOW), now=NOW)
    db[settings.COL_USERS].update_one({"username": "analyste"}, {"$set": {"role": settings.ROLE_ADMIN}})
    assert auth_service.resume_session(db, session, now=NOW).role == settings.ROLE_ADMIN
    db[settings.COL_USERS].update_one({"username": "analyste"}, {"$set": {"active": False}})
    with pytest.raises(auth_service.SessionEnded):
        auth_service.resume_session(db, session, now=NOW)


def test_logout_is_audited(db, admin, admin_pwd):
    session = auth_service.new_session(auth_service.authenticate(db, "admin", admin_pwd, now=NOW), now=NOW)
    auth_service.logout(db, session, now=NOW)
    assert _events(db, audit.LOGOUT)[0]["actor"] == "admin"


# --- Droits par rôle (contrôlés dans les services) -------------------------------------
def test_role_from_login_is_enforced_by_services(db, admin, admin_pwd, analyst_pwd):
    analyst = auth_service.authenticate(db, "analyste", analyst_pwd, now=NOW)
    administrator = auth_service.authenticate(db, "admin", admin_pwd, now=NOW)
    with pytest.raises(AccessDenied):
        import_transactions(db, str(SAMPLE / "transactions.json"), "t.json", analyst.role)
    assert import_transactions(db, str(SAMPLE / "transactions.json"), "t.json", administrator.role)["status"] == "accepted"
    with pytest.raises(AccessDenied):
        run_analysis(db, administrator.role)


# --- Script create_admin ----------------------------------------------------------------
def _run_script(db, inputs, passwords):
    inputs, passwords, out = iter(inputs), iter(passwords), []
    code = create_admin.main(db=db, input_fn=lambda _: next(inputs), getpass_fn=lambda _: next(passwords),
                             out=out.append)
    return code, out


def test_create_admin_script(db):
    pwd = make_password()
    code, out = _run_script(db, ["chef"], ["faible", pwd, pwd])
    assert code == 0 and any("trop faible" in line for line in out)
    assert auth_service.authenticate(db, "chef", pwd).role == settings.ROLE_ADMIN
    assert not any(pwd in line for line in out)


def test_create_admin_script_asks_before_adding_another(db):
    pwd = make_password()
    assert _run_script(db, ["chef"], [pwd, pwd])[0] == 0
    code, _ = _run_script(db, ["n"], [])
    assert code == 1 and auth_service.count_active_admins(db) == 1
    code, _ = _run_script(db, ["o", "adjoint"], [pwd, pwd + "x", pwd, pwd])
    assert code == 0 and auth_service.count_active_admins(db) == 2
