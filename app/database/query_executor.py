"""Выполнение запросов на переданном соединении; жизненным циклом владеет сервис."""

MAX_SQL_TIMEOUT_MS = 2_147_483_647


# Проверяет тип и допустимый диапазон тайм-аута SQL в миллисекундах.
def validate_sql_timeout(timeout_ms):
    if (
        isinstance(timeout_ms, bool)
        or not isinstance(timeout_ms, int)
        or not 100 <= timeout_ms <= MAX_SQL_TIMEOUT_MS
    ):
        raise ValueError(f"Допустимый тайм-аут SQL от 100 до {MAX_SQL_TIMEOUT_MS} мс.")


class QueryExecutor:
    # Сохраняет соединение, на котором будут выполняться запросы.
    def __init__(self, connection):
        self.connection = connection

    # Выполняет параметризованный запрос и возвращает все строки как словари.
    def fetch_all(self, query, parameters=None):
        from psycopg.rows import dict_row

        with self.connection.cursor(row_factory=dict_row) as cursor:
            # Расширенный протокол не допускает несколько команд в одном вызове.
            cursor.execute(query, parameters, prepare=True)
            return cursor.fetchall()

    # Выполняет параметризованный запрос и возвращает одну строку как словарь.
    def fetch_one(self, query, parameters=None):
        from psycopg.rows import dict_row

        with self.connection.cursor(row_factory=dict_row) as cursor:
            cursor.execute(query, parameters, prepare=True)
            return cursor.fetchone()

    # Выполняет команду без получения набора строк.
    def execute(self, query, parameters=None):
        """Выполняет команду без получения набора строк."""
        with self.connection.cursor() as cursor:
            cursor.execute(query, parameters, prepare=True)
