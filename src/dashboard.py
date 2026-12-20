"""One-page line quality dashboard (figures/00_dashboard.png).

This is a Python rendering of the same report page described in
powerbi/README.md, so the README can show the dashboard without Power BI.

Usage:  python src/dashboard.py     (run src/run_sql.py first)
"""

from __future__ import annotations

import matplotlib.pyplot as plt
import pandas as pd

import charts
import style
from style import GRID, INK, INK_2


def kpis() -> list[tuple[str, str, str]]:
    k = charts.load("kpi_summary").iloc[0]
    st = charts.load("yield_by_station")
    rty = st["fpy"].prod()
    fx = charts.load("ict_fixture_retest")
    fxb = fx[(fx["fixture"] == "FX-B") & (fx["period"] == "From Nov 2")].iloc[0]
    worst = st.loc[st["fpy"].idxmin()]
    return [
        ("Boards started", f"{int(k.boards_started):,}", "Sep 7 to Nov 29, 2026"),
        ("Rolled throughput yield", f"{rty:.1%}", "boards with no failure at any station"),
        ("Lowest first-pass yield", f"{worst.station} {worst.fpy:.1%}", "station"),
        ("Boards scrapped", f"{int(k.boards_scrapped):,}",
         f"{k.boards_scrapped / k.boards_started:.2%} of boards started"),
        ("ICT FX-B false failures", f"{fxb.no_fault_found_share:.0%}",
         "of its fails since Nov 2 passed a quick retest"),
    ]


def draw_tile(ax, label: str, value: str, note: str) -> None:
    ax.set_axis_off()
    ax.add_patch(plt.Rectangle((0, 0), 1, 1, transform=ax.transAxes,
                               facecolor="#f6f6f6", edgecolor=GRID, lw=1))
    ax.text(0.06, 0.74, label, transform=ax.transAxes, fontsize=10, color=INK_2)
    ax.text(0.06, 0.36, value, transform=ax.transAxes, fontsize=20,
            fontweight="bold", color=INK)
    ax.text(0.06, 0.12, note, transform=ax.transAxes, fontsize=8, color=INK_2)


def main() -> None:
    style.apply()
    fig = plt.figure(figsize=(19, 11))
    gs = fig.add_gridspec(3, 15, height_ratios=[0.55, 1.6, 1.6], hspace=0.45, wspace=1.2)

    fig.text(0.125, 0.955, "Line 3 quality dashboard", fontsize=18, fontweight="bold")
    fig.text(0.125, 0.93, "Server-board assembly line, 12 weeks, 4 test stations, "
             "3 products. Simulated data.", fontsize=11, color=INK_2)

    for i, (label, value, note) in enumerate(kpis()):
        draw_tile(fig.add_subplot(gs[0, i * 3:(i + 1) * 3]), label, value, note)

    charts.plot_fpy_weekly(fig.add_subplot(gs[1, 0:8]))
    charts.plot_pareto(fig.add_subplot(gs[1, 10:15]), top=10)
    charts.plot_pchart(fig.add_subplot(gs[2, 0:6]), compact=True)
    charts.plot_fixture(fig.add_subplot(gs[2, 6:11]))
    charts.plot_fpy_heatmap(fig.add_subplot(gs[2, 11:15]))

    style.save(fig, "00_dashboard.png", note="Simulated data · built with SQL (SQLite) "
               "and Python; the same page is specified for Power BI in powerbi/")
    print("saved 00_dashboard.png")


if __name__ == "__main__":
    main()
