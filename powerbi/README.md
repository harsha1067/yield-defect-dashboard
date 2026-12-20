# Power BI report: build guide

The `.pbix` file is not in this repository. Everything needed to build the
report is: the star-schema tables in `data/`, the measures in `measures.dax`,
and the page layout below. `figures/00_dashboard.png` in the main README shows
the same page drawn in Python.

## 1. Load the tables

**Get data > Text/CSV**, and load every file in `powerbi/data/`. In Power Query,
set these column types:

| Table | Column | Type |
|---|---|---|
| all tables | `date`, `week_start` | Date |
| `fact_test` | `test_ts` | Date/Time |
| `fact_unit_station` | `first_pass`, `final_pass`, `attempts` | Whole number |
| `fact_test` | `attempt_no`, `quick_retest_pass` | Whole number |

## 2. Model

Two fact tables at different grains, sharing the same dimensions:

```
                 dim_date ─────┬───────────────┐
                 dim_station ──┤               │
                 dim_product ──┤               │
                 dim_shift ────┤               │
                               ▼               ▼
                    fact_unit_station       fact_test ◄── dim_defect
                  (board × station)      (one row per test)
```

| From (many) | To (one) |
|---|---|
| `fact_unit_station[date]`, `fact_test[date]` | `dim_date[date]` |
| `fact_unit_station[station]`, `fact_test[station]` | `dim_station[station]` |
| `fact_unit_station[product_code]`, `fact_test[product_code]` | `dim_product[product_code]` |
| `fact_unit_station[shift]`, `fact_test[shift]` | `dim_shift[shift]` |
| `fact_test[defect_code]` | `dim_defect[defect_code]` |

All relationships are single-direction, dimension to fact. Mark `dim_date` as
the date table. Sort `dim_station[station]` by `station_seq` and
`dim_shift[shift]` by `shift_seq`, so stations show in line order.

## 3. Measures

Create a blank table called `_Measures` and add each measure from
`measures.dax`. Format the yield and share measures as percentages with one
decimal place.

## 4. Report page

| Visual | Fields |
|---|---|
| 5 cards | Boards Tested (filter station = SPI), Rolled Throughput Yield, First Pass Yield (lowest station), Boards Scrapped, No Fault Found Share (filter fixture FX-B, dates from Nov 2) |
| Line chart: weekly FPY | X: `dim_date[week_start]`, Y: First Pass Yield, Legend: `dim_station[station]` |
| Bar chart: defect Pareto | Y: `dim_defect[defect_code]` sorted by Failed Tests, X: Failed Tests; Cumulative Defect Share in the tooltip or as data labels |
| Line chart: p-chart | X: `dim_date[date]`, Y: Defective Share, UCL, P Bar; filters station = AOI, product = SB-300 |
| Line chart: ICT fixtures | X: `dim_date[date]`, Y: Test Fail Rate, Legend: `fact_test[tester_id]`; filter station = ICT |
| Matrix: station × shift | Rows: station, Columns: shift, Values: First Pass Yield, with background colour scale |
| Slicers | Product, week, shift |

## 5. Check the numbers

With no slicers, these should match `results/` from the SQL:

| Measure | Expected |
|---|---|
| First Pass Yield, station AOI | 96.9% |
| Rolled Throughput Yield, product SB-300 | 86.0% |
| Failed Tests | 1,265 |
| No Fault Found Share, fixture FX-B, Nov 2 onward | 68% |
