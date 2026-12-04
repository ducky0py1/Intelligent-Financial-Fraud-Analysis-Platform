"""Tableau de bord (Analyste) : lancer une analyse, indicateurs, graphiques, PDF de l'analyse."""
import pandas as pd
import streamlit as st

from app.ui.common import pdf_button
from src.alerts import repository as repo
from src.services.analysis_service import run_analysis
from src.services.report_service import get_analysis_report


def render(db, driver, role):
    st.header("Tableau de bord")
    if st.button("▶️ Lancer une analyse", type="primary"):
        with st.spinner("Analyse en cours…"):
            run = run_analysis(db, role, neo4j_driver=driver)
        (st.success if run["status"] == "success" else st.error)(
            f"Analyse {run['analysis_id']} : {run['alerts_count']} alerte(s), statut « {run['status']} ».")
        for e in run.get("errors", []):
            st.warning(f"[{e['rule_code']}] {e['message']}")

    run = repo.latest_run(db)
    if not run:
        st.info("Aucune analyse pour l'instant. Importez des données puis lancez une analyse.")
        return
    stats = repo.alert_stats(db, repo.build_match(analysis_id=run["analysis_id"]))
    c1, c2, c3 = st.columns(3)
    c1.metric("Transactions examinées", run["transactions_examined"])
    c2.metric("Alertes (dernière analyse)", stats["total"])
    c3.metric("Règles exécutées", ", ".join(run["rules_executed"]) or "-")
    if run.get("sync_status") and not run["sync_status"].get("consistent"):
        st.warning("Le graphe Neo4j n'est pas synchronisé avec MongoDB.")
    if stats["total"] == 0:
        st.success("Aucune règle déclenchée sur ce jeu de données.")
    else:
        left, right = st.columns(2)
        left.subheader("Par règle")
        left.bar_chart(pd.DataFrame(stats["by_rule"]).set_index("_id")["n"])
        right.subheader("Par priorité")
        right.bar_chart(pd.DataFrame(stats["by_priority"]).set_index("_id")["n"])
        if stats["by_day"]:
            st.subheader("Alertes par jour")
            st.line_chart(pd.DataFrame(stats["by_day"]).set_index("_id")["n"])
        a, b = st.columns(2)
        a.subheader("Comptes récurrents")
        a.dataframe(pd.DataFrame(stats["top_accounts"]).rename(columns={"_id": "Compte", "n": "Alertes"}),
                    hide_index=True)
        b.subheader("Appareils récurrents")
        b.dataframe(pd.DataFrame(stats["top_devices"]).rename(columns={"_id": "Appareil", "n": "Alertes"}),
                    hide_index=True)
    pdf_button(f"run_{run['analysis_id']}", f"rapport d'analyse {run['analysis_id']}",
               lambda: get_analysis_report(db, run["analysis_id"], role, driver))
