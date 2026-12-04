"""Point d'entrée Streamlit :  streamlit run app/streamlit_app.py
Rôles simulés (sans authentification réelle, hors périmètre) ; les droits sont aussi contrôlés dans les services."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import streamlit as st  # noqa: E402

from app.ui import common, page_alerts, page_dashboard, page_history, page_import, page_rules  # noqa: E402
from config import settings  # noqa: E402

st.set_page_config(page_title=settings.APP_NAME, page_icon="🛡️", layout="wide")

PAGES = {
    settings.ROLE_ADMIN: {"Import": page_import.render, "Règles": page_rules.render},
    settings.ROLE_ANALYST: {
        "Tableau de bord": page_dashboard.render, "Alertes": page_alerts.render_list,
        "Détail d'alerte": page_alerts.render_detail, "Historique": page_history.render,
        "Règles": page_rules.render},
}

st.sidebar.title("🛡️ " + settings.APP_NAME)
role = st.sidebar.selectbox("Rôle (simulé)", list(PAGES))
st.sidebar.caption(settings.DISCLAIMER_FAKE_DATA)

db = common.db_connection()
try:
    from src.db.mongo_client import ping
    ping(db)
except Exception:
    st.error("MongoDB est injoignable. Vérifiez qu'il est démarré et que MONGO_URI est correct (fichier .env).")
    st.stop()

pages = PAGES[role]
if st.session_state.get("nav") not in pages:
    st.session_state["nav"] = next(iter(pages))
st.sidebar.radio("Navigation", list(pages), key="nav")
pages[st.session_state["nav"]](db, common.neo4j_connection(), role)
