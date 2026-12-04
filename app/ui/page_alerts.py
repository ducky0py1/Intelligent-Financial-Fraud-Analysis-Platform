"""Liste des alertes (filtres combinables) et détail d'une alerte."""
from datetime import datetime, time

import pandas as pd
import streamlit as st

from app.ui.common import pdf_button, priority_label
from config import settings
from src.alerts import repository as repo
from src.services.report_service import get_alert_report

PAGE_SIZE = 25


def _open_detail(alert_id: str) -> None:
    """Callback : exécuté AVANT la création du widget de navigation (sinon Streamlit refuse la modification)."""
    st.session_state["selected_alert"] = alert_id
    st.session_state["nav"] = "Détail d'alerte"


def render_list(db, driver, role):
    st.header("Alertes")
    c1, c2, c3 = st.columns(3)
    rules = c1.multiselect("Règle", list(settings.RULE_NAMES), format_func=lambda c: f"{c} · {settings.RULE_NAMES[c]}")
    prios = c2.multiselect("Priorité", [settings.PRIORITY_HIGH, settings.PRIORITY_MEDIUM, settings.PRIORITY_LOW])
    period = c3.date_input("Période", value=(), help="Date de l'événement détecté")
    d_from = d_to = None
    if len(period) == 2:
        d_from, d_to = datetime.combine(period[0], time.min), datetime.combine(period[1], time.max)
    match = repo.build_match(rules, prios, d_from, d_to)
    _, total = repo.list_alerts(db, match, limit=1)
    pages = max(1, -(-total // PAGE_SIZE))
    page = st.number_input("Page", 1, pages, 1) if pages > 1 else 1
    alerts, _ = repo.list_alerts(db, match, limit=PAGE_SIZE, skip=(page - 1) * PAGE_SIZE)
    st.caption(f"{total} alerte(s)")
    if not alerts:
        st.info("Aucune alerte ne correspond à ces filtres.")
        return
    df = pd.DataFrame([{"Alerte": a["alert_id"], "Règle": a["rule_code"], "Priorité": priority_label(a["priority"]),
                        "Entités": ", ".join(a["involved_beneficiaries"] + a["involved_devices"]
                                             + a["involved_accounts"][:3]),
                        "Transactions": len(a["transaction_ids"]), "Détectée le": a["created_at"]} for a in alerts])
    st.dataframe(df, hide_index=True, width="stretch")
    chosen = st.selectbox("Ouvrir le détail de l'alerte", [a["alert_id"] for a in alerts])
    st.button("Voir le détail", on_click=_open_detail, args=(chosen,))


def render_detail(db, driver, role):
    st.header("Détail d'une alerte")
    alert_id = st.session_state.get("selected_alert")
    if not alert_id:
        st.info("Sélectionnez une alerte dans la liste.")
        return
    alert = repo.get_alert_with_transactions(db, alert_id)
    if not alert:
        st.error(f"Alerte {alert_id} introuvable.")
        return
    txs = alert.pop("transactions", [])
    st.subheader(f"{alert['alert_id']} · {alert['rule_code']} {alert['rule_name']}")
    st.markdown(f"**Priorité :** {priority_label(alert['priority'])}  (ordre d'examen conseillé, pas une probabilité)")
    st.write(alert["description"])
    rep = repo.repeat_info(db, alert["fingerprint"], alert["analysis_id"])
    if rep["count"]:
        st.info(f"Alerte répétée : déjà détectée dans {rep['count']} analyse(s) précédente(s).")
    ev = alert.get("evidence", {})
    if "observed_value" in ev:
        st.markdown(f"**Critère :** valeur observée **{ev['observed_value']}** ≥ seuil **{ev.get('threshold')}**")
    with st.expander("Preuves (evidence) et seuils utilisés"):
        st.json({"evidence": ev, "thresholds": alert.get("thresholds_snapshot")}, expanded=False)
    st.markdown(f"**Comptes :** {', '.join(alert['involved_accounts']) or '-'}  \n"
                f"**Appareils :** {', '.join(alert['involved_devices']) or '-'}  \n"
                f"**Bénéficiaires :** {', '.join(alert['involved_beneficiaries']) or '-'}")
    st.subheader("Transactions")
    st.dataframe(pd.DataFrame(txs).drop(columns=["_id"], errors="ignore"), hide_index=True)
    # Emplacement du sous-graphe Neo4j (Membre B) : module optionnel
    try:
        from app.ui.graph_view import render_subgraph  # noqa: F401  (fourni par le Membre B)
        render_subgraph(driver, alert["involved_accounts"])
    except ImportError:
        st.caption("Visualisation du graphe : à venir (Membre B).")
    pdf_button(f"alert_{alert_id}", f"rapport de l'alerte {alert_id}",
               lambda: get_alert_report(db, alert_id, role, driver))
