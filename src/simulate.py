"""Simulate test records for a made-up electronics (PCBA) assembly line.

The line builds three server-board models and tests every board at four
stations in order:

    SPI  solder paste inspection (after printing)
    AOI  automated optical inspection (after reflow)
    ICT  in-circuit test (two test fixtures, FX-A and FX-B)
    FCT  functional test (two testers, FCT-01 and FCT-02)

A board that fails is repaired (or, at ICT, sometimes just retested) and goes
back through the same station. After three failed attempts it is scrapped.

Three things are planted in the data for the analysis to find:

1. A worn solder-paste stencil for the SB-300 board from Oct 19 to Oct 30
   makes solder bridges climb at AOI until the stencil is replaced on Oct 31.
2. ICT fixture FX-B starts giving false failures on Nov 2 (worn test pins).
   The boards are fine, so most of them pass when simply retested.
3. The night shift has a slightly higher failure rate at AOI and FCT.

The raw files also carry the kinds of problems real shop-floor exports have
(duplicates, mixed timestamp formats, inconsistent codes, test-fixture
"golden" boards mixed in with production). The SQL cleaning step fixes them.

All data is simulated. Nothing here comes from a real factory.

Usage:  python src/simulate.py
"""

from __future__ import annotations

from datetime import datetime, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

SEED = 42
RAW = Path(__file__).resolve().parents[1] / "data" / "raw"

START = datetime(2026, 9, 7)      # a Monday
WEEKS = 12
STENCIL_WORN = (datetime(2026, 10, 19), datetime(2026, 10, 31))  # replaced Oct 31
FIXTURE_B_FAULT_FROM = datetime(2026, 11, 2)

SHIFTS = {"Day": 6, "Swing": 14, "Night": 22}        # start hour
UNITS_PER_SHIFT = 55
STATIONS = ["SPI", "AOI", "ICT", "FCT"]
STATION_DELAY_H = {"SPI": 0.1, "AOI": 0.6, "ICT": 2.0, "FCT": 4.0}

PRODUCTS = pd.DataFrame({
    "product_code": ["SB-100", "SB-200", "SB-300"],
    "product_name": ["Edge server board", "Storage server board", "AI compute board"],
    "layer_count": [10, 14, 22],
    "component_count": [1150, 1890, 3420],
    "mix": [0.45, 0.35, 0.20],
})

# First-attempt chance of a real defect, by station and product.
BASE_FAIL = {
    "SPI": {"SB-100": 0.015, "SB-200": 0.020, "SB-300": 0.030},
    "AOI": {"SB-100": 0.020, "SB-200": 0.025, "SB-300": 0.040},
    "ICT": {"SB-100": 0.015, "SB-200": 0.020, "SB-300": 0.030},
    "FCT": {"SB-100": 0.010, "SB-200": 0.015, "SB-300": 0.025},
}
SHIFT_FACTOR = {"Day": 1.0, "Swing": 1.05, "Night": 1.0}
NIGHT_FACTOR = {"AOI": 1.35, "FCT": 1.35}   # night shift effect at these stations

DEFECTS = pd.DataFrame([
    # code, description, category, station
    ("INSUFFICIENT_PASTE", "Too little solder paste on pad", "Print", "SPI"),
    ("EXCESS_PASTE", "Too much solder paste on pad", "Print", "SPI"),
    ("PASTE_OFFSET", "Paste printed off the pad", "Print", "SPI"),
    ("SOLDER_BRIDGE", "Solder joins two neighbouring pins", "Solder", "AOI"),
    ("INSUFFICIENT_SOLDER", "Weak or incomplete solder joint", "Solder", "AOI"),
    ("MISSING_COMPONENT", "Part not placed", "Placement", "AOI"),
    ("TOMBSTONE", "Chip part standing on one end", "Placement", "AOI"),
    ("POLARITY", "Part placed the wrong way round", "Placement", "AOI"),
    ("COMPONENT_SHIFT", "Part moved off its pads", "Placement", "AOI"),
    ("OPEN_CIRCUIT", "No electrical connection where one is expected", "Electrical", "ICT"),
    ("SHORT_CIRCUIT", "Unwanted connection between nets", "Electrical", "ICT"),
    ("WRONG_VALUE", "Part measures outside its value", "Electrical", "ICT"),
    ("BOOT_FAIL", "Board does not boot", "Functional", "FCT"),
    ("MEMORY_FAIL", "Memory test fails", "Functional", "FCT"),
    ("PCIE_LINK_FAIL", "PCIe link does not train", "Functional", "FCT"),
    ("POWER_RAIL_FAIL", "Voltage rail out of range", "Functional", "FCT"),
    ("THERMAL_FAIL", "Temperature limit exceeded under load", "Functional", "FCT"),
], columns=["defect_code", "description", "category", "station"])

DEFECT_MIX = {
    "SPI": {"INSUFFICIENT_PASTE": 0.45, "EXCESS_PASTE": 0.30, "PASTE_OFFSET": 0.25},
    "AOI": {"SOLDER_BRIDGE": 0.22, "INSUFFICIENT_SOLDER": 0.18, "MISSING_COMPONENT": 0.18,
            "TOMBSTONE": 0.15, "POLARITY": 0.12, "COMPONENT_SHIFT": 0.15},
    "ICT": {"OPEN_CIRCUIT": 0.30, "SHORT_CIRCUIT": 0.25, "WRONG_VALUE": 0.25,
            "MISSING_COMPONENT": 0.20},
    "FCT": {"BOOT_FAIL": 0.30, "MEMORY_FAIL": 0.25, "PCIE_LINK_FAIL": 0.20,
            "POWER_RAIL_FAIL": 0.15, "THERMAL_FAIL": 0.10},
}

REPAIR_SUCCESS = [0.85, 0.70]     # chance a repaired board passes on attempt 2, 3
FIXTURE_B_FALSE_FAIL = 0.06       # chance FX-B fails a good board after Nov 2
MAX_ATTEMPTS = 3


def shift_of(ts: datetime) -> str:
    h = ts.hour
    if 6 <= h < 14:
        return "Day"
    if 14 <= h < 22:
        return "Swing"
    return "Night"


def stencil_extra(ts: datetime, product: str) -> float:
    """Extra solder-bridge chance at AOI while the SB-300 stencil is worn."""
    lo, hi = STENCIL_WORN
    if product != "SB-300" or not (lo <= ts < hi):
        return 0.0
    progress = (ts - lo) / (hi - lo)          # 0 -> 1 as the stencil wears
    return 0.01 + 0.08 * progress


def tester_for(station: str, rng) -> str:
    if station == "ICT":
        return rng.choice(["FX-A", "FX-B"])
    if station == "FCT":
        return rng.choice(["FCT-01", "FCT-02"])
    return f"{station}-01"


def simulate(rng: np.random.Generator):
    units, tests = [], []
    serial = 0
    for day in range(WEEKS * 7):
        date = START + timedelta(days=day)
        dow = date.weekday()
        if dow == 6:                                   # no production on Sunday
            continue
        shifts = ["Day"] if dow == 5 else list(SHIFTS)  # Saturday: day shift only
        for shift in shifts:
            shift_start = date + timedelta(hours=SHIFTS[shift])
            n_units = rng.poisson(UNITS_PER_SHIFT)
            for _ in range(n_units):
                serial += 1
                product = rng.choice(PRODUCTS.product_code, p=PRODUCTS.mix)
                release = shift_start + timedelta(minutes=float(rng.uniform(0, 470)))
                sn = f"L3{serial:07d}"
                wo = f"WO-{product[-3:]}-{date.isocalendar().week:02d}"
                units.append((sn, product, wo, release))
                t = release
                for station in STATIONS:
                    t = release + timedelta(hours=STATION_DELAY_H[station]
                                            + float(rng.uniform(0, 0.4)))
                    passed = run_station(sn, product, station, t, tests, rng)
                    if not passed:
                        break                          # scrapped
    return units, tests


def real_fail_prob(station, product, ts):
    shift = shift_of(ts)
    p = BASE_FAIL[station][product] * SHIFT_FACTOR[shift]
    if shift == "Night":
        p *= NIGHT_FACTOR.get(station, 1.0)
    return p


def run_station(sn, product, station, ts, tests, rng) -> bool:
    """Test a board until it passes or is scrapped. Returns True if it passed."""
    p_real = real_fail_prob(station, product, ts)
    p_bridge = stencil_extra(ts, product) if station == "AOI" else 0.0
    has_defect = rng.random() < p_real + p_bridge
    defect = None
    if has_defect:
        if p_bridge and rng.random() < p_bridge / (p_real + p_bridge):
            defect = "SOLDER_BRIDGE"
        else:
            codes, probs = zip(*DEFECT_MIX[station].items())
            defect = rng.choice(codes, p=probs)

    for attempt in range(1, MAX_ATTEMPTS + 1):
        tester = tester_for(station, rng)
        false_fail = (station == "ICT" and tester == "FX-B"
                      and ts >= FIXTURE_B_FAULT_FROM
                      and rng.random() < FIXTURE_B_FALSE_FAIL)
        if has_defect or false_fail:
            code = defect if has_defect else "OPEN_CIRCUIT"   # worn pins read as opens
            tests.append((sn, station, tester, ts, "FAIL", code))
        else:
            tests.append((sn, station, tester, ts, "PASS", None))
            return True
        # Fail: repair a real defect, or just retest a false fail.
        if has_defect and attempt < MAX_ATTEMPTS:
            if rng.random() < REPAIR_SUCCESS[attempt - 1]:
                has_defect = False
            ts = ts + timedelta(minutes=float(rng.uniform(30, 120)))
        else:
            ts = ts + timedelta(minutes=float(rng.uniform(5, 20)))
    return False


def add_golden_boards(tests, rng):
    """Each shift starts with a known-good board on every ICT fixture and FCT tester."""
    for day in range(WEEKS * 7):
        date = START + timedelta(days=day)
        dow = date.weekday()
        if dow == 6:
            continue
        shifts = ["Day"] if dow == 5 else list(SHIFTS)
        for shift in shifts:
            ts = date + timedelta(hours=SHIFTS[shift], minutes=5)
            for tester, station in [("FX-A", "ICT"), ("FX-B", "ICT"),
                                    ("FCT-01", "FCT"), ("FCT-02", "FCT")]:
                bad = (tester == "FX-B" and ts >= FIXTURE_B_FAULT_FROM
                       and rng.random() < FIXTURE_B_FALSE_FAIL)
                tests.append((f"GOLDEN-{tester}", station, tester, ts,
                              "FAIL" if bad else "PASS",
                              "OPEN_CIRCUIT" if bad else None))


def make_messy(tests: pd.DataFrame, rng) -> pd.DataFrame:
    """Add the problems a real tester export has."""
    df = tests.copy()
    n = len(df)

    # Timestamps: FCT-02 is an older tester that writes US-style dates.
    iso = df["test_ts"].dt.strftime("%Y-%m-%d %H:%M:%S")
    us = df["test_ts"].dt.strftime("%m/%d/%Y %H:%M")
    df["test_ts"] = np.where(df["tester_id"] == "FCT-02", us, iso)

    # Station names typed differently by different testers.
    r = rng.random(n)
    df.loc[r < 0.03, "station"] = df.loc[r < 0.03, "station"].str.lower()
    df.loc[(r >= 0.03) & (r < 0.05), "station"] = " " + df.loc[(r >= 0.03) & (r < 0.05), "station"] + " "

    # Result codes.
    r = rng.random(n)
    df.loc[r < 0.04, "result"] = df.loc[r < 0.04, "result"].str[0]          # P / F
    df.loc[(r >= 0.04) & (r < 0.07), "result"] = df.loc[(r >= 0.04) & (r < 0.07), "result"].str.title()

    # Defect codes: some written as words, some missing on failures.
    fails = df["result"].str.upper().str.startswith("F")
    r = rng.random(n)
    words = fails & (r < 0.10)
    df.loc[words, "defect_code"] = df.loc[words, "defect_code"].str.replace("_", " ").str.title()
    df.loc[fails & (r >= 0.10) & (r < 0.13), "defect_code"] = None

    # Lowercase serials from a hand scanner.
    r = rng.random(n)
    df.loc[r < 0.02, "serial_number"] = df.loc[r < 0.02, "serial_number"].str.lower()

    # Logger re-sends: exact copies of about 1% of rows.
    dupes = df.sample(frac=0.01, random_state=SEED)
    df = pd.concat([df, dupes]).sort_values("sort_ts", kind="stable")
    df = df.drop(columns="sort_ts").reset_index(drop=True)
    df.insert(0, "record_id", np.arange(1, len(df) + 1))
    return df


def main() -> None:
    rng = np.random.default_rng(SEED)
    units, tests = simulate(rng)
    add_golden_boards(tests, rng)

    units_df = pd.DataFrame(units, columns=["serial_number", "product_code",
                                            "work_order", "release_ts"])
    units_df["release_ts"] = units_df["release_ts"].dt.strftime("%Y-%m-%d %H:%M:%S")
    tests_df = pd.DataFrame(tests, columns=["serial_number", "station", "tester_id",
                                            "test_ts", "result", "defect_code"])
    tests_df["sort_ts"] = tests_df["test_ts"]
    tests_df = make_messy(tests_df, rng)

    RAW.mkdir(parents=True, exist_ok=True)
    PRODUCTS.drop(columns="mix").to_csv(RAW / "products.csv", index=False)
    DEFECTS.to_csv(RAW / "defect_codes.csv", index=False)
    units_df.to_csv(RAW / "units.csv", index=False)
    tests_df.to_csv(RAW / "test_results.csv", index=False)
    print(f"units: {len(units_df):,}   test records: {len(tests_df):,}")


if __name__ == "__main__":
    main()
