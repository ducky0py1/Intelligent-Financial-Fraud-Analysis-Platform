"""Historique des analyses + PDF par analyse."""
import pandas as pd
import streamlit as st

from app.ui.common import pdf_button
from src.alerts import repository as repo
from src.services.report_service import get_analysis_report


def render(db, driver, role):
    st.header("Historique des analyses")
    runs = repo.list_runs(db, 50)
    if not runs:
        st.info("Aucune analyse enregistrée.")
        return
    st.dataframe(pd.DataFrame([{"Analyse": r["analysis_id"], "Début": r["started_at"], "Statut": r["status"],
                                "Transactions": r["transactions_examined"], "Alertes": r["alerts_count"],
                                "Règles": ", ".join(r["rules_executed"])} for r in runs]), hide_index=True)
    chosen = st.selectbox("Analyse", [r["analysis_id"] for r in runs])
    pdf_button(f"hist_{chosen}", f"rapport d'analyse {chosen}",
               lambda: get_analysis_report(db, chosen, role, driver))
