"""Rapport PDF d'UNE alerte (fonction pure : dictionnaires → bytes, aucun accès base).

Sections : en-tête · règle + priorité · motif · critères déclencheurs · entités · transactions ·
relations suspectes (image ou « Graphe indisponible ») · avertissement · alerte répétée.
"""
import io

from reportlab.lib.units import cm
from reportlab.platypus import Image, KeepTogether, Spacer

from config import settings
from src.reports.pdf_common import (P, build_document, esc, fmt_amount, fmt_dt, fmt_duration_iso, kv_table,
                                    paginated_table, priority_banner)

EVIDENCE_LABELS = {
    "observed_value": "Valeur observée", "threshold": "Seuil appliqué", "window": "Fenêtre de détection",
    "window_start": "Début de la fenêtre", "window_end": "Fin de la fenêtre",
    "distinct_accounts_total": "Comptes distincts impliqués", "transactions_count": "Nombre de transactions",
    "total_amount": "Montant total",
}


def _evidence_rows(evidence: dict) -> list[tuple[str, str]]:
    rows = []
    for key, value in (evidence or {}).items():
        label = EVIDENCE_LABELS.get(key, key)
        if key == "window":
            text = fmt_duration_iso(value)
        elif key in ("window_start", "window_end"):
            text = fmt_dt(value)
        elif key == "total_amount" and isinstance(value, dict):
            text = " + ".join(f"{fmt_amount(v)} {c}" for c, v in sorted(value.items()))
        elif isinstance(value, (list, tuple)):
            text = ", ".join(str(v) for v in value)
        else:
            text = str(value)
        rows.append((label, text))
    return rows


def build_alert_pdf(alert: dict, transactions: list[dict], graph_png: bytes | None, meta: dict,
                    repeat_info: dict | None = None) -> bytes:
    """`meta` = {generated_at, generated_by, report_id, app_version}."""
    max_tx = settings.PDF_MAX_TRANSACTIONS

    def story(styles):
        s = []
        s.append(P("Rapport d'alerte", styles["title"]))
        s.append(kv_table([
            ("Alerte", alert["alert_id"]),
            ("Analyse", alert.get("analysis_id", "-")),
            ("Date de détection", fmt_dt(alert.get("created_at"))),
            ("Rapport généré le", fmt_dt(meta.get("generated_at"), seconds=True)),
            ("Généré par", meta.get("generated_by", "-")),
        ], styles))
        s.append(Spacer(1, 8))
        s.append(priority_banner(f"{alert.get('rule_code', '?')} · {alert.get('rule_name', '')}",
                                 alert.get("priority", "faible"), styles))

        s.append(P("Motif", styles["h2"]))
        s.append(P(alert.get("description") or "Motif non renseigné", styles["body"]))

        s.append(P("Critères déclencheurs", styles["h2"]))
        crit = _evidence_rows(alert.get("evidence", {}))
        if alert.get("evidence", {}).get("observed_value") is not None:
            ev = alert["evidence"]
            crit.insert(0, ("Comparaison", f"Valeur observée {ev['observed_value']} ≥ seuil {ev.get('threshold', '?')}"))
        s.append(kv_table(crit or [("Critères", "Non renseignés")], styles))
        snap = alert.get("thresholds_snapshot") or {}
        if alert.get("rule_code") in snap:
            seuils = ", ".join(f"{k} = {v}" for k, v in snap[alert["rule_code"]].items())
            s.append(Spacer(1, 3))
            s.append(P(f"Seuils en vigueur lors de l'analyse ({alert['rule_code']}) : {seuils}", styles["small"]))

        s.append(P("Entités concernées", styles["h2"]))
        s.append(kv_table([
            ("Comptes", ", ".join(alert.get("involved_accounts", [])) or "-"),
            ("Appareils", ", ".join(alert.get("involved_devices", [])) or "-"),
            ("Bénéficiaires", ", ".join(alert.get("involved_beneficiaries", [])) or "-"),
        ], styles))

        s.append(P("Transactions", styles["h2"]))
        txs = sorted(transactions, key=lambda t: (str(t.get("timestamp")), t.get("transaction_id", "")))
        shown = txs[:max_tx]
        rows = [[t.get("transaction_id"), fmt_dt(t.get("timestamp")), t.get("sender_account"),
                 t.get("receiver_account"), fmt_amount(t.get("amount")), t.get("currency"), t.get("status")]
                for t in shown]
        s.append(paginated_table(
            ["ID transaction", "Date", "Émetteur", "Récepteur", "Montant", "Devise", "Statut"], rows,
            [2.6 * cm, 3.0 * cm, 2.3 * cm, 2.3 * cm, 2.4 * cm, 1.6 * cm, 2.3 * cm], styles))
        totals: dict[str, float] = {}
        for t in txs:
            totals[t.get("currency", "?")] = totals.get(t.get("currency", "?"), 0) + float(t.get("amount") or 0)
        total_text = " + ".join(f"{fmt_amount(v)} {c}" for c, v in sorted(totals.items())) or "0"
        s.append(Spacer(1, 3))
        s.append(P(f"{len(txs)} transaction(s) · Total : {total_text}", styles["body"]))
        if len(txs) > max_tx:
            s.append(P(f"… et {len(txs) - max_tx} autres transactions (liste limitée à {max_tx} lignes ; "
                       "consulter l'application pour le détail complet).", styles["small"]))

        graph_block = [P("Relations suspectes", styles["h2"])]
        if graph_png:
            graph_block.append(Image(io.BytesIO(graph_png), width=16 * cm, height=10 * cm, kind="proportional"))
            graph_block.append(P("Légende : comptes = cercles, appareils = carrés, bénéficiaires = losanges.",
                                 styles["small"]))
        else:
            graph_block.append(P("Graphe indisponible (le graphe des relations n'a pas pu être produit pour "
                                 "ce rapport).", styles["body"]))
        s.append(KeepTogether(graph_block))

        if repeat_info and repeat_info.get("count"):
            s.append(Spacer(1, 6))
            s.append(P(f"Alerte répétée : détectée dans {repeat_info['count']} analyse(s) précédente(s) "
                       f"(dernière : {fmt_dt(repeat_info.get('last'))}).", styles["body"]))

        s.append(Spacer(1, 10))
        s.append(P(settings.DISCLAIMER_ALERT, styles["warning"]))
        s.append(Spacer(1, 6))
        s.append(P("Le niveau de priorité indique l'ordre d'examen conseillé ; ce n'est pas une probabilité de fraude.",
                   styles["small"]))
        return s

    return build_document(story, "Rapport d'alerte", meta.get("report_id", "-"),
                          subject=f"Alerte {alert['alert_id']}")
