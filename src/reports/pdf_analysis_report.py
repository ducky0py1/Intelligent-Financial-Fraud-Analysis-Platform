"""Rapport PDF d'UNE exécution d'analyse (fonction pure : dictionnaires → bytes).

Sections : identité du run · chiffres clés · seuils · répartition (tableaux + graphique) · liste des
alertes (max 100) · entités récurrentes · état des données · cas 0 alerte / run échoué.
"""
import io

from reportlab.lib.units import cm
from reportlab.platypus import Image, Spacer, Table

from config import settings
from src.reports.charts import PRIORITY_CHART_COLORS, bar_chart_png
from src.reports.pdf_common import P, build_document, fmt_dt, kv_table, paginated_table

STATUS_LABELS = {"success": "Terminée", "failed": "Échouée", "running": "En cours"}


def _duration(run: dict) -> str:
    start, end = run.get("started_at"), run.get("ended_at")
    if not start or not end:
        return "-"
    seconds = max(0.0, (end - start).total_seconds())
    return f"{seconds:.1f} s" if seconds < 60 else f"{int(seconds // 60)} min {int(seconds % 60)} s"


def build_analysis_pdf(run: dict, alerts: list[dict], stats: dict, sync_status: dict | None, meta: dict) -> bytes:
    max_alerts = settings.PDF_MAX_ALERTS

    def story(styles):
        s = [P("Rapport d'analyse", styles["title"])]
        s.append(kv_table([
            ("Analyse", run["analysis_id"]),
            ("Statut", STATUS_LABELS.get(run.get("status"), str(run.get("status")))),
            ("Début", fmt_dt(run.get("started_at"), seconds=True)),
            ("Fin", fmt_dt(run.get("ended_at"), seconds=True)),
            ("Durée", _duration(run)),
            ("Déclenchée par", run.get("triggered_by", "-")),
            ("Rapport généré le", fmt_dt(meta.get("generated_at"), seconds=True)),
        ], styles))

        s.append(P("Chiffres clés", styles["h2"]))
        s.append(kv_table([
            ("Transactions examinées", str(run.get("transactions_examined", 0))),
            ("Règles exécutées", ", ".join(run.get("rules_executed", [])) or "-"),
            ("Alertes générées", str(run.get("alerts_count", 0))),
        ], styles))

        if run.get("errors"):
            s.append(P("Erreurs et avertissements", styles["h2"]))
            for e in run["errors"]:
                s.append(P(f"• [{e.get('rule_code', '-')}] {e.get('message', '')}", styles["body"]))

        s.append(P("Seuils utilisés", styles["h2"]))
        snap = run.get("thresholds_snapshot") or {}
        if snap:
            s.append(kv_table([(code, ", ".join(f"{k} = {v}" for k, v in cfg.items()))
                               for code, cfg in sorted(snap.items())], styles))
        else:
            s.append(P("Non enregistrés.", styles["body"]))

        if run.get("status") == "failed":
            s.append(Spacer(1, 6))
            s.append(P("Cette analyse a échoué : les résultats ci-dessous peuvent être incomplets.", styles["warning"]))

        total = stats.get("total", 0)
        if total == 0:
            s.append(P("Résultat", styles["h2"]))
            s.append(P("Aucune règle déclenchée sur ce jeu de données.", styles["body"]))
        else:
            s.append(P("Répartition des alertes", styles["h2"]))
            by_rule, by_prio = stats.get("by_rule", []), stats.get("by_priority", [])
            s.append(paginated_table(["Règle", "Alertes"],
                                     [[f"{r['_id']} · {settings.RULE_NAMES.get(r['_id'], '')}", str(r["n"])]
                                      for r in by_rule], [11 * cm, 4 * cm], styles))
            s.append(Spacer(1, 4))
            s.append(paginated_table(["Niveau de priorité", "Alertes"],
                                     [[p["_id"], str(p["n"])] for p in by_prio], [11 * cm, 4 * cm], styles))
            s.append(Spacer(1, 6))
            charts = []
            if by_rule:
                png = bar_chart_png([r["_id"] for r in by_rule], [r["n"] for r in by_rule], "Alertes par règle")
                charts.append(Image(io.BytesIO(png), width=8 * cm, height=5 * cm))
            if by_prio:
                png = bar_chart_png([p["_id"] for p in by_prio], [p["n"] for p in by_prio], "Alertes par priorité",
                                    colors=[PRIORITY_CHART_COLORS.get(p["_id"], "#37474f") for p in by_prio])
                charts.append(Image(io.BytesIO(png), width=8 * cm, height=5 * cm))
            if charts:
                s.append(Table([charts], colWidths=[8.4 * cm] * len(charts)))

            s.append(P("Liste des alertes", styles["h2"]))
            ordered = sorted(alerts, key=lambda a: (-a.get("priority_rank", 0), str(a.get("created_at")),
                                                    a["alert_id"]))
            rows = [[a["alert_id"], a.get("rule_code"), a.get("priority"),
                     ", ".join((a.get("involved_beneficiaries") or []) + (a.get("involved_devices") or [])
                               + (a.get("involved_accounts") or [])[:3]),
                     fmt_dt(a.get("created_at"))] for a in ordered[:max_alerts]]
            s.append(paginated_table(["Alerte", "Règle", "Priorité", "Entités principales", "Date"], rows,
                                     [2.6 * cm, 1.4 * cm, 2.2 * cm, 7.6 * cm, 3.2 * cm], styles))
            if len(ordered) > max_alerts:
                s.append(P(f"… et {len(ordered) - max_alerts} autres alertes (voir l'application).", styles["small"]))

            s.append(P("Entités récurrentes", styles["h2"]))
            top_a, top_d = stats.get("top_accounts", []), stats.get("top_devices", [])
            s.append(kv_table([
                ("Comptes (top 5)", ", ".join(f"{x['_id']} ({x['n']})" for x in top_a) or "-"),
                ("Appareils (top 5)", ", ".join(f"{x['_id']} ({x['n']})" for x in top_d) or "-"),
            ], styles))

        s.append(P("État des données", styles["h2"]))
        if sync_status:
            consistent = "oui" if sync_status.get("consistent") else "NON : graphe désynchronisé"
            s.append(kv_table([
                ("Dernière synchronisation", fmt_dt(sync_status.get("last_synced_at"))),
                ("Transactions MongoDB", str(sync_status.get("mongo_count", "-"))),
                ("Transactions Neo4j", str(sync_status.get("neo4j_count", "-"))),
                ("Données cohérentes", consistent),
            ], styles))
            if not sync_status.get("consistent"):
                s.append(Spacer(1, 4))
                s.append(P("Attention : le graphe Neo4j n'est pas synchronisé avec MongoDB ; les règles fondées "
                           "sur les relations ont pu s'exécuter sur des données incomplètes.", styles["warning"]))
        else:
            s.append(P("État de synchronisation non disponible.", styles["body"]))

        s.append(Spacer(1, 10))
        s.append(P("Une alerte signale un comportement potentiellement suspect ; elle ne prouve pas une fraude. "
                   "Les niveaux de priorité ne sont pas des probabilités.", styles["warning"]))
        return s

    return build_document(story, "Rapport d'analyse", meta.get("report_id", "-"),
                          subject=f"Analyse {run['analysis_id']}")
