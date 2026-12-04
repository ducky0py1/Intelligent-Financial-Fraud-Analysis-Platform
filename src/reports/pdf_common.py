"""Briques communes des rapports PDF (ReportLab / Platypus).

Les modules de `src/reports/` sont des fonctions PURES : elles reçoivent des dictionnaires et
retournent des `bytes`. Elles ne se connectent jamais à une base de données.
"""
import io
import re
from datetime import datetime
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas as rl_canvas
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from config import settings

FONT = "DejaVuSans"
FONT_BOLD = "DejaVuSans-Bold"
_FONTS_READY = False

PRIORITY_COLORS = {
    "élevée": colors.HexColor("#b71c1c"),
    "moyenne": colors.HexColor("#e65100"),
    "faible": colors.HexColor("#2e7d32"),
}
HEADER_BG = colors.HexColor("#263238")


def _register_fonts() -> None:
    """Enregistre DejaVu (accents français + symboles ≥ →). Repli sur Helvetica si absente."""
    global FONT, FONT_BOLD, _FONTS_READY
    if _FONTS_READY:
        return
    regular = settings.FONTS_DIR / "DejaVuSans.ttf"
    bold = settings.FONTS_DIR / "DejaVuSans-Bold.ttf"
    if regular.exists() and bold.exists():
        pdfmetrics.registerFont(TTFont("DejaVuSans", str(regular)))
        pdfmetrics.registerFont(TTFont("DejaVuSans-Bold", str(bold)))
        pdfmetrics.registerFontFamily("DejaVuSans", normal="DejaVuSans", bold="DejaVuSans-Bold")
    else:  # police absente : le PDF reste produit, mais les symboles ≥ → peuvent mal s'afficher
        FONT, FONT_BOLD = "Helvetica", "Helvetica-Bold"
    _FONTS_READY = True


def get_styles() -> dict:
    _register_fonts()
    base = getSampleStyleSheet()["Normal"]
    return {
        "title": ParagraphStyle("t", parent=base, fontName=FONT_BOLD, fontSize=18, leading=22, spaceAfter=6),
        "h2": ParagraphStyle("h2", parent=base, fontName=FONT_BOLD, fontSize=12, leading=15,
                             spaceBefore=10, spaceAfter=4, textColor=HEADER_BG),
        "body": ParagraphStyle("b", parent=base, fontName=FONT, fontSize=9.5, leading=13, alignment=TA_LEFT),
        "cell": ParagraphStyle("c", parent=base, fontName=FONT, fontSize=8, leading=10),
        "cell_bold": ParagraphStyle("cb", parent=base, fontName=FONT_BOLD, fontSize=8, leading=10,
                                    textColor=colors.white),
        "small": ParagraphStyle("s", parent=base, fontName=FONT, fontSize=8, leading=10,
                                textColor=colors.HexColor("#555555")),
        "warning": ParagraphStyle("w", parent=base, fontName=FONT, fontSize=9, leading=12,
                                  borderColor=colors.HexColor("#b71c1c"), borderWidth=0.8,
                                  borderPadding=6, backColor=colors.HexColor("#fff3f3")),
    }


# --- Utilitaires de texte -----------------------------------------------------
def esc(value) -> str:
    """Échappe tout texte inséré dans un Paragraph (ReportLab interprète des balises XML)."""
    return escape("" if value is None else str(value))


def P(text, style) -> Paragraph:
    return Paragraph(esc(text), style)


def fmt_dt(value, seconds: bool = False) -> str:
    if value is None or value == "":
        return "-"
    if isinstance(value, str):
        try:
            value = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            return value
    return value.strftime("%d/%m/%Y %H:%M:%S" if seconds else "%d/%m/%Y %H:%M")


def fmt_amount(value) -> str:
    try:
        num = float(value)
    except (TypeError, ValueError):
        return str(value)
    text = f"{num:,.2f}".replace(",", " ")
    return text[:-3] if text.endswith(".00") else text


def fmt_duration_iso(value) -> str:
    """'PT24H' -> '24 heures', 'P30D' -> '30 jours' (sinon valeur brute)."""
    if not isinstance(value, str):
        return str(value)
    m = re.fullmatch(r"P(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)M)?)?", value)
    if not m or not any(m.groups()):
        return value
    days, hours, minutes = m.groups()
    parts = []
    if days:
        parts.append(f"{int(days)} jour{'s' if int(days) > 1 else ''}")
    if hours:
        parts.append(f"{int(hours)} heure{'s' if int(hours) > 1 else ''}")
    if minutes:
        parts.append(f"{int(minutes)} min")
    return " ".join(parts)


def safe_filename(prefix: str, identifier: str, date: datetime | None = None) -> str:
    """Nom de fichier sûr : lettres, chiffres, '-' et '_' uniquement."""
    clean = re.sub(r"[^A-Za-z0-9_-]", "", str(identifier)) or "inconnu"
    day = (date or datetime.now()).strftime("%Y-%m-%d")
    return f"{prefix}_{clean}_{day}.pdf"


# --- Tableaux -----------------------------------------------------------------
def paginated_table(header: list[str], rows: list[list], col_widths: list[float], styles: dict) -> Table:
    """Tableau dont la ligne d'en-tête est répétée sur chaque page (repeatRows=1)."""
    data = [[P(h, styles["cell_bold"]) for h in header]]
    for row in rows:
        data.append([c if hasattr(c, "wrap") else P(c, styles["cell"]) for c in row])
    table = Table(data, colWidths=col_widths, repeatRows=1)
    style = [
        ("BACKGROUND", (0, 0), (-1, 0), HEADER_BG),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#9e9e9e")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("TOPPADDING", (0, 0), (-1, -1), 2),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
    ]
    for i in range(2, len(data), 2):
        style.append(("BACKGROUND", (0, i), (-1, i), colors.HexColor("#f2f2f2")))
    table.setStyle(TableStyle(style))
    return table


def kv_table(pairs: list[tuple[str, str]], styles: dict, widths=(5 * cm, 11.5 * cm)) -> Table:
    data = [[P(k, styles["cell_bold"]), P(v, styles["cell"])] for k, v in pairs]
    table = Table(data, colWidths=list(widths))
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (0, -1), HEADER_BG),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#9e9e9e")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
    ]))
    return table


def priority_banner(rule_label: str, priority: str, styles: dict) -> Table:
    """Bandeau règle + priorité. La priorité est écrite en toutes lettres (pas seulement en couleur)."""
    color = PRIORITY_COLORS.get(priority, HEADER_BG)
    label = ParagraphStyle("pb", parent=styles["cell_bold"], fontSize=11, leading=14)
    data = [[Paragraph(esc(rule_label), label), Paragraph(esc(f"Niveau de priorité : {priority.upper()}"), label)]]
    table = Table(data, colWidths=[9 * cm, 7.5 * cm])
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), color),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
    ]))
    return table


# --- Document -----------------------------------------------------------------
class _NumberedCanvas(rl_canvas.Canvas):
    """Canvas qui écrit « Page X / Y » (nécessite un second passage pour connaître Y)."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._saved = []

    def showPage(self):
        self._saved.append(dict(self.__dict__))
        self._startPage()

    def save(self):
        total = len(self._saved)
        for state in self._saved:
            self.__dict__.update(state)
            self._draw_footer(total)
            super().showPage()
        super().save()

    def _draw_footer(self, total: int):
        self.setFont(FONT, 7.5)
        self.setFillColor(colors.HexColor("#555555"))
        self.drawString(2 * cm, 1.2 * cm, settings.DISCLAIMER_FAKE_DATA)
        self.drawRightString(A4[0] - 2 * cm, 1.2 * cm, f"Page {self._pageNumber} / {total}")


def build_document(story_builder, title: str, report_id: str, subject: str = "") -> bytes:
    """Construit un PDF en mémoire. `story_builder(styles)` retourne la liste des éléments."""
    _register_fonts()
    styles = get_styles()
    buffer = io.BytesIO()

    def header(canv, doc):
        canv.saveState()
        canv.setFont(FONT_BOLD, 8)
        canv.setFillColor(HEADER_BG)
        canv.drawString(2 * cm, A4[1] - 1.2 * cm, f"{title}")
        canv.setFont(FONT, 8)
        canv.drawRightString(A4[0] - 2 * cm, A4[1] - 1.2 * cm, f"Rapport {report_id}")
        canv.line(2 * cm, A4[1] - 1.4 * cm, A4[0] - 2 * cm, A4[1] - 1.4 * cm)
        canv.restoreState()

    doc = SimpleDocTemplate(
        buffer, pagesize=A4, leftMargin=2 * cm, rightMargin=2 * cm, topMargin=2 * cm, bottomMargin=2 * cm,
        title=title, author=settings.APP_NAME, subject=subject, creator=settings.APP_NAME,
    )
    doc.build(story_builder(styles), onFirstPage=header, onLaterPages=header, canvasmaker=_NumberedCanvas)
    return buffer.getvalue()


def build_simple_pdf(title: str, text: str) -> bytes:
    """PDF d'une page (test d'environnement : accents et symboles)."""
    def story(styles):
        return [P(title, styles["title"]), Spacer(1, 6), P(text, styles["body"])]

    return build_document(story, title, "TEST")
