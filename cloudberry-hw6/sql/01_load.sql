-- Имена назначения фиксированы. Обычный запуск не заменяет существующие результаты.
SET LOCAL search_path TO team15, public;
\if :replace
    DROP TABLE IF EXISTS team15.team15_daily;
    DROP TABLE IF EXISTS team15.team15_taxi;
\endif

CREATE EXTERNAL TABLE team15.team15_ext (
    pickup_day       date,
    pickup_zone_id   integer,
    passenger_count  numeric,
    trip_distance    numeric,
    amount_cents     integer,
    vendor_id        integer,
    pickup_at        timestamp,
    dropoff_at       timestamp
) LOCATION (:'source_url') FORMAT 'CSV' (HEADER);

CREATE TEMP TABLE team15_counts ON COMMIT DROP AS
SELECT :csv_rows::bigint AS csv_rows, count(*) AS external_rows
FROM team15.team15_ext
DISTRIBUTED RANDOMLY;

CREATE TABLE team15.team15_taxi (
    LIKE team15.team15_ext
) DISTRIBUTED BY (pickup_at);

INSERT INTO team15.team15_taxi
SELECT * FROM team15.team15_ext;

ANALYZE team15.team15_taxi;
