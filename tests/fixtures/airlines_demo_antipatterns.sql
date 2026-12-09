-- Ручная проверка QueryLens. Запускайте каждый SELECT отдельно.
-- Общие поля схемы bookings из выпусков Airlines 2017 и 2025.

-- Q01. Две ветки отчёта о проблемных и длительных рейсах.
-- AP01, AP02, AP04, AP07, AP13. Один рейс может получить две разные метки.
WITH flight_pool AS MATERIALIZED (
    SELECT f.*
    FROM bookings.flights f
),
flagged AS (
    SELECT f.flight_id, f.status, f.scheduled_departure,
           'disruption' AS reason
    FROM flight_pool f
    WHERE f.status = 'Cancelled'
       OR f.actual_departure > f.scheduled_departure + INTERVAL '30 minutes'

    UNION ALL

    SELECT f.flight_id, f.status, f.scheduled_departure,
           'long_flight' AS reason
    FROM flight_pool f
    WHERE f.status <> 'Cancelled'
      AND f.scheduled_arrival - f.scheduled_departure > INTERVAL '5 hours'
)
SELECT f.flight_id, f.status, f.scheduled_departure, f.reason
FROM flagged f
ORDER BY f.scheduled_departure DESC, f.flight_id, f.reason
LIMIT 100;

-- Q02. Поиск пассажиров с глубокой пагинацией.
-- AP02, AP03, AP04, AP06, AP07, AP08, AP15.
-- JOIN создаёт несколько строк на билет с несколькими подходящими посадочными.
SELECT DISTINCT t.ticket_no, t.book_ref, t.passenger_name
FROM bookings.tickets t
JOIN bookings.boarding_passes bp ON bp.ticket_no = t.ticket_no
WHERE bp.boarding_no >= 20
  AND (
      LOWER(t.passenger_name) LIKE '%an%'
      OR t.passenger_name ILIKE '%ov%'
      OR t.book_ref::text LIKE '%A%'
  )
ORDER BY t.passenger_name, t.ticket_no
LIMIT 50 OFFSET 10000;

-- Q03. Рейсы с посадочными талонами, среди которых нет номера 100 и выше.
-- AP05, AP11, AP15. LEFT JOIN выдаёт NULL, если такого талона нет.
-- Если подзапрос вернул хотя бы один NULL, итог пуст.
-- Для сравнения добавьте WHERE bp.flight_id IS NOT NULL после условия ON
-- во вложенном SELECT внутри NOT IN и сравните результаты.
WITH recent_flights AS (
    SELECT f.flight_id, f.scheduled_departure
    FROM bookings.flights f
    WHERE f.status = 'Arrived'
    ORDER BY f.scheduled_departure DESC, f.flight_id
    LIMIT 500
)
SELECT f.flight_id, f.scheduled_departure
FROM recent_flights f
WHERE f.flight_id NOT IN (
    SELECT bp.flight_id
    FROM recent_flights src
    LEFT JOIN bookings.boarding_passes bp
        ON bp.flight_id = src.flight_id AND bp.boarding_no >= 100
)
  AND (
      SELECT COUNT(*)
      FROM bookings.boarding_passes bp
      WHERE bp.flight_id = f.flight_id
  ) > 0
ORDER BY f.scheduled_departure DESC, f.flight_id
LIMIT 50;

-- Q04. Два рейтинга рейсов внутри каждого статуса.
-- AP09, AP14. Проверяйте условия HAVING по отдельности и ищите WindowAgg.
WITH eligible_statuses AS (
    SELECT f.status, COUNT(*) AS flight_count
    FROM bookings.flights f
    GROUP BY f.status
    HAVING f.status <> 'Cancelled' AND COUNT(*) >= 20
),
ranked_flights AS (
    SELECT f.flight_id, f.status, f.scheduled_departure, es.flight_count,
           ROW_NUMBER() OVER (
               PARTITION BY f.status
               ORDER BY f.scheduled_departure DESC, f.flight_id
           ) AS recent_rank,
           RANK() OVER (
               PARTITION BY f.status
               ORDER BY f.scheduled_arrival - f.scheduled_departure DESC
           ) AS duration_rank
    FROM bookings.flights f
    JOIN eligible_statuses es ON es.status = f.status
)
SELECT r.flight_id, r.status, r.scheduled_departure, r.flight_count,
       r.recent_rank, r.duration_rank
FROM ranked_flights r
WHERE r.recent_rank <= 10 OR r.duration_rank <= 3
ORDER BY r.status, r.recent_rank, r.flight_id;

-- Q05. Отчёт по рейсам со случайно пропущенной связью с аэропортом.
-- AP12, AP15. CROSS JOIN ограничен 1000 × 10 входными комбинациями.
-- joined_rows = unique_flights * airport_count для каждой непустой группы.
SELECT f.status, COUNT(*) AS joined_rows,
       COUNT(DISTINCT f.flight_id) AS unique_flights,
       COUNT(DISTINCT a.airport_code) AS airport_count
FROM bookings.flights f
CROSS JOIN bookings.airports_data a
WHERE f.flight_id BETWEEN 1 AND 1000
  AND a.airport_code IN ('AER', 'AMS', 'CDG', 'DME', 'JFK', 'KZN', 'LED', 'LHR', 'OVB', 'SVO')
GROUP BY f.status;

-- Q06. Контроль ложных срабатываний. Требуется список уникальных статусов.
-- AP04, AP05, AP06, AP07. В NOT IN используется столбец с ограничением NOT NULL.
SELECT DISTINCT f.status
FROM bookings.flights f
WHERE (f.status = 'Arrived' OR f.status = 'Departed')
  AND EXISTS (
      SELECT 1
      FROM bookings.boarding_passes bp
      WHERE bp.flight_id = f.flight_id
  )
  AND f.flight_id NOT IN (
      SELECT bp.flight_id
      FROM bookings.boarding_passes bp
      WHERE bp.boarding_no = 150
  )
ORDER BY f.status;
