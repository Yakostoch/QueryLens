import sqlite3

from PySide6 import QtCore

from app.reporters.serialization import serialize_analysis_result
from app.storage.history import HistoryStore


class HistoryController(QtCore.QObject):
    entries_changed = QtCore.Signal(object)
    failed = QtCore.Signal(str)

    # Открывает хранилище истории и запоминает ошибку его инициализации.
    def __init__(self, path, parent=None):
        super().__init__(parent)
        self.store = None
        self.initial_error = None
        self.last_error = None
        self._search = ""
        try:
            self.store = HistoryStore(path)
        except (OSError, sqlite3.Error) as error:
            self.initial_error = str(error)

    # Ищет записи истории и передаёт найденные результаты через сигнал.
    def search(self, text=""):
        self._search = text
        try:
            entries = self.store.search(text) if self.store is not None else []
            self.entries_changed.emit([dict(entry) for entry in entries])
        except sqlite3.Error as error:
            self.failed.emit(str(error))

    # Сохраняет запрос с результатом анализа и сообщает об успехе записи.
    def add(self, sql, result):
        self.last_error = None
        if self.store is None:
            return False
        try:
            self.store.add(sql, serialize_analysis_result(result))
        except (sqlite3.Error, TypeError, ValueError) as error:
            self.last_error = str(error)
            self.failed.emit(str(error))
            return False
        self.search(self._search)
        return True

    # Удаляет запись истории и обновляет результаты текущего поиска.
    def delete(self, query_id):
        if self.store is None:
            return False
        try:
            self.store.delete(query_id)
        except sqlite3.Error as error:
            self.failed.emit(str(error))
            return False
        self.search(self._search)
        return True

    # Закрывает хранилище истории, если оно доступно.
    def close(self):
        if self.store is not None:
            self.store.close()
            self.store = None
