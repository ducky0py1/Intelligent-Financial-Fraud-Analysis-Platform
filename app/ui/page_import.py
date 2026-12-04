"""Page Import (Administrateur) : dépôt d'un fichier CSV/JSON, rapport d'erreurs, synchronisation Neo4j."""
import pandas as pd
import streamlit as st

from config import settings
from src.alerts import repository as repo
from src.ingestion.importer import import_transactions


def render(db, driver, role):
    st.header("Import des transactions")
    stats = repo.transaction_stats(db)
    c1, c2 = st.columns(2)
    c1.metric("Transactions en base", stats["total"])
    c2.metric("Non synchronisées vers Neo4j", stats["not_synced"])

    st.caption("Formats acceptés : CSV ou JSON (20 Mo max). Si une seule ligne est invalide, "
               "tout le fichier est rejeté : rien n'est importé.")
    file = st.file_uploader("Fichier de transactions", type=["csv", "json"])
    if file and st.button("Importer", type="primary"):
        with st.spinner("Import en cours…"):
            summary = import_transactions(db, file.getvalue(), file.name, role)
        st.session_state["last_import"] = summary

    s = st.session_state.get("last_import")
    if s:
        if s["status"] == "accepted":
            st.success(f"Import accepté : {s['inserted']} transaction(s) insérée(s) sur {s['read']} lue(s).")
        elif s["status"] == "rejected":
            st.error(f"Fichier rejeté : {len(s['errors'])} erreur(s), aucune transaction importée.")
        else:
            st.error("Import échoué (erreur technique). Aucune donnée n'a été confirmée.")
        if s["errors"]:
            st.dataframe(pd.DataFrame(s["errors"]).rename(
                columns={"line": "Ligne", "field": "Champ", "message": "Erreur"}), hide_index=True)

    st.subheader("Synchronisation vers Neo4j")
    try:
        from src.sync.mongo_to_neo4j import sync_pending  # module du Membre B
    except ImportError:
        st.info("Le module de synchronisation (Membre B) n'est pas encore disponible.")
        return
    if driver is None:
        st.warning("Neo4j n'est pas configuré ou injoignable.")
    elif st.button("Synchroniser maintenant"):
        try:
            with st.spinner("Synchronisation…"):
                result = sync_pending(db, driver)
            st.success(f"Synchronisation terminée : {result}")
        except Exception:
            st.error("La synchronisation a échoué. Vérifiez que Neo4j est démarré.")

    with st.expander("Historique des imports"):
        logs = list(db[settings.COL_IMPORTS].find({}, {"_id": 0, "errors": 0}).sort("imported_at", -1).limit(20))
        st.dataframe(pd.DataFrame(logs), hide_index=True) if logs else st.write("Aucun import.")
