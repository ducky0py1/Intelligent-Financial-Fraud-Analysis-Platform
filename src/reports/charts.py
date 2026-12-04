"""Graphiques simples (barres) en PNG, en mémoire. Backend matplotlib « Agg » (sans écran)."""
import io

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from config import settings  # noqa: E402

_COLORS = ["#37474f", "#e65100", "#2e7d32", "#6a1b9a", "#0277bd"]


def bar_chart_png(labels: list[str], values: list[int], title: str, colors: list[str] | None = None,
                  width_cm: float = 8.0, height_cm: float = 5.0) -> bytes:
    """Barres avec la valeur écrite sur chaque barre. La figure est TOUJOURS fermée (pas de fuite mémoire)."""
    fig, ax = plt.subplots(figsize=(width_cm / 2.54, height_cm / 2.54), dpi=150)
    try:
        bars = ax.bar(labels, values, color=colors or _COLORS[: len(labels)] or _COLORS[0])
        for bar, value in zip(bars, values):
            ax.annotate(str(value), (bar.get_x() + bar.get_width() / 2, bar.get_height()),
                        ha="center", va="bottom", fontsize=8)
        ax.set_title(title, fontsize=9)
        ax.tick_params(labelsize=8)
        ax.set_ylim(0, max(values + [1]) * 1.25)
        for side in ("top", "right"):
            ax.spines[side].set_visible(False)
        buf = io.BytesIO()
        fig.tight_layout()
        fig.savefig(buf, format="png")
        return buf.getvalue()
    finally:
        plt.close(fig)


PRIORITY_CHART_COLORS = {settings.PRIORITY_HIGH: "#b71c1c", settings.PRIORITY_MEDIUM: "#e65100",
                         settings.PRIORITY_LOW: "#2e7d32"}
