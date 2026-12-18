SELECT pickup_day, pickup_zone_id, passenger_count, trip_distance,
       amount_cents / 100.0 AS revenue_usd, vendor_id, pickup_at, dropoff_at,
       extract(hour FROM pickup_at)::integer AS pickup_hour
FROM team15.team15_taxi
