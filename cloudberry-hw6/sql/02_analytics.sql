-- Где чаще всего начинались поездки?
SELECT z.location_id, z.zone, z.borough, count(*) AS trips
FROM team15.team15_taxi AS t
JOIN public.taxi_zones AS z ON z.location_id = t.pickup_zone_id
GROUP BY z.location_id, z.zone, z.borough
ORDER BY trips DESC, z.location_id
LIMIT 10;

-- В какие часы посадки сумма по поездкам выше? Отрицательные суммы сохраняем.
SELECT extract(hour FROM pickup_at)::int AS pickup_hour,
       count(*) AS trips, round(sum(amount_cents) / 100.0, 2) AS revenue_usd
FROM team15.team15_taxi
GROUP BY 1
ORDER BY revenue_usd DESC, pickup_hour;

CREATE TABLE team15.team15_daily AS
SELECT pickup_day, count(*) AS trips,
       round(sum(amount_cents) / 100.0, 2) AS revenue_usd,
       round(avg(trip_distance), 3) AS avg_distance_miles
FROM team15.team15_taxi
GROUP BY pickup_day
DISTRIBUTED BY (pickup_day);

ANALYZE team15.team15_daily;

SELECT * FROM team15.team15_daily ORDER BY pickup_day;
