"""Charts for the README, drawn from the SQL results in results/.

Each plot function draws on a matplotlib Axes, so src/dashboard.py can reuse
them on one page.

Usage:  python src/charts.py     (run src/run_sql.py first)
"""

from __future__ import annotations

from pathlib import Path

import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.ticker import PercentFormatter

import style
from style import BLUE, GRID, INK, INK_2, LIGHT_BLUE, ORANGE, SERIES

RESULTS = Path(__file__).resolve().parents[1] / "results"
STATIONS = ["SPI", "AOI", "ICT", "FCT"]
STENCIL = (pd.Timestamp("2026-10-19"), pd.Timestamp("2026-10-31"))
FIXTURE_FAULT = pd.Timestamp("2026-11-02")


def load(name: str) -> pd.DataFrame:
    return pd.read_csv(RESULTS / f"{name}.csv")


def date_axis(ax) -> None:
    ax.xaxis.set_major_locator(mdates.WeekdayLocator(byweekday=mdates.MO, interval=2))
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%b %d"))


def plot_yield_by_station(ax) -> None:
    df = load("yield_by_station")
    x = np.arange(len(df))
    ax.bar(x, df["fpy"], width=0.55, color=BLUE, label="First-pass yield")
    ax.scatter(x, df["final_yield"], s=60, color=INK, zorder=3, marker="_",
               linewidths=2.5, label="Final yield (after repair)")
    for xi, f, fy in zip(x, df["fpy"], df["final_yield"]):
        ax.text(xi, f - 0.002, f"{f:.1%}", ha="center", va="top", color="white",
                fontsize=10, fontweight="bold")
        ax.text(xi + 0.32, fy, f"{fy:.2%}", ha="left", va="center", color=INK_2, fontsize=9)
    ax.set_xticks(x, df["station"])
    ax.set_ylim(0.95, 1.003)
    ax.yaxis.set_major_formatter(PercentFormatter(1, decimals=0))
    ax.set_title("Yield by test station")
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.1), ncol=2, fontsize=9)
    ax.grid(axis="x", visible=False)


def plot_pareto(ax, top: int | None = None) -> None:
    df = load("defect_pareto")
    if top:
        df = df.head(top)
    df = df.iloc[::-1]
    y = np.arange(len(df))
    colors = [ORANGE if c == "OPEN_CIRCUIT" else BLUE for c in df["defect_code"]]
    ax.barh(y, df["failures"], color=colors, height=0.7)
    labels = df["defect_code"].str.replace("_", " ").str.lower().str.capitalize()
    ax.set_yticks(y, labels)
    xmax = df["failures"].max()
    for yi, f, cum in zip(y, df["failures"], df["cumulative_share"]):
        ax.text(f + xmax * 0.01, yi, f"{f}", va="center", fontsize=8.5, color=INK)
        ax.text(xmax * 1.22, yi, f"{cum:.0%}", va="center", ha="right", fontsize=8.5,
                color=INK_2)
    ax.text(xmax * 1.22, len(df) - 0.2, "running\nshare", ha="right", va="bottom",
            fontsize=8, color=INK_2)
    ax.set_xlim(0, xmax * 1.25)
    ax.set_xlabel("Failed tests")
    ax.set_title("Defect Pareto (all failed tests)")
    ax.grid(axis="y", visible=False)


def plot_fpy_heatmap(ax) -> None:
    df = load("fpy_by_station_shift")
    shifts = ["Day", "Swing", "Night"]
    grid = df.pivot(index="station", columns="shift", values="fpy").loc[STATIONS, shifts]
    im = ax.imshow(grid.values, cmap="Blues", vmin=0.95, vmax=0.99, aspect="auto")
    for i in range(grid.shape[0]):
        for j in range(grid.shape[1]):
            v = grid.values[i, j]
            ax.text(j, i, f"{v:.1%}", ha="center", va="center", fontsize=10,
                    color="white" if v > 0.975 else INK)
    ax.set_xticks(range(3), shifts)
    ax.set_yticks(range(4), STATIONS)
    ax.grid(False)
    for s in ax.spines.values():
        s.set_visible(False)
    ax.set_title("First-pass yield by station and shift")
    ax.tick_params(length=0)
    return im


def plot_fpy_weekly(ax) -> None:
    df = load("fpy_weekly")
    df["week_start"] = pd.to_datetime(df["week_start"])
    ends = {}
    for color, station in zip(SERIES, STATIONS):
        s = df[df["station"] == station]
        ax.plot(s["week_start"], s["fpy"], color=color, marker="o", markersize=4,
                label=station)
        ends[station] = s["fpy"].iloc[-1]
    # End labels, nudged apart so close lines don't print on top of each other.
    last = df["week_start"].max() + pd.Timedelta(days=2)
    placed: list[float] = []
    for station, y in sorted(ends.items(), key=lambda kv: kv[1]):
        if placed and y - placed[-1] < 0.0025:
            y = placed[-1] + 0.0025
        placed.append(y)
        ax.text(last, y, station, color=INK, va="center", fontsize=9)
    ax.yaxis.set_major_formatter(PercentFormatter(1, decimals=0))
    date_axis(ax)
    ax.set_title("Weekly first-pass yield by station")
    ax.legend(ncol=4, loc="lower left", fontsize=9)
    ax.set_xlim(right=df["week_start"].max() + pd.Timedelta(days=9))


def plot_pchart(ax, compact: bool = False) -> None:
    df = load("spc_aoi_sb300")
    df["production_date"] = pd.to_datetime(df["production_date"])
    ax.axvspan(*STENCIL, color=GRID, alpha=0.7, lw=0)
    ax.text(STENCIL[0] + (STENCIL[1] - STENCIL[0]) / 2, 0.235,
            "stencil worn\n(replaced Oct 31)", ha="center", va="top", fontsize=8,
            color=INK_2)
    ax.step(df["production_date"], df["ucl"], where="mid", color=INK_2, lw=1,
            ls="--", label="Upper control limit")
    ax.axhline(df["p_bar"].iloc[0], color=INK_2, lw=1, label="Centre line (baseline)")
    ax.plot(df["production_date"], df["p"], color=BLUE, lw=1.5, marker="o",
            markersize=4, label="Daily defective share")
    out = df[df["rule1_above_ucl"] == 1]
    ax.scatter(out["production_date"], out["p"], s=70, color=ORANGE, zorder=4,
               edgecolor="white", linewidth=1.5, label="Out of control")
    for _, r in out.iterrows():
        ax.text(r["production_date"] + pd.Timedelta(days=1.2), r["p"],
                r["production_date"].strftime("%b %d"), fontsize=8, va="center")
    ax.set_ylim(0, 0.25)
    ax.yaxis.set_major_formatter(PercentFormatter(1, decimals=0))
    date_axis(ax)
    ax.set_title("p-chart: SB-300 boards failing AOI on the first try")
    if compact:
        ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.12), ncol=2, fontsize=8)
    else:
        ax.legend(loc="upper left", fontsize=9, ncol=2)


def plot_fixture(ax) -> None:
    df = load("ict_fixture_daily")
    df["production_date"] = pd.to_datetime(df["production_date"])
    for color, fx in zip([BLUE, ORANGE], ["FX-A", "FX-B"]):
        s = df[df["fixture"] == fx].set_index("production_date")["fail_rate"]
        # 5-day rolling average so the shift is visible through daily noise
        roll = s.rolling(5, min_periods=3).mean()
        ax.plot(s.index, s, color=color, alpha=0.25, lw=1)
        ax.plot(roll.index, roll, color=color, lw=2, label=f"{fx} (5-day average)")
        ax.text(roll.index[-1] + pd.Timedelta(days=1.5), roll.iloc[-1], fx,
                va="center", fontsize=9)
    ax.axvline(FIXTURE_FAULT, color=INK_2, lw=1, ls="--")
    ax.text(FIXTURE_FAULT + pd.Timedelta(days=1), 0.16, "Nov 2", fontsize=8, color=INK_2)
    ax.yaxis.set_major_formatter(PercentFormatter(1, decimals=0))
    date_axis(ax)
    ax.set_ylim(0, 0.18)
    ax.set_title("ICT fail rate by test fixture")
    ax.legend(loc="upper left", fontsize=9)


def main() -> None:
    style.apply()
    jobs = [
        ("01_yield_by_station.png", plot_yield_by_station, (7, 4)),
        ("02_defect_pareto.png", plot_pareto, (7, 5.5)),
        ("03_fpy_station_shift.png", plot_fpy_heatmap, (5.5, 3.8)),
        ("04_fpy_weekly.png", plot_fpy_weekly, (8, 4)),
        ("05_pchart_aoi_sb300.png", plot_pchart, (9, 4.2)),
        ("06_ict_fixture.png", plot_fixture, (9, 4)),
    ]
    for name, fn, size in jobs:
        fig, ax = plt.subplots(figsize=size)
        fn(ax)
        style.save(fig, name)
        print("saved", name)


if __name__ == "__main__":
    main()
