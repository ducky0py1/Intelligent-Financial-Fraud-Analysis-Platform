"""Point d'entrée Streamlit :  streamlit run app/streamlit_app.py
Authentification réelle (décision n°9) : le rôle vient du compte connecté, relu en base à chaque
rechargement ; les droits restent contrôlés dans les services (`require_role`)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import streamlit as st  # noqa: E402

from app.ui import (common, page_admin_transactions, page_admin_users, page_alerts, page_audit,  # noqa: E402
                    page_dashboard, page_history, page_import, page_login, page_rules)
from config import settings  # noqa: E402

st.set_page_config(page_title=settings.APP_NAME, page_icon="🛡️", layout="wide")



def _with_role(render):
    """Les pages historiques reçoivent le rôle ; les pages d'administration reçoivent l'utilisateur
    (son identifiant est nécessaire pour l'audit et les règles de gestion)."""
    return lambda db, driver, user: render(db, driver, user.role)


PAGES = {
    settings.ROLE_ADMIN: {
        "Import": _with_role(page_import.render), "Transactions": page_admin_transactions.render,
        "Utilisateurs": page_admin_users.render, "Journal d'audit": page_audit.render,
        "Règles": _with_role(page_rules.render)},
    settings.ROLE_ANALYST: {
        "Tableau de bord": _with_role(page_dashboard.render), "Alertes": _with_role(page_alerts.render_list),
        "Détail d'alerte": _with_role(page_alerts.render_detail), "Historique": _with_role(page_history.render),
        "Règles": _with_role(page_rules.render)},
}

st.sidebar.title("🛡️ " + settings.APP_NAME)

db = common.db_connection()
try:
    from src.db.mongo_client import ping
    ping(db)
except Exception:
    st.error("MongoDB est injoignable. Vérifiez qu'il est démarré et que MONGO_URI est correct (fichier .env).")
    st.stop()

user = page_login.current_user(db)
if user is None:
    st.sidebar.caption(settings.DISCLAIMER_FAKE_DATA)
    page_login.render(db)
    st.stop()

st.sidebar.markdown(f"**{user.username}**")
st.sidebar.caption(user.role)
if st.sidebar.button("Se déconnecter", key="logout"):
    page_login.logout(db)
st.sidebar.caption(settings.DISCLAIMER_FAKE_DATA)

pages = PAGES[user.role]
if st.session_state.get("nav") not in pages:
    st.session_state["nav"] = next(iter(pages))
st.sidebar.radio("Navigation", list(pages), key="nav")
pages[st.session_state["nav"]](db, common.neo4j_connection(), user)
