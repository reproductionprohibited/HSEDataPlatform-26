-- Сверяем источник и обе таблицы до фиксации транзакции.
SELECT c.csv_rows, c.external_rows,
       (SELECT count(*) FROM team15.team15_taxi) AS internal_rows,
       (SELECT sum(trips) FROM team15.team15_daily) AS daily_trips
FROM team15_counts AS c;

CREATE TEMP TABLE team15_segments ON COMMIT DROP AS
SELECT gp_segment_id AS segment, count(*) AS trips
FROM team15.team15_taxi
GROUP BY gp_segment_id
DISTRIBUTED RANDOMLY;

SELECT segment, trips FROM team15_segments ORDER BY segment;

DO $$
DECLARE
    expected bigint;
    external_count bigint;
BEGIN
    SELECT csv_rows, external_rows INTO expected, external_count FROM team15_counts;
    IF expected = 0 OR expected <> external_count
       OR expected <> (SELECT count(*) FROM team15.team15_taxi)
       OR expected IS DISTINCT FROM (SELECT sum(trips) FROM team15.team15_daily) THEN
        RAISE EXCEPTION 'Число поездок в CSV, внешней таблице, внутренней таблице и витрине должно совпадать';
    END IF;
    IF NOT (SELECT count(*) = 2 AND min(segment) = 0 AND max(segment) = 1
                   AND max(trips) <= 2 * min(trips) FROM team15_segments) THEN
        RAISE EXCEPTION 'Ожидались сегменты 0 и 1 с перекосом не больше 2';
    END IF;
END $$;

SELECT sotaidtablename AS table_name, sotaidtablesize AS table_bytes
FROM gp_toolkit.gp_size_of_table_and_indexes_disk
WHERE sotaidschemaname = 'team15'
  AND sotaidtablename IN ('team15_taxi', 'team15_daily')
ORDER BY table_name;

DROP EXTERNAL TABLE team15.team15_ext;
