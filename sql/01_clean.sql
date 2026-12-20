-- =====================================================================
-- 01_clean.sql  -  turn the raw tester export into clean, typed tables
-- Dialect: SQLite 3.35+ (window functions, math functions).
-- Input tables (loaded from data/raw by src/run_sql.py):
--   raw_test_results, raw_units, raw_products, raw_defect_codes
-- Output tables:
--   stg_all_tests       every test after standardising and de-duplicating
--   stg_test_results    one row per real test, production boards only
--   stg_golden_checks   the known-good boards used to check test fixtures
--   unit_station        one row per board per station (first result, final result)
-- =====================================================================

DROP TABLE IF EXISTS stg_all_tests;
DROP TABLE IF EXISTS stg_test_results;
DROP TABLE IF EXISTS stg_golden_checks;
DROP TABLE IF EXISTS unit_station;

-- Step 1: standardise every column and drop the logger's duplicate rows.
CREATE TABLE stg_all_tests AS
WITH typed AS (
    SELECT
        record_id,
        UPPER(TRIM(serial_number))                       AS serial_number,
        UPPER(TRIM(station))                             AS station,
        tester_id,
        -- Tester FCT-02 writes MM/DD/YYYY HH:MM; everything else is ISO.
        CASE
            WHEN test_ts LIKE '__/__/____ %'
            THEN substr(test_ts, 7, 4) || '-' || substr(test_ts, 1, 2) || '-'
                 || substr(test_ts, 4, 2) || ' ' || substr(test_ts, 12, 5) || ':00'
            ELSE test_ts
        END                                              AS test_ts,
        CASE
            WHEN UPPER(TRIM(result)) IN ('P', 'PASS') THEN 'PASS'
            WHEN UPPER(TRIM(result)) IN ('F', 'FAIL') THEN 'FAIL'
        END                                              AS result,
        -- 'Solder Bridge', ' SOLDER_BRIDGE' and 'SOLDER_BRIDGE' are one code.
        NULLIF(UPPER(REPLACE(TRIM(defect_code), ' ', '_')), '') AS defect_code
    FROM raw_test_results
),
numbered AS (
    SELECT
        *,
        ROW_NUMBER() OVER (
            PARTITION BY serial_number, station, tester_id, test_ts, result
            ORDER BY record_id
        ) AS copy_no
    FROM typed
)
SELECT
    record_id,
    serial_number,
    station,
    tester_id,
    test_ts,
    -- A night shift runs 22:00-06:00, so it belongs to the date it started on.
    date(test_ts, '-6 hours')                            AS production_date,
    CASE
        WHEN CAST(strftime('%H', test_ts) AS INTEGER) BETWEEN 6 AND 13 THEN 'Day'
        WHEN CAST(strftime('%H', test_ts) AS INTEGER) BETWEEN 14 AND 21 THEN 'Swing'
        ELSE 'Night'
    END                                                  AS shift,
    result,
    CASE WHEN result = 'FAIL' THEN COALESCE(defect_code, 'NOT_RECORDED') END AS defect_code
FROM numbered
WHERE copy_no = 1;

-- Step 2: production boards only. Golden boards are not in the units table.
CREATE TABLE stg_test_results AS
SELECT
    t.record_id,
    t.serial_number,
    u.product_code,
    u.work_order,
    t.station,
    CASE t.station WHEN 'SPI' THEN 1 WHEN 'AOI' THEN 2
                   WHEN 'ICT' THEN 3 WHEN 'FCT' THEN 4 END AS station_seq,
    t.tester_id,
    t.test_ts,
    t.production_date,
    t.shift,
    t.result,
    t.defect_code,
    ROW_NUMBER() OVER (
        PARTITION BY t.serial_number, t.station
        ORDER BY t.test_ts, t.record_id
    )                                                    AS attempt_no
FROM stg_all_tests AS t
JOIN raw_units      AS u ON u.serial_number = t.serial_number;

CREATE INDEX ix_tests_unit ON stg_test_results (serial_number, station, attempt_no);

-- Step 3: keep the golden-board checks in their own table for fixture health.
CREATE TABLE stg_golden_checks AS
SELECT record_id, serial_number, station, tester_id, test_ts,
       production_date, shift, result, defect_code
FROM stg_all_tests
WHERE serial_number LIKE 'GOLDEN-%';

-- Step 4: one row per board per station.
--   first_pass = 1 if the first attempt passed (first-pass yield)
--   final_pass = 1 if any attempt passed (final yield)
CREATE TABLE unit_station AS
SELECT
    t.serial_number,
    t.product_code,
    t.work_order,
    t.station,
    t.station_seq,
    MIN(CASE WHEN t.attempt_no = 1 THEN t.production_date END) AS production_date,
    MIN(CASE WHEN t.attempt_no = 1 THEN t.shift END)           AS shift,
    MIN(CASE WHEN t.attempt_no = 1 THEN t.tester_id END)       AS first_tester,
    COUNT(*)                                                    AS attempts,
    MAX(CASE WHEN t.attempt_no = 1 AND t.result = 'PASS' THEN 1 ELSE 0 END) AS first_pass,
    MAX(CASE WHEN t.result = 'PASS' THEN 1 ELSE 0 END)          AS final_pass,
    MIN(CASE WHEN t.attempt_no = 1 THEN t.defect_code END)      AS first_defect
FROM stg_test_results AS t
GROUP BY t.serial_number, t.product_code, t.work_order, t.station, t.station_seq;

