"""Page Transactions (Administrateur) : recherche, création, modification, suppression.
Validation, confirmation, droits et audit sont dans `transaction_admin_service`."""
from datetime import datetime, time

import pandas as pd
import streamlit as st

from config import settings
from src.services import transaction_admin_service as svc
from src.services.access import AccessDenied

HANDLED = (AccessDenied, LookupError)


def _flash(success: str | None, warnings: list[str]) -> None:
    """Messages affichés après le rechargement qui suit une écriture."""
    st.session_state["tx_flash"] = {"success": success, "warnings": warnings}


def _show_validation(exc: svc.TransactionValidationError) -> None:
    st.error("Transaction refusée : corrigez les champs indiqués.")
    st.dataframe(pd.DataFrame(exc.errors).drop(columns=["line"], errors="ignore")
                 .rename(columns={"field": "Champ", "message": "Erreur"}), hide_index=True)


def _impact_text(info: dict) -> list[str]:
    lines = []
    if info["alert_ids"]:
        lines.append(f"Alertes qui citent cette transaction : {', '.join(info['alert_ids'])} "
                     "(elles ne seront pas modifiées).")
    lines.append("Déjà synchronisée vers Neo4j : le graphe devra être resynchronisé." if info["synced"]
                 else "Pas encore synchronisée vers Neo4j.")
    return lines


def _fields(prefix: str, doc: dict | None = None) -> dict:
    """Champs de saisie communs à la création et à la modification."""
    doc = doc or {}
    ctx = doc.get("context") or {}
    ts = doc.get("timestamp")
    c1, c2, c3 = st.columns(3)
    values = {
        "sender_account": c1.text_input("Compte émetteur", doc.get("sender_account", ""), key=f"{prefix}_sender",
                                        placeholder="ACC001"),
        "receiver_account": c2.text_input("Compte récepteur", doc.get("receiver_account", ""),
                                          key=f"{prefix}_receiver", placeholder="ACC002"),
        "beneficiary_id": c3.text_input("Bénéficiaire", doc.get("beneficiary_id", ""), key=f"{prefix}_benef",
                                        placeholder="BEN002"),
        "device_id": c1.text_input("Appareil", doc.get("device_id", ""), key=f"{prefix}_device",
                                   placeholder="DEV001"),
        "amount": c2.number_input("Montant", min_value=0.0, value=float(doc.get("amount", 0.0)), step=10.0,
                                  format="%.2f", key=f"{prefix}_amount"),
        "currency": c3.selectbox("Devise", sorted(settings.ALLOWED_CURRENCIES), key=f"{prefix}_currency",
                                 index=sorted(settings.ALLOWED_CURRENCIES).index(doc.get("currency", "MAD"))),
        "timestamp": c1.text_input("Date et heure (ISO)", ts.isoformat() if isinstance(ts, datetime) else "",
                                   key=f"{prefix}_timestamp", placeholder="2026-11-18T10:30:00"),
        "transaction_type": c2.selectbox("Type", sorted(settings.ALLOWED_TYPES), key=f"{prefix}_type",
                                         index=sorted(settings.ALLOWED_TYPES).index(doc.get("transaction_type",
                                                                                            "transfer"))),
        "status": c3.selectbox("Statut", sorted(settings.ALLOWED_STATUSES), key=f"{prefix}_status",
                               index=sorted(settings.ALLOWED_STATUSES).index(doc.get("status", "completed"))),
        "channel": c1.text_input("Canal (facultatif)", ctx.get("channel", ""), key=f"{prefix}_channel"),
        "ip_country": c2.text_input("Pays IP (facultatif)", ctx.get("ip_country", ""), key=f"{prefix}_country"),
    }
    return {k: (v.strip().upper() if k.endswith(("_account", "_id")) and isinstance(v, str) else v)
            for k, v in values.items()}


def render(db, driver, user):
    st.header("Transactions")
    flash = st.session_state.pop("tx_flash", None)
    if flash:
        if flash["success"]:
            st.success(flash["success"])
        for warning in flash["warnings"]:
            st.warning(warning)

    # --- Recherche --------------------------------------------------------------
    st.subheader("Rechercher")
    c1, c2, c3, c4 = st.columns(4)
    filters = {"transaction_id": c1.text_input("Identifiant (début)", key="f_tid"),
               "account": c2.text_input("Compte (émetteur ou récepteur)", key="f_account"),
               "device_id": c3.text_input("Appareil", key="f_device"),
               "beneficiary_id": c4.text_input("Bénéficiaire", key="f_benef")}
    c1, c2, c3 = st.columns(3)
    filters["transaction_types"] = c1.multiselect("Type", sorted(settings.ALLOWED_TYPES), key="f_types")
    filters["statuses"] = c2.multiselect("Statut", sorted(settings.ALLOWED_STATUSES), key="f_statuses")
    period = c3.date_input("Période", value=(), key="f_period")
    if len(period) == 2:
        filters["date_from"] = datetime.combine(period[0], time.min)
        filters["date_to"] = datetime.combine(period[1], time.max)

    _, total = svc.search_transactions(db, user, filters, page_size=1)
    pages = max(1, -(-total // svc.PAGE_SIZE))
    page = st.number_input("Page", 1, pages, 1, key="f_page") if pages > 1 else 1
    items, _ = svc.search_transactions(db, user, filters, page=page)
    st.caption(f"{total} transaction(s)")
    if items:
        st.dataframe(pd.DataFrame([{
            "Transaction": t["transaction_id"], "Date": t["timestamp"], "Émetteur": t["sender_account"],
            "Récepteur": t["receiver_account"], "Bénéficiaire": t["beneficiary_id"], "Appareil": t["device_id"],
            "Montant": t["amount"], "Devise": t["currency"], "Type": t["transaction_type"], "Statut": t["status"],
            "Synchronisée": "oui" if t.get("synced") else "non",
        } for t in items]), hide_index=True)
    else:
        st.info("Aucune transaction ne correspond à ces filtres.")

    # --- Création ----------------------------------------------------------------
    st.subheader("Créer une transaction")
    with st.form("tx_create"):
        tid = st.text_input("Identifiant", key="new_tid", placeholder="TRX0001")
        record = {"transaction_id": tid, **_fields("new")}
        if st.form_submit_button("Créer", key="tx_create_submit"):
            try:
                result = svc.create_transaction(db, user, record)
                _flash(f"Transaction « {result['transaction']['transaction_id']} » créée.", result["warnings"])
                st.rerun()
            except svc.TransactionValidationError as exc:
                _show_validation(exc)
            except HANDLED as exc:
                st.error(str(exc))

    # --- Modification / suppression ----------------------------------------------
    st.subheader("Modifier ou supprimer une transaction")
    edit_id = st.text_input("Identifiant de la transaction", key="edit_tid").strip().upper()
    if not edit_id:
        return
    try:
        doc = svc.get_transaction(db, user, edit_id)
        info = svc.impact(db, user, edit_id)
    except HANDLED as exc:
        st.error(str(exc))
        return
    for line in _impact_text(info):
        st.warning(line)

    with st.form(f"tx_edit_{edit_id}"):
        changes = _fields(f"edit_{edit_id}", doc)
        confirm = st.checkbox("Je confirme la modification (la transaction sera marquée « non synchronisée »)",
                              key=f"edit_confirm_{edit_id}")
        if st.form_submit_button("Enregistrer les modifications", key="tx_edit_submit"):
            try:
                result = svc.update_transaction(db, user, edit_id, changes, confirm=confirm)
                done = (f"Transaction « {edit_id} » modifiée ({', '.join(result['changed'])})."
                        if result["changed"] else None)
                _flash(done, result["warnings"])
                st.rerun()
            except svc.ConfirmationRequired:
                st.error("Cochez la case de confirmation pour enregistrer.")
            except svc.TransactionValidationError as exc:
                _show_validation(exc)
            except HANDLED as exc:
                st.error(str(exc))

    with st.form(f"tx_delete_{edit_id}"):
        confirm_delete = st.checkbox(f"Je confirme la suppression définitive de {edit_id}",
                                     key=f"delete_confirm_{edit_id}")
        if st.form_submit_button("Supprimer", key="tx_delete_submit"):
            try:
                result = svc.delete_transaction(db, user, edit_id, confirm=confirm_delete)
                st.session_state.pop("edit_tid", None)
                _flash(f"Transaction « {edit_id} » supprimée.", result["warnings"])
                st.rerun()
            except svc.ConfirmationRequired:
                st.error("Cochez la case de confirmation pour supprimer.")
            except HANDLED as exc:
                st.error(str(exc))
