"""Page Journal d'audit (Administrateur, lecture seule)."""
import pandas as pd
import streamlit as st

from src.audit import repository as audit
from src.services import user_admin_service as svc

ACTIONS = [audit.LOGIN_SUCCESS, audit.LOGIN_FAILURE, audit.LOGOUT, audit.SESSION_ENDED, audit.USER_CREATE,
           audit.USER_UPDATE, audit.TRANSACTION_CREATE, audit.TRANSACTION_UPDATE, audit.TRANSACTION_DELETE]


def render(db, driver, user):
    st.header("Journal d'audit")
    c1, c2 = st.columns(2)
    action = c1.selectbox("Action", ["Toutes"] + ACTIONS, key="audit_action")
    actor = c2.text_input("Auteur", key="audit_actor")
    events = svc.list_audit_events(db, user, action=None if action == "Toutes" else action, actor_filter=actor)
    st.caption(f"{len(events)} événement(s) (200 plus récents au maximum)")
    if not events:
        st.info("Aucun événement.")
        return
    st.dataframe(pd.DataFrame([{
        "Date": e["timestamp"], "Action": e["action"], "Auteur": e["actor"], "Cible": e.get("target"),
        "Succès": "oui" if e.get("success") else "non", "Détails": str(e.get("details") or ""),
    } for e in events]), hide_index=True)
