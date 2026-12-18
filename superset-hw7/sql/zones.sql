SELECT t.pickup_day, t.trip_distance, t.amount_cents / 100.0 AS revenue_usd,
       t.pickup_zone_id, coalesce(z.zone, 'Unknown zone') AS zone,
       coalesce(z.borough, 'Unknown borough') AS borough
FROM team15.team15_taxi AS t
LEFT JOIN public.taxi_zones AS z ON z.location_id = t.pickup_zone_id
