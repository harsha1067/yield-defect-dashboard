# Yield and Defect Analysis for an Electronics Assembly Line

SQL analysis and a quality dashboard for a server-board (PCBA) assembly line:
first-pass yield, rolled throughput yield, a defect Pareto, statistical process
control, and a look at whether a failure came from the board or from the test.

**Built:** December 2026 · **Tools:** SQL (SQLite), Power BI (data model and DAX),
Python (pandas, matplotlib)

> **About the data.** Every number here comes from a made-up line that this
> project simulates (`src/simulate.py`). It is not data from any real factory.
> The simulator plants three problems on purpose, so the analysis can be judged
> on whether it finds them.

![Line 3 quality dashboard](figures/00_dashboard.png)

---

## The question

A line builds three server-board models and tests every board at four stations.
About 1 in 10 boards fails at least one test on the first try. **Where are
those failures coming from, which ones are real, and what should the line fix
first?**

## Findings in one minute

| | |
|---|---|
| Rolled throughput yield | **90.3%** of boards passed every station on the first try |
| Weakest station | **AOI**, 96.9% first-pass yield |
| Hardest product | **SB-300**, 86.0% rolled throughput yield (SB-100: 92.4%) |
| Top defect | **Open circuit** at ICT, but 57% of those failures were the test fixture, not the board |
| Process shift caught | A worn stencil on SB-300, flagged by the p-chart on Oct 27 |
| Shift effect | The night shift fails **2.6%** of boards at FCT vs 1.4% on the other shifts |

What the line should do, in order:

1. **Repair ICT fixture FX-B.** Since Nov 2 it fails 8.7% of boards, against
   2.6% on FX-A, and 68% of its failures pass when simply retested. That is
   wasted retest time and it hides real defects inside the top Pareto bar.
2. **Add a stencil-life limit for SB-300.** Solder bridges went from 0.8% of
   boards to 5.1% as the stencil wore, and back to 0.9% after it was replaced.
3. **Look at night-shift functional testing.** The gap at FCT is too large to be
   chance (z = 4.4); the next step is to compare testers and operator setup by shift.

---

## The line

```
 print ─► SPI ─► place + reflow ─► AOI ─► ICT ─► FCT ─► ship
          paste      optical        in-circuit   functional
          inspection inspection     test         test
```

- **3 products:** SB-100 (10 layers, 1,150 parts), SB-200 (14 layers, 1,890 parts),
  SB-300 (22 layers, 3,420 parts)
- **3 shifts:** Day 06:00-14:00, Swing 14:00-22:00, Night 22:00-06:00
- **12 weeks:** Sep 7 to Nov 29, 2026, 10,527 boards, 44,464 raw test records
- A failed board is repaired and retested at the same station. After three
  failed attempts it is scrapped.

Raw files in `data/raw/`:

| File | One row per | Key columns |
|---|---|---|
| `test_results.csv` | test | serial number, station, tester, timestamp, result, defect code |
| `units.csv` | board | serial number, product, work order, release time |
| `products.csv` | product | layers, component count |
| `defect_codes.csv` | defect code | description, category, usual station |

## Step 1: Cleaning, in SQL

The raw export has the problems a real tester export has. `sql/01_clean.sql`
fixes them and `sql/02_data_quality.sql` counts what it changed
(`results/data_quality_log.csv`):

| Problem | Rows | Fix |
|---|---|---|
| Duplicate rows from logger re-sends | 440 | Removed with `ROW_NUMBER()` over board, station, tester, time and result |
| Station names with wrong case or spaces (`aoi`, ` AOI `) | 2,223 | `UPPER(TRIM())` |
| Timestamps as `MM/DD/YYYY HH:MM` from one older tester | 5,666 | Rebuilt as ISO dates with `substr()` |
| Results written as `P`/`F` or `Pass`/`Fail` | 3,025 | Mapped to `PASS`/`FAIL` |
| Defect codes written as words (`Solder Bridge`) | 103 | Mapped to the standard code |
| Failures with no defect code | 36 | Kept and coded `NOT_RECORDED` |
| Lower-case serial numbers from a hand scanner | 865 | Upper-cased so they join to the units table |
| Golden-board fixture checks mixed in with production | 768 | Moved to their own table, left out of yield |

Two derived columns matter for everything after:

- **Production date and shift.** A night shift that starts at 22:00 on Monday
  belongs to Monday, so the production date is `date(test_ts, '-6 hours')`.
- **Attempt number.** `ROW_NUMBER() OVER (PARTITION BY serial_number, station
  ORDER BY test_ts)` marks each board's first try, which is what first-pass yield needs.

After cleaning, `02_data_quality.sql` runs six assertions (unknown results,
unparsed timestamps, defect codes missing from the list, boards tested after
being scrapped, and so on). The pipeline stops if any of them finds a row.

## Step 2: Yield

Definitions (`sql/03_yield.sql`):

- **First-pass yield (FPY):** boards that passed on the first try ÷ boards tested
- **Final yield:** boards that passed on any try ÷ boards tested
- **Rolled throughput yield (RTY):** FPY(SPI) × FPY(AOI) × FPY(ICT) × FPY(FCT),
  the chance a board gets through the whole line without a single failure.
  SQL has no product aggregate, so the query uses `EXP(SUM(LN(fpy)))`.

| Station | Boards tested | First-pass yield | Final yield | Scrapped |
|---|---|---|---|---|
| SPI | 10,527 | 97.9% | 99.95% | 5 |
| AOI | 10,522 | **96.9%** | 99.79% | 22 |
| ICT | 10,500 | 96.9% | 99.90% | 11 |
| FCT | 10,489 | 98.2% | 99.91% | 9 |

![Yield by station](figures/01_yield_by_station.png)

| Product | SPI | AOI | ICT | FCT | **RTY** |
|---|---|---|---|---|---|
| SB-100 | 98.3% | 97.6% | 97.6% | 98.7% | **92.4%** |
| SB-200 | 97.8% | 97.1% | 96.8% | 98.2% | **90.1%** |
| SB-300 | 97.2% | 94.9% | 95.8% | 97.4% | **86.0%** |

Final yield is above 99.8% everywhere, which looks fine. First-pass yield and
RTY show the real cost: about 1 board in 10 needs at least one repair or retest,
and for SB-300 it is 1 in 7.

![Weekly first-pass yield](figures/04_fpy_weekly.png)

ICT first-pass yield drops from about 98% to 94-95% from the week of Nov 2.

## Step 3: Defect Pareto

`sql/04_defects.sql` ranks every failed test by defect code, with a running
share from `SUM() OVER (ORDER BY failures DESC ROWS UNBOUNDED PRECEDING)`.

![Defect Pareto](figures/02_defect_pareto.png)

Open circuit is the largest bar, which would normally send engineers to look
for bad solder joints. The next step shows most of that bar is something else.

## Step 4: Is it the board or the test?

ICT runs on two fixtures. A board that fails and then **passes on a retest
within 30 minutes** almost certainly had no repair (a rework takes longer), so
the fixture, not the board, was wrong. The query uses `LEAD()` to look at each
failure's next attempt. This data has no repair log, so 30 minutes is a stated
assumption.

![ICT fail rate by fixture](figures/06_ict_fixture.png)

| Fixture | Period | Tests | Fail rate | Failures that passed a quick retest |
|---|---|---|---|---|
| FX-A | Before Nov 2 | 3,506 | 2.3% | 0% |
| FX-B | Before Nov 2 | 3,603 | 2.4% | 0% |
| FX-A | From Nov 2 | 1,881 | 2.6% | 0% |
| **FX-B** | **From Nov 2** | **1,877** | **8.7%** | **68%** |

Of the 188 open-circuit failures, 108 were FX-B false failures. Without them,
open circuit falls from first to second place in the Pareto. The golden boards
(known-good boards tested at the start of each shift) agree: the only four that
failed all ran on FX-B after Nov 2 (`results/golden_board_failures.csv`).

## Step 5: Statistical process control

A **p-chart** tracks the share of SB-300 boards that fail AOI on the first try,
each day (`sql/05_spc.sql`). The centre line and 3-sigma limits come from a
baseline of the first six weeks. Each day gets its own limits because the
number of boards changes from day to day:

```
UCL = p̄ + 3 × √( p̄ (1 − p̄) / n )
```

![p-chart](figures/05_pchart_aoi_sb300.png)

The chart flags Oct 27 and Oct 29, eight and ten days after the stencil
started to wear. Counting only solder bridges confirms the cause:

| Period | SB-300 boards at AOI | Solder bridges | Share |
|---|---|---|---|
| Baseline (Sep 7 - Oct 18) | 1,022 | 8 | 0.8% |
| Stencil worn (Oct 19 - 30) | 351 | 18 | 5.1% |
| After replacement (Oct 31 on) | 695 | 6 | 0.9% |

The chart caught the problem late because the wear was gradual and each day has
only about 35 SB-300 boards. A cumulative sum (CUSUM) chart, or a count of
solder bridges alone, would flag a slow drift like this sooner.

## Step 6: Shifts

![FPY by station and shift](figures/03_fpy_station_shift.png)

A two-proportion z-test in SQL compares the night shift with the other two:

| Station | Night fail rate | Day + swing fail rate | z |
|---|---|---|---|
| SPI | 2.2% | 2.1% | 0.4 |
| AOI | 3.4% | 3.0% | 1.1 |
| ICT | 3.0% | 3.1% | -0.1 |
| **FCT** | **2.6%** | **1.4%** | **4.4** |

Only FCT shows a difference that is clearly not chance (|z| > 2). AOI is
slightly worse at night too, but with about 3,500 night-shift boards the gap
is too small to tell apart from noise.

## The dashboard

`figures/00_dashboard.png` (top of this page) is the one-page report, drawn in
Python. The same page is specified for **Power BI** in `powerbi/`:

- `powerbi/data/`: a star schema built in SQL (`sql/06_powerbi_model.sql`):
  two fact tables (board × station for yield, one row per test for defects) and
  date, station, product, shift and defect dimensions. The date table is built
  with a recursive CTE.
- `powerbi/measures.dax`: FPY, final yield, RTY with `PRODUCTX`, the Pareto
  running share, no-fault-found share, and p-chart centre line and limits.
- `powerbi/README.md`: how to load the tables, set up the relationships and lay
  out the page, plus the totals each visual should show.

## Limits, stated honestly

- **The data is simulated**, and the planted problems are cleaner than real
  ones. A real line has more causes acting at once.
- **No repair log.** The board-or-test call rests on the 30-minute retest rule.
  With a repair log, a no-fault-found would be a repair record that says so.
- **Short baseline.** The p-chart limits come from about 1,000 SB-300 boards.
  A longer baseline would give steadier limits.
- **SQLite dialect.** The SQL uses standard window functions; on SQL Server the
  date functions change (`DATEADD`, `CONVERT`) and `LN` becomes `LOG`.

## Run it yourself

```bash
pip install -r requirements.txt
python src/simulate.py        # writes data/raw/*.csv
python src/run_sql.py         # builds data/line_yield.db, runs sql/01-05, writes results/
python src/charts.py          # charts 01-06
python src/dashboard.py       # figures/00_dashboard.png
python src/export_powerbi.py  # powerbi/data/*.csv
```

The simulator uses a fixed random seed (42), so the numbers above reproduce.
To explore the database directly: `sqlite3 data/line_yield.db`.

## Project layout

```
├── data/raw/                 simulated raw export (4 CSV files)
├── sql/
│   ├── 01_clean.sql          cleaning and staging tables
│   ├── 02_data_quality.sql   cleaning log and assertions
│   ├── 03_yield.sql          FPY, final yield, RTY, shifts, weekly trend
│   ├── 04_defects.sql        Pareto, fixture retest analysis, golden boards
│   ├── 05_spc.sql            p-chart with control limits and run rule
│   └── 06_powerbi_model.sql  star schema for Power BI
├── powerbi/                  star-schema CSVs, DAX measures, build guide
├── results/                  every SQL result as CSV
├── figures/                  charts and the dashboard
└── src/
    ├── simulate.py           line simulator
    ├── run_sql.py            loads CSVs into SQLite and runs the SQL
    ├── charts.py             charts
    ├── dashboard.py          one-page dashboard
    ├── export_powerbi.py     writes powerbi/data
    └── style.py              shared chart style
```
