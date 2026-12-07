"""Gestion des utilisateurs (FRAUD-31) : droits, règles de gestion, audit."""
from datetime import datetime, timedelta

import pytest

from config import settings
from src.audit import repository as audit
from src.auth.passwords import PasswordPolicyError
from src.services import auth_service, user_admin_service as svc
from src.services.access import AccessDenied
from tests.conftest import make_password

NOW = datetime(2026, 12, 7, 9, 0, 0)
ADMIN = auth_service.CurrentUser("admin", settings.ROLE_ADMIN)
ANALYST = auth_service.CurrentUser("analyste", settings.ROLE_ANALYST)


@pytest.fixture
def users_db(db):
    auth_service.bootstrap_admin(db, "admin", make_password(), now=NOW)
    svc.create_user(db, ADMIN, "analyste", make_password(), settings.ROLE_ANALYST, now=NOW)
    return db


def _updates(db):
    return audit.list_events(db, action=audit.USER_UPDATE)


def test_analyst_cannot_manage_users(users_db):
    for call in (lambda: svc.list_users(users_db, ANALYST),
                 lambda: svc.create_user(users_db, ANALYST, "x-user", make_password(), settings.ROLE_ANALYST),
                 lambda: svc.change_role(users_db, ANALYST, "analyste", settings.ROLE_ADMIN),
                 lambda: svc.set_active(users_db, ANALYST, "admin", False),
                 lambda: svc.reset_password(users_db, ANALYST, "admin", make_password()),
                 lambda: svc.list_audit_events(users_db, ANALYST)):
        with pytest.raises(AccessDenied):
            call()
    assert _updates(users_db) == []


def test_list_users_never_exposes_hash(users_db):
    rows = svc.list_users(users_db, ADMIN)
    assert [u["username"] for u in rows] == ["admin", "analyste"]
    assert all("password_hash" not in u and "_id" not in u for u in rows)


def test_change_role_and_audit(users_db):
    assert svc.change_role(users_db, ADMIN, "analyste", settings.ROLE_ADMIN, now=NOW)["role"] == settings.ROLE_ADMIN
    event = _updates(users_db)[0]
    assert event["actor"] == "admin" and event["target"] == "analyste"
    assert event["details"] == {"field": "role", "before": settings.ROLE_ANALYST, "after": settings.ROLE_ADMIN}
    with pytest.raises(ValueError):
        svc.change_role(users_db, ADMIN, "analyste", "Superviseur")
    with pytest.raises(LookupError):
        svc.change_role(users_db, ADMIN, "fantome", settings.ROLE_ANALYST)


def test_admin_cannot_demote_or_deactivate_self(users_db):
    with pytest.raises(svc.UserRuleViolation):
        svc.change_role(users_db, ADMIN, "admin", settings.ROLE_ANALYST)
    with pytest.raises(svc.UserRuleViolation):
        svc.set_active(users_db, ADMIN, "admin", False)
    assert auth_service.count_active_admins(users_db) == 1 and _updates(users_db) == []


def test_last_active_admin_is_protected(users_db):
    # Un second administrateur (« chef ») tente de retirer le seul autre administrateur actif
    svc.change_role(users_db, ADMIN, "analyste", settings.ROLE_ADMIN)
    chef = auth_service.CurrentUser("analyste", settings.ROLE_ADMIN)
    svc.set_active(users_db, chef, "admin", False)               # possible : il reste « analyste »
    with pytest.raises(svc.UserRuleViolation):                   # mais pas l'inverse
        svc.set_active(users_db, ADMIN, "analyste", False)
    svc.set_active(users_db, chef, "admin", True)
    svc.change_role(users_db, chef, "admin", settings.ROLE_ANALYST)
    with pytest.raises(svc.UserRuleViolation):
        svc.change_role(users_db, ADMIN, "analyste", settings.ROLE_ANALYST)
    assert auth_service.count_active_admins(users_db) == 1


def test_deactivate_and_reactivate(users_db):
    pwd = make_password()
    svc.reset_password(users_db, ADMIN, "analyste", pwd)
    svc.set_active(users_db, ADMIN, "analyste", False, now=NOW)
    with pytest.raises(auth_service.AuthenticationError):
        auth_service.authenticate(users_db, "analyste", pwd)
    assert users_db[settings.COL_USERS].count_documents({"username": "analyste"}) == 1  # pas de suppression
    svc.set_active(users_db, ADMIN, "analyste", True, now=NOW)
    assert auth_service.authenticate(users_db, "analyste", pwd).role == settings.ROLE_ANALYST
    fields = [(e["details"]["field"], e["details"].get("after")) for e in _updates(users_db)]
    assert ("active", False) in fields and ("active", True) in fields


def test_reset_password_unlocks_and_is_audited_without_secret(users_db):
    for _ in range(settings.AUTH_MAX_FAILED_ATTEMPTS):
        with pytest.raises(auth_service.AuthenticationError):
            auth_service.authenticate(users_db, "analyste", make_password(), now=NOW)
    with pytest.raises(PasswordPolicyError):
        svc.reset_password(users_db, ADMIN, "analyste", "court")
    pwd = make_password()
    svc.reset_password(users_db, ADMIN, "analyste", pwd, now=NOW)
    assert auth_service.authenticate(users_db, "analyste", pwd, now=NOW + timedelta(minutes=1))
    event = _updates(users_db)[0]
    assert event["details"] == {"field": "password"} and pwd not in str(event)


def test_audit_listing_filters(users_db):
    events = svc.list_audit_events(users_db, ADMIN, action=audit.USER_CREATE)
    assert {e["target"] for e in events} == {"admin", "analyste"}
    assert all(e["actor"] == "admin" for e in svc.list_audit_events(users_db, ADMIN, actor_filter=" ADMIN "))
