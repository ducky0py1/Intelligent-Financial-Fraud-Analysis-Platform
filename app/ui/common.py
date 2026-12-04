"""Éléments partagés de l'interface : connexions (mises en cache), formatage, bouton PDF."""
import streamlit as st

from config import settings
from src.db.mongo_client import get_db
from src.db.neo4j_client import get_driver

PRIORITY_ICON = {settings.PRIORITY_HIGH: "🔴", settings.PRIORITY_MEDIUM: "🟠", settings.PRIORITY_LOW: "🟢"}


@st.cache_resource(show_spinner=False)
def db_connection():
    return get_db()


@st.cache_resource(show_spinner=False)
def neo4j_connection():
    try:
        return get_driver()
    except Exception:
        return None


def priority_label(priority: str) -> str:
    """La priorité est toujours écrite en toutes lettres (jamais la couleur seule)."""
    return f"{PRIORITY_ICON.get(priority, '')} {priority}"


def pdf_button(key: str, label: str, producer) -> None:
    """Motif « Préparer le PDF » → bouton de téléchargement.
    `producer()` retourne un ReportResult ; les erreurs sont affichées sans trace technique."""
    if st.button(f"Préparer le PDF : {label}", key=f"prep_{key}"):
        try:
            with st.spinner("Génération du PDF…"):
                st.session_state[f"pdf_{key}"] = producer()
        except (LookupError, ValueError, PermissionError) as exc:
            st.session_state.pop(f"pdf_{key}", None)
            st.error(str(exc))
        except Exception:
            st.session_state.pop(f"pdf_{key}", None)
            st.error("Le PDF n'a pas pu être généré. Réessayez ou consultez les journaux.")
    result = st.session_state.get(f"pdf_{key}")
    if result:
        for w in result.warnings:
            st.warning(w)
        st.download_button("⬇️ Télécharger le PDF", result.pdf, file_name=result.filename,
                           mime="application/pdf", key=f"dl_{key}")
