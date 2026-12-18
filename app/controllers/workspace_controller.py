from pathlib import Path

from PySide6 import QtCore

from app.controllers.collection_controller import CollectionController
from app.controllers.connection_controller import ConnectionController
from app.controllers.history_controller import HistoryController
from app.controllers.monitoring_controller import MonitoringController
from app.controllers.settings_controller import SettingsController
from app.services.analysis_service import AnalysisService
from app.workers.analysis_worker import AnalysisWorker


class WorkspaceController(QtCore.QObject):
    """Управляет рабочими задачами и ресурсами приложения."""

    analysis_ready = QtCore.Signal(str, object, bool)
    analysis_failed = QtCore.Signal(str)
    analysis_busy_changed = QtCore.Signal(bool)
    close_ready = QtCore.Signal()

    # Создаёт контроллеры рабочего пространства и подключает обработчики завершения.
    def __init__(
        self,
        data_dir=None,
        preferences=None,
        parent=None,
        analysis_service=None,
        database_service=None,
    ):
        super().__init__(parent)
        directory = (
            Path(data_dir)
            if data_dir is not None
            else Path(
                QtCore.QStandardPaths.writableLocation(
                    QtCore.QStandardPaths.StandardLocation.AppLocalDataLocation
                )
            )
        )
        self.settings = SettingsController(preferences, self)
        self.history = HistoryController(directory / "history.sqlite3", self)
        self.connection = ConnectionController(database_service, self)
        self.collection = CollectionController(self)
        self.monitoring = MonitoringController(self)
        self.monitoring.finished.connect(self._monitoring_finished)
        self.analysis_service = (
            analysis_service
            if analysis_service is not None
            else AnalysisService(self.connection.service)
        )
        self.analysis_worker = None
        self.closing = False
        self._closed = False
        self.collection.finished.connect(self._collection_finished)

    # Запускает подключение, если рабочее пространство готово к смене базы.
    def connect_database(self, parameters, test_only=False):
        if not self.closing and not self.collection.busy and self.analysis_worker is None:
            self.connection.connect_database(parameters, test_only)

    # Проверяет возможность сбора показателей базы и компьютера.
    def can_collect(self, config, hardware):
        return not self.closing and self.collection.can_start(
            self.connection.parameters, config, hardware
        )

    # Запускает сбор выбранных показателей, если доступны нужные ресурсы.
    def collect(self, config, hardware):
        if self.can_collect(config, hardware):
            self.collection.start(self.connection.parameters, config, hardware)

    # Проверяет возможность сбора конфигурации и метаданных базы.
    def can_collect_database(self, config, metadata):
        return not self.closing and self.collection.can_start(
            self.connection.parameters, config, False, metadata
        )

    # Проверяет область сбора и запускает получение данных PostgreSQL.
    def collect_database(self, config, metadata, scope="database", sql=None):
        if metadata and scope == "query" and (not sql or not sql.strip()):
            self.collection.failed.emit(
                "Введите SQL и выберите запрос курсором или выделением на вкладке SQL."
            )
            return
        if self.can_collect_database(config, metadata):
            self.collection.start(
                self.connection.parameters, config, False, metadata, scope=scope, sql=sql
            )

    # Запускает мониторинг ресурсов, пока приложение не закрывается.
    def start_monitoring(self, options, interval):
        if not self.closing:
            self.monitoring.start(options, interval)

    # Продолжает закрытие приложения после остановки мониторинга.
    def _monitoring_finished(self):
        if self.closing and self.close():
            self.close_ready.emit()

    # Проверяет SQL и подключение, затем запускает анализ в рабочем потоке.
    def analyze(self, sql, context="Запрос", *, analyze=False, timeout_ms=5000):
        if self.closing or self.analysis_worker is not None:
            return
        if not sql.strip():
            self.analysis_failed.emit(
                "Нет запроса для анализа. Поместите курсор в SQL-запрос или выделите текст."
            )
            return
        parameters = self.connection.parameters
        if parameters is None:
            self.analysis_failed.emit("Сначала подключитесь к PostgreSQL через диалог подключения.")
            return
        self.analysis_worker = AnalysisWorker(
            self.analysis_service,
            sql,
            parameters,
            context,
            self,
            analyze=analyze,
            timeout_ms=timeout_ms,
        )
        self.analysis_worker.result_ready.connect(self._analysis_ready)
        self.analysis_worker.failed.connect(self._analysis_failed)
        self.analysis_worker.cancelled.connect(self._analysis_cancelled)
        self.analysis_worker.finished.connect(self._analysis_finished)
        self.analysis_busy_changed.emit(True)
        self.analysis_worker.start()

    # Запрашивает отмену текущего анализа SQL.
    def cancel_analysis(self):
        if self.analysis_worker is not None:
            self.analysis_worker.requestInterruption()

    # Сообщает об отмене анализа, если приложение продолжает работу.
    def _analysis_cancelled(self):
        if not self.closing:
            self.analysis_failed.emit("Анализ отменён. Незавершённые измерения не сохранены.")

    # Сохраняет готовый анализ в историю и передаёт результат интерфейсу.
    def _analysis_ready(self, result):
        if (
            self.closing
            or self.analysis_worker is None
            or self.analysis_worker.isInterruptionRequested()
        ):
            return
        sql = self.analysis_worker.sql
        saved = self.settings.values.save_history and self.history.add(sql, result)
        self.analysis_ready.emit(sql, result, saved)

    # Передаёт ошибку анализа, если приложение продолжает работу.
    def _analysis_failed(self, message):
        if not self.closing:
            self.analysis_failed.emit(message)

    # Освобождает поток анализа и при необходимости продолжает закрытие.
    def _analysis_finished(self):
        self.analysis_worker.deleteLater()
        self.analysis_worker = None
        self.analysis_busy_changed.emit(False)
        if self.closing and self.close():
            self.close_ready.emit()

    # Останавливает фоновые задачи и закрывает соединение и историю после их завершения.
    def close(self):
        if self._closed:
            return True
        self.closing = True
        if self.collection.busy or self.analysis_worker is not None or self.monitoring.busy:
            self.collection.cancel()
            self.monitoring.stop()
            if self.analysis_worker is not None:
                self.analysis_worker.requestInterruption()
            return False
        self.connection.close()
        self.history.close()
        self._closed = True
        return True

    # Продолжает закрытие приложения после завершения сбора данных.
    def _collection_finished(self, interrupted):
        if self.closing and self.close():
            self.close_ready.emit()
