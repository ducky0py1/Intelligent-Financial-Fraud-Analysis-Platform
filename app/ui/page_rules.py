"""Règles de détection (lecture seule) : description et seuils."""
import streamlit as st

from config import settings

DESCRIPTIONS = {
    "R1": "Plusieurs comptes utilisent le même appareil dans une fenêtre de temps (partage d'appareil).",
    "R2": "Plusieurs comptes distincts envoient de l'argent au même bénéficiaire dans une fenêtre de 24 h.",
    "R3": "Chaîne de transferts rapides A → B → C… entre comptes, dans une fenêtre de 24 h.",
}


def render(db, driver, role):
    st.header("Règles de détection")
    st.caption("Lecture seule : les seuils sont définis dans la configuration (config/settings.py).")
    for code, name in settings.RULE_NAMES.items():
        with st.expander(f"{code} · {name}", expanded=True):
            st.write(DESCRIPTIONS.get(code, ""))
            st.write(f"**Priorité par défaut :** {settings.PRIORITY_BY_RULE.get(code)}")
            st.json(settings.THRESHOLDS.get(code, {}), expanded=False)
