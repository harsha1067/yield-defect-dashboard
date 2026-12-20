-- =====================================================================
-- 03_yield.sql  -  first-pass yield, final yield and rolled throughput yield
--
--   First-pass yield (FPY)  = boards that passed on the first try / boards tested
--   Final yield             = boards that passed on any try / boards tested
--   Rolled throughput yield = FPY(SPI) x FPY(AOI) x FPY(ICT) x FPY(FCT)
--                             the chance a board gets through the whole line
--                             with no failure at all
-- =====================================================================

-- name: kpi_summary
WITH per_unit AS (
    SELECT serial_number,
           MIN(first_pass) AS clean_all_stations,
           MAX(CASE WHEN station = 'FCT' AND final_pass = 1 THEN 1 ELSE 0 END) AS shipped
    FROM unit_station
    GROUP BY serial_number
)
SELECT
    (SELECT COUNT(*) FROM raw_units)                                  AS boards_started,
    SUM(shipped)                                                      AS boards_passed_fct,
    (SELECT COUNT(*) FROM raw_units) - SUM(shipped)                   AS boards_scrapped,
    ROUND(1.0 * SUM(clean_all_stations) / COUNT(*), 4)                AS share_with_no_failure,
    (SELECT COUNT(*) FROM stg_test_results WHERE result = 'FAIL')     AS failed_tests
FROM per_unit;

-- name: yield_by_station
SELECT
    station,
    COUNT(*)                                       AS boards_tested,
    SUM(first_pass)                                AS passed_first_try,
    ROUND(1.0 * SUM(first_pass) / COUNT(*), 4)     AS fpy,
    SUM(final_pass)                                AS passed_any_try,
    ROUND(1.0 * SUM(final_pass) / COUNT(*), 4)     AS final_yield,
    COUNT(*) - SUM(final_pass)                     AS scrapped,
    ROUND(1.0 * SUM(attempts) / COUNT(*), 3)       AS tests_per_board
FROM unit_station
GROUP BY station, station_seq
ORDER BY station_seq;

-- name: rty_by_product
WITH fpy AS (
    SELECT product_code, station,
           1.0 * SUM(first_pass) / COUNT(*) AS fpy
    FROM unit_station
    GROUP BY product_code, station
)
SELECT
    product_code,
    ROUND(MAX(CASE WHEN station = 'SPI' THEN fpy END), 4) AS fpy_spi,
    ROUND(MAX(CASE WHEN station = 'AOI' THEN fpy END), 4) AS fpy_aoi,
    ROUND(MAX(CASE WHEN station = 'ICT' THEN fpy END), 4) AS fpy_ict,
    ROUND(MAX(CASE WHEN station = 'FCT' THEN fpy END), 4) AS fpy_fct,
    -- product of the four FPYs, written as exp(sum(ln(x))) so it works as an aggregate
    ROUND(EXP(SUM(LN(fpy))), 4)                            AS rty
FROM fpy
GROUP BY product_code
ORDER BY product_code;

-- name: fpy_by_station_shift
SELECT
    station,
    shift,
    COUNT(*)                                       AS boards_tested,
    ROUND(1.0 * SUM(first_pass) / COUNT(*), 4)     AS fpy
FROM unit_station
GROUP BY station, station_seq, shift
ORDER BY station_seq,
         CASE shift WHEN 'Day' THEN 1 WHEN 'Swing' THEN 2 ELSE 3 END;

-- name: fpy_by_product_station
SELECT
    product_code,
    station,
    COUNT(*)                                       AS boards_tested,
    ROUND(1.0 * SUM(first_pass) / COUNT(*), 4)     AS fpy
FROM unit_station
GROUP BY product_code, station, station_seq
ORDER BY product_code, station_seq;

-- name: fpy_weekly
-- Weeks start on Monday.
SELECT
    date(production_date, '-' || ((CAST(strftime('%w', production_date) AS INTEGER) + 6) % 7) || ' days')
                                                   AS week_start,
    station,
    COUNT(*)                                       AS boards_tested,
    ROUND(1.0 * SUM(first_pass) / COUNT(*), 4)     AS fpy
FROM unit_station
GROUP BY week_start, station, station_seq
ORDER BY week_start, station_seq;

-- name: night_shift_check
-- Is the night shift's AOI and FCT first-pass yield lower beyond chance?
-- Two-proportion z-test, night shift vs the other two shifts.
WITH g AS (
    SELECT station,
           CASE WHEN shift = 'Night' THEN 'Night' ELSE 'Day+Swing' END AS grp,
           COUNT(*)                         AS n,
           SUM(1 - first_pass)              AS fails
    FROM unit_station
    GROUP BY station, grp
),
w AS (
    SELECT station,
           MAX(CASE WHEN grp = 'Night' THEN n END)          AS n_night,
           MAX(CASE WHEN grp = 'Night' THEN fails END)      AS f_night,
           MAX(CASE WHEN grp <> 'Night' THEN n END)         AS n_other,
           MAX(CASE WHEN grp <> 'Night' THEN fails END)     AS f_other
    FROM g GROUP BY station
)
SELECT
    station,
    ROUND(1.0 * f_night / n_night, 4)              AS fail_rate_night,
    ROUND(1.0 * f_other / n_other, 4)              AS fail_rate_day_swing,
    ROUND(
        (1.0 * f_night / n_night - 1.0 * f_other / n_other) /
        SQRT( (1.0 * (f_night + f_other) / (n_night + n_other))
            * (1 - 1.0 * (f_night + f_other) / (n_night + n_other))
            * (1.0 / n_night + 1.0 / n_other) ), 2) AS z_score
FROM w
ORDER BY CASE station WHEN 'SPI' THEN 1 WHEN 'AOI' THEN 2 WHEN 'ICT' THEN 3 ELSE 4 END;
