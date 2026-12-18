# Подключение и выполнение SQL

[Исходники](../README.md) · [Сборщики](../collectors/README.md)

| Модуль | Назначение |
| --- | --- |
| [connection.py](connection.py) | connect_postgresql проверяет параметры и открывает psycopg-соединение |
| [query_executor.py](query_executor.py) | QueryExecutor выполняет команды на переданном соединении |

`connect_postgresql` принимает именованные host, port, database, user, password
и sslmode. Разрешены localhost, 127.0.0.1 и ::1. Для hostaddr выбирается числовой
loopback, имя базы проверяется на отсутствие URI и строки подключения.

Соединение задаёт connect_timeout 5 секунд, application_name QueryLens,
отключённое GSS-шифрование, чтение по умолчанию и statement_timeout 5000 мс.
Режим SSL передаётся из параметров. Создавший соединение сервис или контроллер
управляет его жизненным циклом.

QueryExecutor предоставляет `fetch_all`, `fetch_one` и `execute`.
Методы получения возвращают словари строк или список таких словарей,
`fetch_one` может вернуть None. Исполнитель использует параметры запроса
и `prepare=True`, закрывает курсор, при этом соединение остаётся у владельца.

`validate_sql_timeout` принимает целое число от 100 до 2147483647 мс,
исключая boolean. Тайм-аут измеренного EXPLAIN задаётся сборщиком explain.
Проверка допустимого SELECT находится в analyzers/sql_features.py.
