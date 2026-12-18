-- Только чтение; выполнить под team15 в idp.
SELECT current_user, current_database(), current_schema();
SELECT count(*) AS trips, round(sum(amount_cents) / 100.0, 2) AS revenue_usd,
       round(avg(trip_distance), 3) AS avg_distance_miles
FROM team15.team15_taxi;
SELECT gp_segment_id, count(*) AS trips
FROM team15.team15_taxi GROUP BY 1 ORDER BY 1;
SELECT pickup_day, trips, revenue_usd, avg_distance_miles
FROM team15.team15_daily ORDER BY pickup_day;
SELECT count(*) AS january_trips FROM team15.team15_taxi
WHERE pickup_day >= DATE '2024-01-01' AND pickup_day < DATE '2024-02-01';
SELECT sotaidtablename AS table_name, sotaidtablesize AS bytes
FROM gp_toolkit.gp_size_of_table_and_indexes_disk
WHERE sotaidschemaname = 'team15'
AND sotaidtablename IN ('team15_taxi', 'team15_daily');
