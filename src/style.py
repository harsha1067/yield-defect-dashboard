"""Shared chart style: thin marks, recessive axes, a fixed colour order."""

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

FIGURES = Path(__file__).resolve().parents[1] / "figures"

# Categorical slots, always used in this order.
BLUE, ORANGE, AQUA, YELLOW = "#257de0", "#f47230", "#00b894", "#f2a600"
SERIES = [BLUE, ORANGE, AQUA, YELLOW]
INK, INK_2, GRID = "#191919", "#666666", "#e6e6e6"
LIGHT_BLUE = "#9dc8f7"
RED = "#ec4647"


def apply() -> None:
    plt.rcParams.update({
        "figure.dpi": 110,
        "savefig.dpi": 160,
        "savefig.bbox": "tight",
        "font.size": 10,
        "axes.edgecolor": GRID,
        "axes.labelcolor": INK_2,
        "axes.titlesize": 12,
        "axes.titleweight": "bold",
        "axes.titlecolor": INK,
        "axes.titlelocation": "left",
        "axes.grid": True,
        "axes.axisbelow": True,
        "grid.color": GRID,
        "grid.linewidth": 0.8,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "xtick.color": INK_2,
        "ytick.color": INK_2,
        "legend.frameon": False,
        "text.color": INK,
        "lines.linewidth": 2,
    })


def save(fig, name: str, note: str | None = "Simulated data") -> Path:
    if note:
        fig.text(0.99, -0.07, note, ha="right", va="bottom", fontsize=8, color=INK_2)
    FIGURES.mkdir(exist_ok=True)
    path = FIGURES / name
    fig.savefig(path, facecolor="white")
    plt.close(fig)
    return path
