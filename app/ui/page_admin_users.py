"""Page Utilisateurs (Administrateur) : la logique et les contrôles sont dans `user_admin_service`."""
import pandas as pd
import streamlit as st

from config import settings
from src.auth.passwords import PasswordPolicyError
from src.services import auth_service, user_admin_service as svc
from src.services.access import AccessDenied

HANDLED = (AccessDenied, ValueError, LookupError, PasswordPolicyError)
POLICY = f"Au moins {settings.PASSWORD_MIN_LENGTH} caractères, dont une lettre et un chiffre."


def _flash(message: str) -> None:
    st.session_state["users_flash"] = message


def render(db, driver, user):
    st.header("Utilisateurs")
    flash = st.session_state.pop("users_flash", None)
    if flash:
        st.success(flash)

    rows = svc.list_users(db, user)
    st.dataframe(pd.DataFrame([{
        "Identifiant": u["username"], "Rôle": u["role"], "Actif": "oui" if u.get("active") else "non",
        "Dernière connexion": u.get("last_login_at"), "Verrouillé jusqu'à": u.get("locked_until"),
        "Créé le": u.get("created_at"), "Créé par": u.get("created_by"),
    } for u in rows]), hide_index=True)

    st.subheader("Créer un utilisateur")
    with st.form("create_user", clear_on_submit=True):
        c1, c2 = st.columns(2)
        username = c1.text_input("Identifiant", key="new_username", help="3 à 32 caractères : a-z, 0-9, . _ -")
        role = c2.selectbox("Rôle", settings.ROLES, index=1, key="new_role")
        password = st.text_input("Mot de passe initial", type="password", key="new_password", help=POLICY,
                                 autocomplete="new-password")
        if st.form_submit_button("Créer", key="create_user_submit"):
            try:
                svc.create_user(db, user, username, password, role)
                _flash(f"Utilisateur « {auth_service.validate_username(username)} » créé.")
                st.rerun()
            except HANDLED as exc:
                st.error(str(exc))

    st.subheader("Modifier un utilisateur")
    names = [u["username"] for u in rows]
    target = st.selectbox("Utilisateur", names, key="edit_user")
    if not target:
        return
    current = next(u for u in rows if u["username"] == target)
    c1, c2 = st.columns(2)
    with c1.form("change_role"):
        new_role = st.selectbox("Nouveau rôle", settings.ROLES, index=settings.ROLES.index(current["role"]),
                                key=f"edit_role_{target}")
        if st.form_submit_button("Changer le rôle", key="change_role_submit"):
            try:
                svc.change_role(db, user, target, new_role)
                _flash(f"Rôle de « {target} » : {new_role}.")
                st.rerun()
            except HANDLED as exc:
                st.error(str(exc))
    with c2.form("reset_password", clear_on_submit=True):
        new_password = st.text_input("Nouveau mot de passe", type="password", key="reset_password_value",
                                     help=POLICY, autocomplete="new-password")
        if st.form_submit_button("Réinitialiser le mot de passe", key="reset_password_submit"):
            try:
                svc.reset_password(db, user, target, new_password)
                _flash(f"Mot de passe de « {target} » réinitialisé (compte déverrouillé).")
                st.rerun()
            except HANDLED as exc:
                st.error(str(exc))

    active = bool(current.get("active"))
    label = "Désactiver le compte" if active else "Réactiver le compte"
    if st.button(label, key="toggle_active"):
        try:
            svc.set_active(db, user, target, not active)
            _flash(f"Compte « {target} » {'désactivé' if active else 'réactivé'}.")
            st.rerun()
        except HANDLED as exc:
            st.error(str(exc))
