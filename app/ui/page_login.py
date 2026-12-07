"""Connexion, reprise de session et déconnexion. Toute la logique est dans `auth_service` :
cette page ne fait qu'afficher le formulaire et ranger la session dans `st.session_state`."""
import streamlit as st

from config import settings
from src.services import auth_service

SESSION_KEY = "auth"
NOTICE_KEY = "auth_notice"


def current_user(db):
    """Retourne l'utilisateur connecté (rôle relu en base) ou None si aucune session valide."""
    session = st.session_state.get(SESSION_KEY)
    if not session:
        return None
    try:
        return auth_service.resume_session(db, session)
    except auth_service.SessionEnded as exc:
        _reset_session()
        st.session_state[NOTICE_KEY] = str(exc)
        return None


def render(db) -> None:
    st.header("Connexion")
    st.caption(settings.DISCLAIMER_FAKE_DATA)
    notice = st.session_state.pop(NOTICE_KEY, None)
    if notice:
        st.info(notice)
    with st.form("login_form"):
        username = st.text_input("Identifiant", key="login_username", autocomplete="username")
        password = st.text_input("Mot de passe", type="password", key="login_password",
                                 autocomplete="current-password")
        submitted = st.form_submit_button("Se connecter", type="primary", key="login_submit")
    if submitted:
        try:
            user = auth_service.authenticate(db, username, password)
        except auth_service.AuthenticationError as exc:
            st.error(str(exc))
            return
        except Exception:
            st.error("La connexion est momentanément impossible. Réessayez plus tard.")
            return
        _reset_session()
        st.session_state[SESSION_KEY] = auth_service.new_session(user)
        st.rerun()


def logout(db) -> None:
    auth_service.logout(db, st.session_state.get(SESSION_KEY))
    _reset_session()
    st.session_state[NOTICE_KEY] = "Vous êtes déconnecté."
    st.rerun()


def _reset_session() -> None:
    """Vide tout l'état de la session (navigation, PDF préparés, etc.)."""
    for key in list(st.session_state.keys()):
        del st.session_state[key]
