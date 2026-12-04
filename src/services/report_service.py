"""Couche service des rapports PDF.

    Streamlit ──► report_service ──► MongoDB / Neo4j (LECTURE des données)
                       └──► src/reports/*  (fonctions pures : dict → bytes PDF, jamais d'accès base)

Règles : contrôle de rôle ICI (pas seulement dans l'interface) ; identifiants validés par regex ;
le PDF d'alerte se génère TOUJOURS, même si Neo4j est arrêté (repli sans image).
"""
import hashlib
import re
from dataclasses import dataclass, field
from datetime import datetime

from config import settings
from src.alerts import repository as repo
from src.reports.pdf_alert_report import build_alert_pdf
from src.reports.pdf_analysis_report import build_analysis_pdf
from src.reports.pdf_common import safe_filename
from src.services.access import ANALYST_ONLY, require_role
from src.services.sync_info import safe_sync_status

ALERT_ID_RE = re.compile(r"^ALT\d{3,}$")
ANALYSIS_ID_RE = re.compile(r"^RUN\d{3,}$")
GRAPH_WARNING = "Le PDF a été généré sans le graphe des relations."


@dataclass
class ReportResult:
    pdf: bytes
    filename: str
    warnings: list[str] = field(default_factory=list)


def _meta(report_id_seed: str, role: str, now: datetime | None) -> dict:
    now = now or datetime.now()
    digest = hashlib.sha1(f"{report_id_seed}{now.isoformat()}".encode()).hexdigest()[:6].upper()
    return {"generated_at": now, "generated_by": role, "report_id": f"REP-{now:%Y%m%d}-{digest}",
            "app_version": settings.APP_VERSION}


def _graph_png(alert: dict, neo4j_driver) -> bytes | None:
    """Image du sous-graphe (module du Membre B). None si indisponible : le PDF reste produit."""
    if neo4j_driver is None:
        return None
    try:
        from src.reports.graph_image import render_subgraph
        return render_subgraph(neo4j_driver, alert.get("involved_accounts", []), settings.PDF_MAX_GRAPH_EDGES)
    except Exception:
        return None


def get_alert_report(db, alert_id: str, role: str, neo4j_driver=None, now: datetime | None = None) -> ReportResult:
    require_role(role, *ANALYST_ONLY)
    if not ALERT_ID_RE.match(str(alert_id)):
        raise ValueError("Identifiant d'alerte invalide (format attendu : ALT000001)")
    alert = repo.get_alert_with_transactions(db, alert_id)
    if alert is None:
        raise LookupError(f"Alerte {alert_id} introuvable")
    transactions = alert.pop("transactions", [])
    repeat = repo.repeat_info(db, alert.get("fingerprint", ""), alert.get("analysis_id"))

    warnings = []
    png = _graph_png(alert, neo4j_driver)
    if png is None:
        warnings.append(GRAPH_WARNING)

    pdf = build_alert_pdf(alert, transactions, png, _meta(alert_id, role, now), repeat)
    return ReportResult(pdf, safe_filename("alerte", alert_id, now), warnings)


def get_analysis_report(db, analysis_id: str, role: str, neo4j_driver=None,
                        now: datetime | None = None) -> ReportResult:
    require_role(role, *ANALYST_ONLY)
    if not ANALYSIS_ID_RE.match(str(analysis_id)):
        raise ValueError("Identifiant d'analyse invalide (format attendu : RUN000001)")
    run = repo.get_run(db, analysis_id)
    if run is None:
        raise LookupError(f"Analyse {analysis_id} introuvable")
    match = repo.build_match(analysis_id=analysis_id)
    alerts, _ = repo.list_alerts(db, match, limit=settings.PDF_MAX_ALERTS)
    stats = repo.alert_stats(db, match)
    # Priorité à l'état enregistré dans le run (fidèle au moment de l'analyse), sinon état actuel
    sync = run.get("sync_status") or safe_sync_status(db, neo4j_driver)
    pdf = build_analysis_pdf(run, alerts, stats, sync, _meta(analysis_id, role, now))
    return ReportResult(pdf, safe_filename("analyse", analysis_id, now), [])
