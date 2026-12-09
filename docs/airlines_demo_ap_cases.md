# QueryLens: 75 SQL-сценариев для `airlines_demo`

Пять примеров на каждый код AP01–AP15. Они рассчитаны на демонстрационную базу
«Авиаперевозки» Postgres Professional версии 2025-09-01 (таблицы в схеме
`bookings`). [Описание схемы и загрузка](https://postgrespro.com/community/demodb).

Это **ручной набор входных данных**, а не автоматические unit-тесты. Unit-тест
передаёт SQL и заранее известный JSON-план анализатору и проверяет конкретное
поле результата. Здесь можно сначала проверить распознавание конструкций в
QueryLens на настоящем PostgreSQL, а затем сохранить подходящие случаи как
фикстуры. План и скорость зависят от объёма базы, статистики и настроек сервера.

Подключите QueryLens к `localhost`, базе `airlines_demo`. Если база после импорта
по-прежнему называется `demo`, используйте это имя подключения. В редакторе
**выделяйте ровно один SELECT** перед нажатием «Анализировать»: приложение не
принимает несколько операторов одновременно. Сначала используйте режим обычного
`EXPLAIN`. Режим `ANALYZE` исполняет запрос; для AP12 и тяжёлых JOIN он может
занять время. Примеры только читают данные, без DDL и DML.

«Ожидается APxx» означает синтаксического кандидата для проверки, а не
доказанную причину замедления. У некоторых запросов одновременно срабатывают
другие коды. Пустой результат SQL тоже допустим: проверяется анализ запроса.

## AP01 — выбор всех столбцов

Ожидается AP01. Запросы 1–3 используют обычный `*`, 4–5 — `alias.*`.

1. Все поля нескольких бронирований.
   ```sql
   SELECT * FROM bookings.bookings LIMIT 20;
   ```
2. Все поля билетов с фамилией, начинающейся на S.
   ```sql
   SELECT * FROM bookings.tickets WHERE passenger_name LIKE 'S%' LIMIT 20;
   ```
3. Все поля завершённых рейсов.
   ```sql
   SELECT * FROM bookings.flights WHERE status = 'Arrived' LIMIT 20;
   ```
4. Все поля посадочного талона для одного рейса.
   ```sql
   SELECT bp.* FROM bookings.boarding_passes bp WHERE bp.flight_id = 100 LIMIT 20;
   ```
5. Все поля сегментов бизнес-класса.
   ```sql
   SELECT s.* FROM bookings.segments s WHERE s.fare_conditions = 'Business' LIMIT 20;
   ```

## AP02 — выражение над столбцом в `WHERE`

Ожидается AP02. Наличие функции или вычисления ещё не доказывает, что индекс
непригоден: важны индекс по выражению и план.

1. Поиск по приведённому к нижнему регистру имени.
   ```sql
   SELECT ticket_no, passenger_name FROM bookings.tickets WHERE lower(passenger_name) = 'ivan ivanov' LIMIT 20;
   ```
2. Выбор рейсов за день с приведением времени.
   ```sql
   SELECT flight_id, scheduled_departure FROM bookings.flights WHERE scheduled_departure::date = DATE '2025-10-01' LIMIT 20;
   ```
3. Суммы бронирований после вычисления.
   ```sql
   SELECT book_ref, total_amount FROM bookings.bookings WHERE total_amount * 1.2 > 50000 LIMIT 20;
   ```
4. Длина номера билета в фильтре.
   ```sql
   SELECT ticket_no FROM bookings.tickets WHERE length(ticket_no) = 13 LIMIT 20;
   ```
5. Поиск по округлённой стоимости сегмента.
   ```sql
   SELECT ticket_no, price FROM bookings.segments WHERE round(price / 1000) = 5 LIMIT 20;
   ```

## AP03 — `LIKE`/`ILIKE` с начальным `%`

Ожидается AP03. Шаблон задан литералом, чтобы QueryLens мог увидеть ведущий `%`.

1. Подстрока в имени пассажира.
   ```sql
   SELECT ticket_no, passenger_name FROM bookings.tickets WHERE passenger_name ILIKE '%alex%' LIMIT 20;
   ```
2. Номер билета, оканчивающийся на цифры.
   ```sql
   SELECT ticket_no FROM bookings.tickets WHERE ticket_no LIKE '%123' LIMIT 20;
   ```
3. Часть номера маршрута.
   ```sql
   SELECT flight_id, route_no FROM bookings.flights WHERE route_no LIKE '%10%' LIMIT 20;
   ```
4. Подстрока в коде пассажира.
   ```sql
   SELECT ticket_no, passenger_id FROM bookings.tickets WHERE passenger_id LIKE '%456%' LIMIT 20;
   ```
5. Подстрока в названии города (через представление).
   ```sql
   SELECT airport_code, city FROM bookings.airports WHERE city ILIKE '%mos%' LIMIT 20;
   ```

## AP04 — группы условий `OR`

Ожидается AP04 для `OR` в `WHERE`.

1. Рейсы с двумя статусами.
   ```sql
   SELECT flight_id, status FROM bookings.flights WHERE status = 'Delayed' OR status = 'Cancelled' LIMIT 20;
   ```
2. Бронирования дорогие или с конкретным номером.
   ```sql
   SELECT book_ref, total_amount FROM bookings.bookings WHERE total_amount > 100000 OR book_ref = 'JU35I4' LIMIT 20;
   ```
3. Два класса перелёта.
   ```sql
   SELECT ticket_no, fare_conditions FROM bookings.segments WHERE fare_conditions = 'Business' OR fare_conditions = 'Comfort' LIMIT 20;
   ```
4. Два диапазона номеров рейса.
   ```sql
   SELECT flight_id FROM bookings.flights WHERE flight_id < 1000 OR flight_id > 100000 LIMIT 20;
   ```
5. Имя пассажира или его идентификатор.
   ```sql
   SELECT ticket_no, passenger_name FROM bookings.tickets WHERE passenger_name LIKE 'A%' OR passenger_id LIKE 'RU%' LIMIT 20;
   ```

## AP05 — `NOT IN` с подзапросом

Ожидается AP05. Случаи 1–4 используют столбцы `NOT NULL`: это контроль того,
что QueryLens не должен без доказательств заявлять об ошибке `NULL`. В случае 5
`LEFT JOIN` может дать `NULL`, поэтому результат `NOT IN` может стать пустым.

1. Рейсы без сегментов.
   ```sql
   SELECT f.flight_id FROM bookings.flights f WHERE f.flight_id NOT IN (SELECT s.flight_id FROM bookings.segments s) LIMIT 20;
   ```
2. Билеты без посадочных талонов.
   ```sql
   SELECT t.ticket_no FROM bookings.tickets t WHERE t.ticket_no NOT IN (SELECT bp.ticket_no FROM bookings.boarding_passes bp) LIMIT 20;
   ```
3. Бронирования без исходящих билетов.
   ```sql
   SELECT b.book_ref FROM bookings.bookings b WHERE b.book_ref NOT IN (SELECT t.book_ref FROM bookings.tickets t WHERE t.outbound = true) LIMIT 20;
   ```
4. Рейсы, не представленные среди посадочных талонов.
   ```sql
   SELECT f.flight_id FROM bookings.flights f WHERE f.flight_id NOT IN (SELECT bp.flight_id FROM bookings.boarding_passes bp WHERE bp.boarding_no >= 50) LIMIT 20;
   ```
5. Подзапрос со значениями `NULL` после внешнего соединения.
   ```sql
   SELECT f.flight_id FROM bookings.flights f WHERE f.flight_id NOT IN (SELECT bp.flight_id FROM bookings.flights src LEFT JOIN bookings.boarding_passes bp ON bp.flight_id = src.flight_id WHERE src.flight_id BETWEEN 1 AND 1000) LIMIT 20;
   ```

## AP06 — `DISTINCT`

Ожидается AP06. В примерах 1–2 уникальность результата может быть обоснована
самой схемой: это полезная проверка против поспешного совета удалить `DISTINCT`.

1. Уникальные идентификаторы рейсов.
   ```sql
   SELECT DISTINCT flight_id FROM bookings.flights LIMIT 20;
   ```
2. Уникальные номера билетов.
   ```sql
   SELECT DISTINCT ticket_no FROM bookings.tickets LIMIT 20;
   ```
3. Статусы рейсов.
   ```sql
   SELECT DISTINCT status FROM bookings.flights;
   ```
4. Идентификаторы пассажиров с посадочными талонами.
   ```sql
   SELECT DISTINCT t.passenger_id FROM bookings.tickets t JOIN bookings.boarding_passes bp ON bp.ticket_no = t.ticket_no LIMIT 20;
   ```
5. Классы перелёта.
   ```sql
   SELECT DISTINCT fare_conditions FROM bookings.segments;
   ```

## AP07 — сортировка результата

Ожидается AP07. Сортировка может быть необходимой для интерфейса и может
обслуживаться индексом без отдельного узла `Sort`.

1. Самые поздние рейсы.
   ```sql
   SELECT flight_id, scheduled_departure FROM bookings.flights ORDER BY scheduled_departure DESC LIMIT 20;
   ```
2. Самые дорогие бронирования.
   ```sql
   SELECT book_ref, total_amount FROM bookings.bookings ORDER BY total_amount DESC LIMIT 20;
   ```
3. Имена пассажиров по алфавиту.
   ```sql
   SELECT ticket_no, passenger_name FROM bookings.tickets ORDER BY passenger_name LIMIT 20;
   ```
4. Самые дорогие сегменты.
   ```sql
   SELECT ticket_no, flight_id, price FROM bookings.segments ORDER BY price DESC LIMIT 20;
   ```
5. Посадочные талоны по времени посадки.
   ```sql
   SELECT ticket_no, boarding_time FROM bookings.boarding_passes ORDER BY boarding_time DESC LIMIT 20;
   ```

## AP08 — пагинация с `OFFSET`

Ожидается AP08. Глубокие страницы здесь нужны для исследования плана; фактическое
число возвращённых строк зависит от выбранной версии базы.

1. Страница рейсов.
   ```sql
   SELECT flight_id, scheduled_departure FROM bookings.flights ORDER BY flight_id LIMIT 50 OFFSET 1000;
   ```
2. Далёкая страница бронирований.
   ```sql
   SELECT book_ref, book_date FROM bookings.bookings ORDER BY book_ref LIMIT 50 OFFSET 100000;
   ```
3. Далёкая страница билетов.
   ```sql
   SELECT ticket_no, passenger_name FROM bookings.tickets ORDER BY ticket_no LIMIT 50 OFFSET 500000;
   ```
4. Страница сегментов.
   ```sql
   SELECT ticket_no, flight_id FROM bookings.segments ORDER BY ticket_no, flight_id LIMIT 50 OFFSET 1000000;
   ```
5. Страница посадочных талонов.
   ```sql
   SELECT ticket_no, flight_id FROM bookings.boarding_passes ORDER BY ticket_no, flight_id LIMIT 50 OFFSET 2000000;
   ```

## AP09 — `HAVING`

Ожидается AP09. Условия с агрегатами в 1–4 нельзя просто перенести в `WHERE`.

1. Статусы с большим числом рейсов.
   ```sql
   SELECT status, COUNT(*) AS flights_count FROM bookings.flights GROUP BY status HAVING COUNT(*) > 100;
   ```
2. Даты с большим числом бронирований.
   ```sql
   SELECT book_date::date AS day, COUNT(*) AS bookings_count FROM bookings.bookings GROUP BY book_date::date HAVING COUNT(*) > 100;
   ```
3. Рейсы с большим числом сегментов.
   ```sql
   SELECT flight_id, COUNT(*) AS passengers FROM bookings.segments GROUP BY flight_id HAVING COUNT(*) > 50 LIMIT 20;
   ```
4. Маршруты с высокой средней ценой сегмента.
   ```sql
   SELECT f.route_no, AVG(s.price) AS average_price FROM bookings.flights f JOIN bookings.segments s ON s.flight_id = f.flight_id GROUP BY f.route_no HAVING AVG(s.price) > 50000 LIMIT 20;
   ```
5. Статусы, отфильтрованные после группировки без зависимости от агрегата.
   ```sql
   SELECT status, COUNT(*) FROM bookings.flights GROUP BY status HAVING status = 'Arrived';
   ```

## AP10 — N+1 на уровне приложения

У AP10 **нет синтаксического признака в одном SQL**. QueryLens без трассы
операции приложения должен показать недостаток контекста, а не утверждать N+1.
Для ручного опыта сначала получите пять `flight_id`:

```sql
SELECT flight_id FROM bookings.flights ORDER BY flight_id LIMIT 5;
```

Затем приложение могло бы выполнить пять запросов ниже по одному разу на каждый
полученный ID. Здесь ID выбираются вложенным запросом ради воспроизводимости;
такая запись сама по себе не является N+1. В реальном приложении вместо этого
подставляют пять уже полученных ID в отдельные вызовы.

1. Посчитать пассажиров первого рейса.
   ```sql
   SELECT COUNT(*) FROM bookings.segments WHERE flight_id = (SELECT flight_id FROM bookings.flights ORDER BY flight_id LIMIT 1 OFFSET 0);
   ```
2. Посчитать пассажиров второго рейса.
   ```sql
   SELECT COUNT(*) FROM bookings.segments WHERE flight_id = (SELECT flight_id FROM bookings.flights ORDER BY flight_id LIMIT 1 OFFSET 1);
   ```
3. Посчитать пассажиров третьего рейса.
   ```sql
   SELECT COUNT(*) FROM bookings.segments WHERE flight_id = (SELECT flight_id FROM bookings.flights ORDER BY flight_id LIMIT 1 OFFSET 2);
   ```
4. Посчитать пассажиров четвёртого рейса.
   ```sql
   SELECT COUNT(*) FROM bookings.segments WHERE flight_id = (SELECT flight_id FROM bookings.flights ORDER BY flight_id LIMIT 1 OFFSET 3);
   ```
5. Посчитать пассажиров пятого рейса.
   ```sql
   SELECT COUNT(*) FROM bookings.segments WHERE flight_id = (SELECT flight_id FROM bookings.flights ORDER BY flight_id LIMIT 1 OFFSET 4);
   ```

## AP11 — `COUNT` для проверки существования

Ожидается AP11 как кандидат, но назначение результата задаёт приложение.
Здесь результат `COUNT(*) > 0` явно является булевым; для сравнения полезен
`EXISTS` с тем же условием.

1. Есть ли сегменты у рейса 100.
   ```sql
   SELECT (SELECT COUNT(*) FROM bookings.segments WHERE flight_id = 100) > 0 AS has_segments;
   ```
2. Есть ли посадочные талоны у рейса 100.
   ```sql
   SELECT (SELECT COUNT(*) FROM bookings.boarding_passes WHERE flight_id = 100) > 0 AS has_boarding_passes;
   ```
3. Есть ли отменённые рейсы.
   ```sql
   SELECT (SELECT COUNT(*) FROM bookings.flights WHERE status = 'Cancelled') > 0 AS has_cancellations;
   ```
4. Есть ли дорогие бронирования.
   ```sql
   SELECT (SELECT COUNT(*) FROM bookings.bookings WHERE total_amount > 100000) > 0 AS has_expensive_bookings;
   ```
5. Есть ли билеты на конкретное бронирование.
   ```sql
   SELECT (SELECT COUNT(*) FROM bookings.tickets WHERE book_ref = 'JU35I4') > 0 AS has_tickets;
   ```

## AP12 — декартово произведение

Ожидается AP12 при отсутствии связи между источниками. Условия по ключам
ограничивают размер входов, чтобы опыт не создал огромный промежуточный результат.
Проверяйте план: наличие `CROSS JOIN` не доказывает ошибку в бизнес-логике.

1. Рейсы с ID от 1 до 100 сопоставлены 5 аэропортам.
   ```sql
   SELECT f.flight_id, a.airport_code FROM bookings.flights f CROSS JOIN bookings.airports_data a WHERE f.flight_id BETWEEN 1 AND 100 AND a.airport_code IN ('AER', 'AMS', 'CDG', 'DME', 'JFK');
   ```
2. Одно бронирование сопоставлено всем местам бизнес-класса.
   ```sql
   SELECT b.book_ref, s.airplane_code, s.seat_no FROM bookings.bookings b CROSS JOIN bookings.seats s WHERE b.book_ref = 'JU35I4' AND s.fare_conditions = 'Business';
   ```
3. Один билет сопоставлен рейсам с ID от 1 до 100.
   ```sql
   SELECT t.ticket_no, f.flight_id FROM bookings.tickets t CROSS JOIN bookings.flights f WHERE t.ticket_no = '0005433348362' AND f.flight_id BETWEEN 1 AND 100;
   ```
4. Две независимые таблицы в `FROM` без условия соединения.
   ```sql
   SELECT f.flight_id, a.airport_code FROM bookings.flights f, bookings.airports_data a WHERE f.flight_id BETWEEN 1 AND 20 AND a.airport_code IN ('AMS', 'CDG', 'LHR');
   ```
5. Рейсы с ID от 1 до 30 сопоставлены местам самолёта без связи по модели.
   ```sql
   SELECT f.flight_id, s.seat_no FROM bookings.flights f CROSS JOIN bookings.seats s WHERE f.flight_id BETWEEN 1 AND 30 AND s.airplane_code = '733';
   ```

## AP13 — CTE (`WITH`)

Ожидается AP13. CTE может быть полезен для читаемости; его материализация и
стоимость определяются планом. Здесь есть одиночный, цепочка и повторное чтение.

1. Недавние рейсы.
   ```sql
   WITH recent AS (SELECT flight_id, scheduled_departure FROM bookings.flights WHERE status = 'Arrived') SELECT flight_id FROM recent LIMIT 20;
   ```
2. Дорогие бронирования и связанные билеты.
   ```sql
   WITH expensive AS (SELECT book_ref FROM bookings.bookings WHERE total_amount > 100000) SELECT t.ticket_no FROM bookings.tickets t JOIN expensive e ON e.book_ref = t.book_ref LIMIT 20;
   ```
3. Два связанных CTE.
   ```sql
   WITH daily AS (SELECT book_date::date AS day, COUNT(*) AS n FROM bookings.bookings GROUP BY book_date::date), busy AS (SELECT day, n FROM daily WHERE n > 100) SELECT day, n FROM busy LIMIT 20;
   ```
4. Принудительно материализованный CTE.
   ```sql
   WITH pool AS MATERIALIZED (SELECT flight_id, status FROM bookings.flights) SELECT flight_id FROM pool WHERE status = 'Delayed' LIMIT 20;
   ```
5. Одно и то же CTE читается двумя подзапросами.
   ```sql
   WITH pool AS (SELECT flight_id, status FROM bookings.flights) SELECT (SELECT COUNT(*) FROM pool WHERE status = 'Arrived') AS arrived, (SELECT COUNT(*) FROM pool WHERE status = 'Cancelled') AS cancelled;
   ```

## AP14 — оконные функции

Ожидается AP14. Сравнивайте узел `WindowAgg`, порядок строк и объём входа.

1. Нумерация рейсов в каждом статусе.
   ```sql
   SELECT flight_id, status, ROW_NUMBER() OVER (PARTITION BY status ORDER BY scheduled_departure) AS rn FROM bookings.flights LIMIT 20;
   ```
2. Ранг бронирований по сумме.
   ```sql
   SELECT book_ref, total_amount, RANK() OVER (ORDER BY total_amount DESC) AS amount_rank FROM bookings.bookings LIMIT 20;
   ```
3. Средняя стоимость сегмента для каждого рейса.
   ```sql
   SELECT flight_id, ticket_no, price, AVG(price) OVER (PARTITION BY flight_id) AS flight_avg FROM bookings.segments LIMIT 20;
   ```
4. Предыдущее время вылета на маршруте.
   ```sql
   SELECT flight_id, route_no, scheduled_departure, LAG(scheduled_departure) OVER (PARTITION BY route_no ORDER BY scheduled_departure) AS previous_departure FROM bookings.flights LIMIT 20;
   ```
5. Накопительная сумма бронирований по дате.
   ```sql
   SELECT book_ref, book_date, SUM(total_amount) OVER (ORDER BY book_date, book_ref ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW) AS running_total FROM bookings.bookings LIMIT 20;
   ```

## AP15 — соединения `JOIN`

Ожидается AP15. Разные ключи и кратность помогают проверить привязку правила
к плану. Корректный `JOIN` сам по себе не является антипаттерном.

1. Бронирование и его билеты.
   ```sql
   SELECT b.book_ref, t.ticket_no FROM bookings.bookings b JOIN bookings.tickets t ON t.book_ref = b.book_ref LIMIT 20;
   ```
2. Билеты и их сегменты.
   ```sql
   SELECT t.ticket_no, s.flight_id, s.price FROM bookings.tickets t JOIN bookings.segments s ON s.ticket_no = t.ticket_no LIMIT 20;
   ```
3. Сегменты и соответствующие рейсы.
   ```sql
   SELECT s.ticket_no, f.route_no, f.scheduled_departure FROM bookings.segments s JOIN bookings.flights f ON f.flight_id = s.flight_id LIMIT 20;
   ```
4. Посадочные талоны и сегменты по составному ключу.
   ```sql
   SELECT bp.ticket_no, bp.flight_id, s.price FROM bookings.boarding_passes bp JOIN bookings.segments s ON s.ticket_no = bp.ticket_no AND s.flight_id = bp.flight_id LIMIT 20;
   ```
5. Рейсы и маршруты с учётом срока действия маршрута.
   ```sql
   SELECT f.flight_id, r.departure_airport, r.arrival_airport FROM bookings.flights f JOIN bookings.routes r ON r.route_no = f.route_no AND r.validity @> f.scheduled_departure LIMIT 20;
   ```
 
## Что должна вернуть QueryLens

Ниже приведены коды, которые должны появиться в triage.findings для каждого
SQL-сценария по текущему синтаксическому анализатору. Код раздела — основной
проверяемый AP; дополнительные коды указаны, потому что запрос содержит и их
конструкции. Например, ORDER BY вместе с OFFSET даст и AP07, и AP08.

| Сценарий | Ожидаемые AP | Пояснение |
|---|---|---|
| AP01-Q1–Q5 | AP01 | Во всех пяти запросах выбираются все столбцы через * или alias.*. |
| AP02-Q1–Q5 | AP02 | Функция, приведение типа или вычисление над столбцом используется в WHERE. |
| AP03-Q1–Q5 | AP03 | LIKE/ILIKE в WHERE начинается с %. |
| AP04-Q1–Q5 | AP04 | В фильтре WHERE есть группа условий OR. |
| AP05-Q1–Q4 | AP05 | Используется NOT IN с подзапросом; ключи результата подзапросов не допускают NULL. |
| AP05-Q5 | AP05, AP15 | NOT IN проверяется на семантику NULL; во вложенном запросе есть JOIN. |
| AP06-Q1–Q3 | AP06 | Есть DISTINCT; уникальность результата нужно оценивать с учётом выбранных полей. |
| AP06-Q4 | AP06, AP15 | DISTINCT устраняет повторы после соединения билетов с посадочными талонами. |
| AP06-Q5 | AP06 | Есть DISTINCT по классам перелёта. |
| AP07-Q1–Q5 | AP07 | Есть сортировка ORDER BY; сама по себе она не означает замедление. |
| AP08-Q1–Q5 | AP07, AP08 | Во всех запросах есть ORDER BY для порядка страницы и положительный OFFSET. |
| AP09-Q1–Q3, AP09-Q5 | AP09, AP11 | Есть HAVING и COUNT(*); AP11 отмечает подсчёт, но нужен контекст, требуется ли точное число. |
| AP09-Q4 | AP09, AP15 | Есть фильтр HAVING по агрегату и соединение рейсов с сегментами. |
| Подготовка AP10 | AP07, AP08 | Запрос со списком рейсов содержит ORDER BY и LIMIT. |
| AP10-Q1 | AP07, AP11 | Считаются сегменты первого рейса; COUNT(*) найден, трассы приложения нет. |
| AP10-Q2–Q5 | AP07, AP08, AP11 | В вызовах есть подзапрос с ORDER BY/OFFSET и внешний COUNT(*); AP10 по отдельности не ожидается. |
| AP11-Q1–Q5 | AP11 | COUNT(*) > 0 возвращает признак наличия; QueryLens должна предложить проверить эквивалентность с EXISTS. |
| AP12-Q1–Q5 | AP12, AP15 | Есть декартово сочетание независимых источников, то есть одновременно присутствует соединение без условия связи. |
| AP13-Q1 | AP13 | Используется CTE WITH. |
| AP13-Q2 | AP13, AP15 | CTE соединяется с tickets. |
| AP13-Q3 | AP11, AP13 | CTE содержит COUNT(*), затем используется другой CTE. |
| AP13-Q4 | AP13 | Используется CTE с MATERIALIZED. |
| AP13-Q5 | AP11, AP13 | CTE читается дважды; в подзапросах считаются строки через COUNT(*). |
| AP14-Q1–Q5 | AP14 | Используется оконная функция с OVER. |
| AP15-Q1–Q5 | AP15 | Используется JOIN; AP15 проверяет его план и связи, но не считает любой JOIN ошибкой. |

Для AP10 статус insufficient_data относится к самому правилу AP10 при
отсутствии трассы. Другие AP в строках AP10 ожидаемы из-за синтаксиса этих
отдельных SQL. Чтобы проверить N+1, передайте QueryLens трассу одной
операции приложения с пятью повторными вызовами запроса по разным flight_id.

Проверяйте результат в два этапа.

1. В диагностических данных JSON найдите поле triage.findings. Для каждого
   сценария ожидается запись с указанным rule_id и статусом candidate.
2. В итоговом отчёте найдите соответствующее правило. Там могут появиться
   состояния needs_evidence, semantic_review, optimization_candidate или
   not_detected: они зависят от JSON-плана, индексов, статистики и требований
   к результату. Синтаксический кандидат не должен автоматически называться
   доказанной причиной медленной работы.

Для обычных правил ожидаемый общий фрагмент JSON выглядит так:

~~~json
{
  "rule_id": "APxx",
  "status": "candidate",
  "cause_assessment": "not_evaluated"
}
~~~

Поле syntax_matches должно содержать найденную конструкцию SQL. Если запрос
одновременно содержит несколько конструкций, QueryLens может вернуть несколько
кандидатов. Например, запрос AP09-Q4 содержит также JOIN, поэтому появится и
AP15.

### AP01

| Сценарий | Что ожидается |
|---|---|
| AP01-Q1 | AP01, статус candidate; syntax_matches содержит SELECT *. |
| AP01-Q2 | AP01, статус candidate; найден SELECT *, фильтр LIKE не меняет этот ожидаемый результат. |
| AP01-Q3 | AP01, статус candidate; найден SELECT *. |
| AP01-Q4 | AP01, статус candidate; найден bp.* с квалификатором bp. |
| AP01-Q5 | AP01, статус candidate; найден s.* с квалификатором s. |

### AP02

| Сценарий | Что ожидается |
|---|---|
| AP02-Q1 | AP02, статус candidate; тип выражения function, выражение lower(passenger_name). |
| AP02-Q2 | AP02, статус candidate; тип выражения cast, выражение с scheduled_departure::date. |
| AP02-Q3 | AP02, статус candidate; тип выражения arithmetic, выражение с total_amount * 1.2. |
| AP02-Q4 | AP02, статус candidate; тип выражения function, выражение length(ticket_no). |
| AP02-Q5 | AP02, статус candidate; функция round и арифметическое выражение над price. |

### AP03

| Сценарий | Что ожидается |
|---|---|
| AP03-Q1 | AP03, статус candidate; operator=ILIKE, has_leading_wildcard=true. |
| AP03-Q2 | AP03, статус candidate; operator=LIKE, ведущий % найден. |
| AP03-Q3 | AP03, статус candidate; ведущий % в шаблоне route_no. |
| AP03-Q4 | AP03, статус candidate; ведущий % в шаблоне passenger_id. |
| AP03-Q5 | AP03, статус candidate; ILIKE и ведущий % в условии WHERE. |

### AP04

| Сценарий | Что ожидается |
|---|---|
| AP04-Q1 | AP04, статус candidate; одна группа OR в WHERE. |
| AP04-Q2 | AP04, статус candidate; одна группа OR в WHERE. |
| AP04-Q3 | AP04, статус candidate; одна группа OR в WHERE. |
| AP04-Q4 | AP04, статус candidate; одна группа OR в WHERE. |
| AP04-Q5 | AP04, статус candidate; одна группа OR в WHERE. |

### AP05

| Сценарий | Что ожидается |
|---|---|
| AP05-Q1 | AP05, статус candidate; найден подзапрос NOT IN. |
| AP05-Q2 | AP05, статус candidate; найден подзапрос NOT IN. |
| AP05-Q3 | AP05, статус candidate; найден подзапрос NOT IN. |
| AP05-Q4 | AP05, статус candidate; найден подзапрос NOT IN. |
| AP05-Q5 | AP05, статус candidate; найден NOT IN, а проверка NULL должна остаться в ограничениях результата. |

### AP06

| Сценарий | Что ожидается |
|---|---|
| AP06-Q1 | AP06, статус candidate; DISTINCT найден, но при первичном ключе возможно состояние not_detected в итоговом дереве. |
| AP06-Q2 | AP06, статус candidate; DISTINCT найден, но ticket_no уже уникален по первичному ключу. |
| AP06-Q3 | AP06, статус candidate; найден обычный DISTINCT. |
| AP06-Q4 | AP06, статус candidate; найден DISTINCT после JOIN. |
| AP06-Q5 | AP06, статус candidate; найден DISTINCT по классу перелёта. |

### AP07

| Сценарий | Что ожидается |
|---|---|
| AP07-Q1 | AP07, статус candidate; найден ORDER BY scheduled_departure. |
| AP07-Q2 | AP07, статус candidate; найден ORDER BY total_amount. |
| AP07-Q3 | AP07, статус candidate; найден ORDER BY passenger_name. |
| AP07-Q4 | AP07, статус candidate; найден ORDER BY price. |
| AP07-Q5 | AP07, статус candidate; найден ORDER BY boarding_time. |

### AP08

| Сценарий | Что ожидается |
|---|---|
| AP08-Q1 | AP08, статус candidate; OFFSET 1000 распознан как положительное смещение. |
| AP08-Q2 | AP08, статус candidate; OFFSET 100000 распознан. |
| AP08-Q3 | AP08, статус candidate; OFFSET 500000 распознан. |
| AP08-Q4 | AP08, статус candidate; OFFSET 1000000 распознан. |
| AP08-Q5 | AP08, статус candidate; OFFSET 2000000 распознан. |

### AP09

| Сценарий | Что ожидается |
|---|---|
| AP09-Q1 | AP09, статус candidate; найден HAVING COUNT(*) > 100. |
| AP09-Q2 | AP09, статус candidate; найден HAVING COUNT(*) > 100. |
| AP09-Q3 | AP09, статус candidate; найден HAVING COUNT(*) > 50. |
| AP09-Q4 | AP09, статус candidate; найден HAVING AVG(s.price) > 50000, также возможен AP15. |
| AP09-Q5 | AP09, статус candidate; найден HAVING status = 'Arrived'. |

### AP10

| Сценарий | Что ожидается |
|---|---|
| AP10-Q1–Q5 | Каждый SQL при отдельном запуске не должен давать AP10: статус правила insufficient_data, потому что нет трассы операции приложения. |
| Серия AP10-Q1–Q5 | После передачи QueryLens трассы одной операции приложения с пятью одинаковыми запросами, отличающимися только flight_id, ожидается отдельная проверка AP10; по одному SQL такой вывод делать нельзя. |

### AP11

| Сценарий | Что ожидается |
|---|---|
| AP11-Q1 | AP11, статус candidate; найден COUNT(*) > 0, итоговое состояние может стать boolean_existence_candidate. |
| AP11-Q2 | AP11, статус candidate; найден COUNT(*) > 0, ожидается рекомендация сравнить EXISTS. |
| AP11-Q3 | AP11, статус candidate; найден COUNT(*) > 0. |
| AP11-Q4 | AP11, статус candidate; найден COUNT(*) > 0. |
| AP11-Q5 | AP11, статус candidate; найден COUNT(*) > 0. |

### AP12

| Сценарий | Что ожидается |
|---|---|
| AP12-Q1 | AP12, статус candidate; группы источников независимы, есть CROSS JOIN. |
| AP12-Q2 | AP12, статус candidate; группы источников независимы, есть CROSS JOIN. |
| AP12-Q3 | AP12, статус candidate; группы источников независимы, есть CROSS JOIN. |
| AP12-Q4 | AP12, статус candidate; источники перечислены через запятую без условия связи. |
| AP12-Q5 | AP12, статус candidate; CROSS JOIN не связывает рейсы с местами по airplane_code. |

WHERE в этих пяти запросах ограничивает количество строк, но не создаёт связи
между источниками. Поэтому ожидается независимый источник в
source_connection_graph и состояние AP12, требующее проверки смысла сочетаний.

### AP13

| Сценарий | Что ожидается |
|---|---|
| AP13-Q1 | AP13, статус candidate; найден CTE recent. |
| AP13-Q2 | AP13, статус candidate; найден CTE expensive, также возможен AP15. |
| AP13-Q3 | AP13, статус candidate; найдена цепочка CTE daily → busy. |
| AP13-Q4 | AP13, статус candidate; найден MATERIALIZED CTE. |
| AP13-Q5 | AP13, статус candidate; CTE читается двумя подзапросами. |

### AP14

| Сценарий | Что ожидается |
|---|---|
| AP14-Q1 | AP14, статус candidate; найдено окно ROW_NUMBER(). |
| AP14-Q2 | AP14, статус candidate; найдено окно RANK(). |
| AP14-Q3 | AP14, статус candidate; найдено окно AVG(...) OVER. |
| AP14-Q4 | AP14, статус candidate; найдено окно LAG(...) OVER. |
| AP14-Q5 | AP14, статус candidate; найдено окно SUM(...) OVER. |

### AP15

| Сценарий | Что ожидается |
|---|---|
| AP15-Q1 | AP15, статус candidate; соединены bookings и tickets по book_ref. |
| AP15-Q2 | AP15, статус candidate; соединены tickets и segments по ticket_no. |
| AP15-Q3 | AP15, статус candidate; соединены segments и flights по flight_id. |
| AP15-Q4 | AP15, статус candidate; соединение использует составной ключ. |
| AP15-Q5 | AP15, статус candidate; соединение учитывает routes.validity, возможна проверка диапазонного условия. |

## Как считать результат теста

Для каждого сценария сохраните два значения:

~~~text
expected_rule = APxx
expected_triage_status = candidate
~~~

Проверка считается успешной, если в triage.findings есть ожидаемый rule_id,
статус совпадает, а syntax_matches содержит соответствующую конструкцию.
Для AP10 успешный результат одиночного запроса — insufficient_data; успешный
результат серии с трассой — обнаружение N+1 после передачи контекста операции.

Значения execution_time_ms, узлы плана, risk_assessment и финальная
рекомендация не фиксируйте как жёсткие числа в unit-тесте: они зависят от
статистики PostgreSQL, кэша, индексов, версии сервера и размера базы.
