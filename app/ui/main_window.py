from PySide6 import QtCore, QtGui, QtWidgets

from app.controllers.workspace_controller import WorkspaceController
from app.database.query_executor import MAX_SQL_TIMEOUT_MS
from app.reporters.analysis_presentation import present_report
from app.services.dataset_service import DatasetError, make_record, write_records
from app.ui.dialog.connection_dialog import ConnectionDialog
from app.ui.dialog.settings_dialog import SettingsDialog
from app.ui.theme import apply_theme
from app.ui.widgets.analysis_report import AnalysisReportView
from app.ui.widgets.database_panel import DatabasePanel
from app.ui.widgets.history_panel import HistoryPanel
from app.ui.widgets.icons import make_icon
from app.ui.widgets.resource_panel import ResourcePanel
from app.ui.widgets.sql_editor import SqlEditor


class MainWindow(QtWidgets.QMainWindow):
    # Создаёт рабочее окно, страницы приложения и связи с контроллерами.
    def __init__(self, data_dir=None, preferences=None, controller=None):
        super().__init__()
        self.setWindowTitle("QueryLens — SQL Workspace")
        self.resize(1320, 800)
        self.setMinimumSize(960, 600)
        self.controller = (
            controller
            if controller is not None
            else WorkspaceController(data_dir, preferences, self)
        )
        self._result_sql = None
        self._analysis_report = None

        central = QtWidgets.QWidget()
        self.setCentralWidget(central)
        layout = QtWidgets.QVBoxLayout(central)
        layout.setContentsMargins(24, 20, 24, 16)
        layout.setSpacing(18)
        header = QtWidgets.QHBoxLayout()
        brand = QtWidgets.QLabel("QueryLens")
        brand.setObjectName("brand")
        header.addWidget(brand)
        self.tagline = QtWidgets.QLabel("Рабочее пространство SQL")
        self.tagline.setObjectName("muted")
        header.addWidget(self.tagline)
        header.addStretch()
        navigation = QtWidgets.QFrame()
        navigation.setObjectName("navigation")
        nav_layout = QtWidgets.QHBoxLayout(navigation)
        nav_layout.setContentsMargins(4, 4, 4, 4)
        nav_layout.setSpacing(4)
        self.nav_group = QtWidgets.QButtonGroup(self)
        self.nav_buttons = {}
        for index, (name, icon) in enumerate(
            (("SQL", "sql"), ("Анализ БД", "database"), ("Ресурсы", "chart"))
        ):
            button = QtWidgets.QPushButton(name)
            button.setIcon(make_icon(icon))
            button.setIconSize(QtCore.QSize(20, 20))
            button.setObjectName("navButton")
            button.setCheckable(True)
            button.setCursor(QtCore.Qt.CursorShape.PointingHandCursor)
            button.setAccessibleName(name)
            self.nav_group.addButton(button, index)
            self.nav_buttons[name] = button
            nav_layout.addWidget(button)
        self.nav_group.idClicked.connect(self.navigate)
        self.nav_buttons["SQL"].setChecked(True)
        header.addWidget(navigation)
        header.addStretch()
        self.settings_button = QtWidgets.QPushButton("Настройки")
        self.settings_button.setIcon(make_icon("settings"))
        self.settings_button.clicked.connect(self.open_settings)
        header.addWidget(self.settings_button)
        layout.addLayout(header)

        connection_bar = QtWidgets.QFrame()
        connection_bar.setObjectName("connectionBar")
        connection_layout = QtWidgets.QHBoxLayout(connection_bar)
        connection_layout.setContentsMargins(16, 10, 16, 10)
        connection_layout.setSpacing(12)
        db_icon = QtWidgets.QLabel()
        db_icon.setPixmap(make_icon("database").pixmap(22, 22))
        connection_layout.addWidget(db_icon)
        self.connection_label = QtWidgets.QLabel("СУБД не подключена")
        connection_layout.addWidget(self.connection_label)
        self.connection_state = QtWidgets.QLabel("●  Нет подключения")
        self.connection_state.setObjectName("connectionState")
        self.connection_state.setProperty("connected", False)
        connection_layout.addWidget(self.connection_state)
        connection_layout.addStretch()
        connection_details = QtWidgets.QLabel("Версия: —   |   Схема: —")
        connection_details.setObjectName("muted")
        connection_layout.addWidget(connection_details)
        self.connect_button = QtWidgets.QPushButton("Подключить")
        self.connect_button.clicked.connect(self.open_connection)
        connection_layout.addWidget(self.connect_button)
        layout.addWidget(connection_bar)

        self.history_panel = HistoryPanel()
        self.history_panel.search.textChanged.connect(self.refresh_history)
        self.history_panel.restore_requested.connect(self.restore_query)
        self.history_panel.delete_requested.connect(self.delete_query)
        self.editor = SqlEditor()
        self.editor.setAccessibleName("Редактор SQL")
        self.output = AnalysisReportView()
        self.output.setAccessibleName("Результат анализа")
        self.output.setPlaceholderText(
            "Результаты появятся здесь\n\nВведите запрос слева и нажмите «Анализировать»."
        )

        self.result_tabs = QtWidgets.QTabWidget()
        self.result_tabs.setAccessibleName("Разделы результата анализа")
        self.result_tabs.setUsesScrollButtons(True)
        self.detail_output = AnalysisReportView()
        self.json_output = QtWidgets.QPlainTextEdit()
        self.candidate_output = QtWidgets.QPlainTextEdit()
        self.result_tabs.addTab(self.output, "Кратко")
        self.result_tabs.addTab(self.detail_output, "Подробности")
        for widget, label in (
            (self.json_output, "JSON"),
            (self.candidate_output, "Вариант SQL"),
        ):
            widget.setReadOnly(True)
            widget.setAccessibleName(label)
            self.result_tabs.addTab(widget, label)
        self.result_tabs.setTabVisible(2, False)
        self.result_tabs.setTabVisible(3, False)

        editor_card, editor_layout = self.make_card("SQL-редактор", "Запрос", self.editor)
        execution_options = QtWidgets.QHBoxLayout()
        self.measure_checkbox = QtWidgets.QCheckBox("Измерить (ANALYZE)")
        self.measure_checkbox.setToolTip(
            "Выполняет SELECT для измерения; обычный EXPLAIN только строит план"
        )
        self.analysis_clock = QtCore.QElapsedTimer()
        self.analysis_timer = QtCore.QTimer(self)
        self.analysis_timer.setInterval(100)
        self.analysis_timer.timeout.connect(self.update_analysis_elapsed)
        self.analysis_elapsed = QtWidgets.QLabel("00:00.0")
        self.analysis_elapsed.setObjectName("analysisElapsed")
        self.analysis_elapsed.setAccessibleName("Время обработки EXPLAIN ANALYZE")
        self.analysis_elapsed.setToolTip("Время обработки EXPLAIN ANALYZE в QueryLens")
        self.analysis_elapsed.hide()
        execution_options.addWidget(self.measure_checkbox)
        execution_options.addStretch()
        execution_options.addWidget(self.analysis_elapsed)
        editor_layout.addLayout(execution_options)

        timeout_options = QtWidgets.QWidget()
        timeout_layout = QtWidgets.QHBoxLayout(timeout_options)
        timeout_layout.setContentsMargins(0, 0, 0, 0)
        timeout_label = QtWidgets.QLabel("Тайм-аут SQL")
        timeout_label.setObjectName("muted")
        timeout_layout.addWidget(timeout_label)
        self.timeout_button = QtWidgets.QPushButton()
        self.timeout_button.setObjectName("sqlTimeout")
        self.timeout_button.setAccessibleName("Тайм-аут SQL")
        self.timeout_button.setToolTip("Сколько PostgreSQL может выполнять один запрос")
        self.set_sql_timeout(5)
        timeout_menu = QtWidgets.QMenu(self.timeout_button)
        timeout_menu.setObjectName("sqlTimeoutMenu")
        for seconds in (5, 15, 30, 60, 120, 300, 600, 1800):
            action = timeout_menu.addAction(self.sql_timeout_text(seconds))
            action.triggered.connect(
                lambda checked=False, value=seconds: self.set_sql_timeout(value)
            )
        timeout_menu.addSeparator()
        timeout_menu.addAction("Своё значение…", self.choose_sql_timeout)
        self.timeout_button.setMenu(timeout_menu)
        timeout_layout.addWidget(self.timeout_button, 1)
        timeout_options.hide()
        self.measure_checkbox.toggled.connect(timeout_options.setVisible)
        editor_layout.addWidget(timeout_options)
        editor_footer = QtWidgets.QHBoxLayout()
        self.position_label = QtWidgets.QLabel()
        self.position_label.setObjectName("muted")
        editor_footer.addWidget(self.position_label)
        editor_footer.addStretch()
        self.analyze_button = QtWidgets.QPushButton("Анализировать")
        self.analyze_button.setObjectName("primary")
        self.analyze_button.setToolTip(
            "Ctrl+Enter — анализировать выделение или запрос под курсором"
        )
        self.analyze_button.clicked.connect(self.analyze)
        self.cancel_analysis_button = QtWidgets.QPushButton("Отменить")
        self.cancel_analysis_button.setVisible(False)
        self.cancel_analysis_button.clicked.connect(self.controller.cancel_analysis)
        editor_footer.addWidget(self.cancel_analysis_button)
        editor_footer.addWidget(self.analyze_button)
        editor_layout.addLayout(editor_footer)
        output_card, output_layout = self.make_card("Результат анализа", "Вывод", self.result_tabs)
        output_hint = QtWidgets.QLabel("Доказательства и полный отчёт — в «Подробностях»")
        output_hint.setObjectName("muted")
        output_hint.setWordWrap(True)
        output_footer = QtWidgets.QHBoxLayout()
        output_footer.addWidget(output_hint, 1)
        self.export_case_button = QtWidgets.QPushButton("В датасет")
        self.export_case_button.setEnabled(False)
        self.export_case_button.setToolTip(
            "Сохранить SQL, план и контекст в локальный JSONL для ручной разметки"
        )
        self.export_case_button.clicked.connect(self.export_dataset_case)
        output_footer.addWidget(self.export_case_button)
        output_layout.addLayout(output_footer)

        self.splitter = QtWidgets.QSplitter(QtCore.Qt.Orientation.Horizontal)
        self.splitter.setHandleWidth(12)
        self.splitter.setChildrenCollapsible(False)
        self.splitter.addWidget(self.history_panel)
        self.splitter.addWidget(editor_card)
        self.splitter.addWidget(output_card)
        self.splitter.setStretchFactor(0, 0)
        self.splitter.setStretchFactor(1, 3)
        self.splitter.setStretchFactor(2, 2)
        self.splitter.setSizes([220, 420, 620])
        self.pages = QtWidgets.QStackedWidget()
        self.pages.addWidget(self.splitter)
        self.database_panel = DatabasePanel()
        self.pages.addWidget(self.scroll_page(self.database_panel))
        self.resource_panel = ResourcePanel()
        self.pages.addWidget(self.scroll_page(self.resource_panel))
        self.database_panel.run_button.clicked.connect(self.start_collection)
        self.database_panel.cancel_button.clicked.connect(self.cancel_collection)
        self.database_panel.options_changed.connect(self.refresh_collection_button)
        self.resource_panel.start_button.clicked.connect(self.start_monitoring)
        self.resource_panel.stop_button.clicked.connect(self.stop_monitoring)
        self.controller.monitoring.sample_ready.connect(self.resource_panel.show_sample)
        self.controller.monitoring.failed.connect(self.resource_panel.show_error)
        self.controller.monitoring.busy_changed.connect(self.resource_panel.set_busy)
        self.refresh_collection_button()
        layout.addWidget(self.pages, 1)

        self.status = QtWidgets.QLabel("Готово к работе · Ctrl+Enter — анализировать")
        self.status.setObjectName("status")
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        self.shortcut = QtGui.QShortcut(QtGui.QKeySequence("Ctrl+Return"), self)
        self.shortcut.activated.connect(self.analyze)
        self.editor.context_changed.connect(self.update_position)
        self.editor.textChanged.connect(self.mark_output_stale)
        self.editor.font_size_changed.connect(self.save_editor_font_size)
        self.controller.history.entries_changed.connect(self.history_panel.set_entries)
        self.controller.history.failed.connect(self.show_storage_error)
        self.controller.settings.changed.connect(self.apply_preferences)
        self.controller.settings.failed.connect(self.show_settings_error)
        self.controller.connection.connected.connect(self.show_connected)
        self.controller.analysis_ready.connect(self.show_analysis)
        self.controller.analysis_failed.connect(self.show_analysis_error)
        self.controller.analysis_busy_changed.connect(self.show_analysis_busy)
        self.controller.collection.started.connect(self.collection_started)
        self.controller.collection.report_ready.connect(self.collection_ready)
        self.controller.collection.failed.connect(self.show_collection_error)
        self.controller.collection.finished.connect(self.collection_finished)
        self.controller.close_ready.connect(self.close)
        self.apply_preferences()
        self.refresh_history()
        self.update_position()
        self.editor.setFocus()
        if self.controller.history.initial_error:
            self.status.setText("История недоступна. Можно продолжить работу без сохранения.")
            self.status.setToolTip(self.controller.history.initial_error)

    # Переключает страницу и обновляет состояние навигации и строки статуса.
    def navigate(self, index):
        self.pages.setCurrentIndex(index)
        self.nav_group.button(index).setChecked(True)
        self.status.setVisible(index == 0)
        if index == 0:
            self.editor.setFocus()

    # Открывает диалог подключения и связывает его с контроллером базы.
    def open_connection(self):
        if (
            self.controller.collection.busy
            or self.controller.closing
            or self.controller.analysis_worker is not None
        ):
            return
        dialog = ConnectionDialog(self)
        dialog.connection_requested.connect(self.controller.connect_database)
        connection = self.controller.connection
        bindings = (
            (connection.busy_changed, dialog.set_busy),
            (connection.failed, dialog.show_error),
            (connection.tested, dialog.show_test_success),
            (connection.connected, dialog.show_connected),
        )
        for signal, slot in bindings:
            signal.connect(slot)
        dialog.exec()
        for signal, slot in bindings:
            signal.disconnect(slot)
        dialog.deleteLater()

    # Отображает новое подключение и обновляет доступные действия.
    def show_connected(self, database):
        self.clear_analysis_result()
        self.connection_label.setText(f"PostgreSQL: {database}")
        self.connection_state.setText("●  Подключено")
        self.connection_state.setProperty("connected", True)
        self.connection_state.style().unpolish(self.connection_state)
        self.connection_state.style().polish(self.connection_state)
        self.connection_state.update()
        self.connect_button.setText("Переподключиться")
        self.status.setText("Подключение к PostgreSQL установлено")
        self.database_panel.clear_report()
        self.refresh_collection_button()

    # Обновляет доступность сбора с учётом подключения и выбранных источников.
    def refresh_collection_button(self):
        config = self.database_panel.config_option.isChecked()
        metadata = self.database_panel.metadata_option.isChecked()
        self.database_panel.run_button.setEnabled(
            self.controller.can_collect_database(config, metadata)
        )

    # Передаёт выбранные источники и текущий SQL контроллеру сбора.
    def start_collection(self):
        self.controller.collect_database(
            self.database_panel.config_option.isChecked(),
            self.database_panel.metadata_option.isChecked(),
            self.database_panel.metadata_scope.currentData(),
            self.editor.sql_for_analysis(),
        )

    # Запускает мониторинг выбранных ресурсов с заданным интервалом.
    def start_monitoring(self):
        self.controller.start_monitoring(
            self.resource_panel.selected_options(), self.resource_panel.interval.currentData()
        )

    # Запрашивает остановку мониторинга и обновляет состояние панели.
    def stop_monitoring(self):
        self.controller.monitoring.stop()
        self.resource_panel.show_stopping()

    # Подготавливает панель базы к отображению нового сбора данных.
    def collection_started(self):
        self.database_panel.clear_report()
        self.database_panel.hint.setText("Собираю выбранные данные PostgreSQL…")
        self.database_panel.cancel_button.show()
        self.database_panel.options_widget.setEnabled(False)
        self.refresh_collection_button()

    # Запрашивает отмену сбора и обновляет его статус.
    def cancel_collection(self):
        if self.controller.collection.busy:
            self.controller.collection.cancel()
            self.database_panel.hint.setText(
                "Отмена… Текущий запрос к каталогам ограничен таймаутом."
            )

    # Показывает полученные данные и наличие ошибок отдельных сборщиков.
    def collection_ready(self, report):
        if self.controller.closing:
            return
        self.database_panel.show_report(report)
        self.database_panel.hint.setText(
            "Сбор завершён с ошибками отдельных модулей."
            if report["errors"]
            else "Сбор завершён. Ниже — факты, а не диагноз конкретного SQL."
        )

    # Отображает ошибку сбора показателей базы данных.
    def show_collection_error(self, error_type):
        self.database_panel.hint.setText(f"Не удалось собрать показатели: {error_type}")

    # Восстанавливает элементы управления после завершения или отмены сбора.
    def collection_finished(self, interrupted):
        self.database_panel.cancel_button.hide()
        self.database_panel.options_widget.setEnabled(True)
        self.refresh_collection_button()
        if interrupted:
            self.database_panel.hint.setText("Сбор отменён. Можно запустить заново.")

    # Обновляет видимость поясняющего текста при изменении размера окна.
    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, "tagline"):
            self.tagline.setVisible(event.size().width() >= 1250)

    # Помещает виджет страницы в прокручиваемую область.
    @staticmethod
    def scroll_page(widget):
        scroll = QtWidgets.QScrollArea()
        scroll.setObjectName("pageScroll")
        scroll.setFrameShape(QtWidgets.QFrame.Shape.NoFrame)
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setWidget(widget)
        return scroll

    # Создаёт карточку с заголовком, меткой и содержимым.
    @staticmethod
    def make_card(title, badge_text, widget):
        card = QtWidgets.QFrame()
        card.setObjectName("card")
        card.setMinimumWidth(260)
        layout = QtWidgets.QVBoxLayout(card)
        layout.setContentsMargins(16, 18, 16, 16)
        layout.setSpacing(14)
        header = QtWidgets.QHBoxLayout()
        label = QtWidgets.QLabel(title)
        label.setObjectName("section")
        header.addWidget(label)
        header.addStretch()
        badge = QtWidgets.QLabel(badge_text)
        badge.setObjectName("muted")
        header.addWidget(badge)
        layout.addLayout(header)
        layout.addWidget(widget, 1)
        return card, layout

    # Показывает текущий запрос, строку и столбец курсора редактора.
    def update_position(self):
        cursor = self.editor.textCursor()
        self.position_label.setText(
            f"{self.editor.context_label()} · Стр. {cursor.blockNumber() + 1}"
        )
        self.position_label.setToolTip(
            f"Столбец {cursor.positionInBlock() + 1} · Tab — дополнить слово"
        )

    # Отмечает результат как устаревший после изменения SQL.
    def mark_output_stale(self):
        if self.output.toPlainText() and self.editor.toPlainText() != self._result_sql:
            self.clear_analysis_result()
            self.status.setText("Запрос изменён · Запустите анализ заново")

    # Форматирует тайм-аут SQL в секундах или целых минутах.
    @staticmethod
    def sql_timeout_text(seconds):
        if seconds % 60 == 0:
            return f"{seconds // 60} мин"
        return f"{seconds} с"

    # Сохраняет тайм-аут SQL и обновляет подпись кнопки.
    def set_sql_timeout(self, seconds):
        self._sql_timeout_seconds = seconds
        self.timeout_button.setText(self.sql_timeout_text(seconds))

    # Открывает диалог выбора времени выполнения SQL.
    def choose_sql_timeout(self):
        seconds, accepted = QtWidgets.QInputDialog.getInt(
            self,
            "Тайм-аут SQL",
            "Время выполнения в секундах",
            self._sql_timeout_seconds,
            1,
            MAX_SQL_TIMEOUT_MS // 1000,
        )
        if accepted:
            self.set_sql_timeout(seconds)

    # Получает SQL редактора и запускает анализ с выбранным режимом измерения.
    def analyze(self):
        if self.pages.currentIndex() != 0 or self.controller.analysis_worker is not None:
            return
        sql = self.editor.sql_for_analysis()
        measured = self.measure_checkbox.isChecked()
        if measured and sql.strip() and self.controller.connection.parameters is not None:
            answer = QtWidgets.QMessageBox.question(
                self,
                "Выполнить SELECT для измерения?",
                "EXPLAIN ANALYZE выполнит выбранный SELECT и создаст нагрузку. "
                "Транзакция будет только для чтения, с выбранным лимитом времени. "
                "Функции могут иметь эффекты вне БД; запускайте известный вам запрос. Продолжить?",
                QtWidgets.QMessageBox.StandardButton.Yes
                | QtWidgets.QMessageBox.StandardButton.Cancel,
                QtWidgets.QMessageBox.StandardButton.Cancel,
            )
            if answer != QtWidgets.QMessageBox.StandardButton.Yes:
                return
        self._result_sql = self.editor.toPlainText()
        self.controller.analyze(
            sql,
            self.editor.context_label(),
            analyze=measured,
            timeout_ms=self._sql_timeout_seconds * 1000,
        )

    # Обновляет отображение времени, прошедшего с начала анализа.
    def update_analysis_elapsed(self):
        seconds, deciseconds = divmod(self.analysis_clock.elapsed() // 100, 10)
        minutes, seconds = divmod(seconds, 60)
        hours, minutes = divmod(minutes, 60)
        prefix = f"{hours:02d}:" if hours else ""
        self.analysis_elapsed.setText(f"{prefix}{minutes:02d}:{seconds:02d}.{deciseconds}")

    # Переключает доступность элементов управления и таймер анализа.
    def show_analysis_busy(self, busy):
        self.analyze_button.setEnabled(not busy)
        self.history_panel.setEnabled(not busy)
        self.analyze_button.setText("Анализ…" if busy else "Анализировать")
        self.connect_button.setEnabled(not busy)
        self.measure_checkbox.setEnabled(not busy)
        self.timeout_button.setEnabled(not busy)
        self.cancel_analysis_button.setVisible(busy)
        if busy:
            measured = self.measure_checkbox.isChecked()
            if measured:
                self.analysis_clock.start()
                self.update_analysis_elapsed()
                self.analysis_timer.start()
            self.analysis_elapsed.setVisible(measured)
            self.clear_analysis_result()
            self.status.setText(
                "Измеряю выполнение SELECT…" if measured else "Получаю план PostgreSQL…"
            )
        elif self.analysis_timer.isActive():
            self.analysis_timer.stop()
            self.update_analysis_elapsed()

    # Очищает представления анализа и отключает экспорт примера.
    def clear_analysis_result(self):
        self.status.setToolTip("")
        self._analysis_report = None
        self.export_case_button.setEnabled(False)
        for widget in (self.output, self.detail_output, self.json_output, self.candidate_output):
            widget.clear()
        self.result_tabs.setCurrentIndex(0)
        self.result_tabs.setTabVisible(2, False)
        self.result_tabs.setTabVisible(3, False)

    # Заполняет краткое, подробное и JSON-представления результата анализа.
    def display_analysis_result(self, report):
        self.status.setToolTip("")
        presentation = present_report(report)
        if presentation["payload"] is not None:
            payload = presentation["payload"]
            self.output.show_brief(presentation, payload)
            self.detail_output.show_details(presentation, payload)
        else:
            self.output.setPlainText(presentation["brief"])
            self.detail_output.setPlainText(presentation["details"])
        self.json_output.setPlainText(presentation["raw"])
        self.candidate_output.setPlainText(presentation["candidates"])
        self.result_tabs.setTabVisible(2, bool(presentation["raw"]))
        self.result_tabs.setTabVisible(3, bool(presentation["candidates"]))
        self.result_tabs.setCurrentIndex(0)
        self._analysis_report = presentation["payload"]
        self.export_case_button.setEnabled(self._analysis_report is not None)

    # Сохраняет текущий результат анализа как пример для ручной разметки.
    def export_dataset_case(self):
        if self._analysis_report is None:
            return
        try:
            record = make_record(self._analysis_report)
        except (DatasetError, ValueError, TypeError):
            self.status.setText(
                "Этот отчёт не удалось подготовить для датасета. Выполните анализ заново."
            )
            return
        path, _ = QtWidgets.QFileDialog.getSaveFileName(
            self,
            "Сохранить SQL и план для ручной разметки",
            "querylens_case.jsonl",
            "JSONL (*.jsonl)",
        )
        if not path:
            return
        try:
            write_records(path, [record], overwrite=True)
        except (OSError, ValueError, TypeError):
            self.status.setText("Не удалось сохранить пример. Проверьте путь и доступ к файлу.")
            return
        self.status.setText("Пример сохранён для ручной разметки. Для обучения он пока не одобрен.")

    # Очищает прошлый результат и показывает ошибку анализа.
    def show_analysis_error(self, message):
        self.clear_analysis_result()
        self.output.setPlainText(message)
        self.status.setText(message)
        self.status.setToolTip(message)
        self.editor.setFocus()

    # Отображает готовый анализ и состояние его сохранения в истории.
    def show_analysis(self, sql, result, saved):
        if self.editor.toPlainText() != self._result_sql:
            self.status.setText("Анализ завершён для прежнего текста · Запустите анализ заново")
            return
        self.display_analysis_result(result)
        if saved:
            if sql.strip() == self.editor.toPlainText().strip():
                self.editor.document().setModified(False)
            self.status.setText("План получен · Запрос сохранён в истории")
        else:
            self.status.setText("План получен · Запрос не сохранён в истории")
        if self.controller.settings.values.save_history and self.controller.history.last_error:
            self.show_storage_error(self.controller.history.last_error)

    # Обновляет историю с учётом текста поиска.
    def refresh_history(self, *_):
        self.controller.history.search(self.history_panel.search.text())

    # Восстанавливает запрос и результат из истории после проверки изменений редактора.
    def restore_query(self, entry):
        if self.controller.analysis_worker is not None:
            self.status.setText(
                "Дождитесь завершения анализа или отмените его перед открытием истории"
            )
            return
        if self.editor.document().isModified() and self.editor.toPlainText().strip():
            answer = QtWidgets.QMessageBox.question(
                self,
                "Открыть запрос",
                "Заменить текущий текст запросом из истории?",
                QtWidgets.QMessageBox.StandardButton.Yes | QtWidgets.QMessageBox.StandardButton.No,
                QtWidgets.QMessageBox.StandardButton.No,
            )
            if answer != QtWidgets.QMessageBox.StandardButton.Yes:
                return
        self.editor.setPlainText(entry["sql"])
        self._result_sql = entry["sql"]
        self.display_analysis_result(entry["result"])
        self.editor.document().setModified(False)
        self.status.setText("Открыт запрос из истории · Показан сохранённый результат")

    # Удаляет выбранный запрос из истории и сообщает об успехе.
    def delete_query(self, query_id):
        if self.controller.history.delete(query_id):
            self.status.setText("Запись удалена из истории")

    # Отображает ошибку доступа к истории в строке статуса.
    def show_storage_error(self, error):
        self.status.setText("Не удалось обновить историю. Текст запроса остался в редакторе.")
        self.status.setToolTip(str(error))

    # Открывает настройки и сохраняет принятые пользователем значения.
    def open_settings(self):
        dialog = SettingsDialog(self.controller.settings.values, self)
        if dialog.exec() == QtWidgets.QDialog.DialogCode.Accepted:
            self.controller.settings.save(
                dialog.theme.currentData(), dialog.font_size.value(), dialog.history.isChecked()
            )
        dialog.deleteLater()

    # Обновляет шрифты результатов и сохраняет размер шрифта редактора.
    def save_editor_font_size(self, size):
        self.update_result_fonts()
        self.controller.settings.set_font_size(size)

    # Согласует размеры шрифтов представлений результата с редактором.
    def update_result_fonts(self):
        brief_font = QtGui.QFont(QtWidgets.QApplication.font())
        brief_font.setPointSize(max(13, self.editor.font().pointSize()))
        brief_font.setWeight(QtGui.QFont.Weight.DemiBold)
        self.output.setFont(brief_font)
        self.detail_output.setFont(brief_font)
        for widget in (self.json_output, self.candidate_output):
            widget.setFont(self.editor.font())

    # Показывает предупреждение об ошибке сохранения настроек.
    def show_settings_error(self, message):
        QtWidgets.QMessageBox.warning(self, "Настройки", message)

    # Применяет выбранную тему и размеры шрифтов к интерфейсу.
    def apply_preferences(self, values=None):
        values = values if values is not None else self.controller.settings.values
        apply_theme(QtWidgets.QApplication.instance(), values.theme)
        self.editor.set_font_size(values.font_size)
        self.update_result_fonts()
        self.editor.refresh_theme(values.theme)

    # Закрывает окно после остановки фоновых задач и освобождения ресурсов.
    def closeEvent(self, event):
        if not self.controller.close():
            self.database_panel.hint.setText("Отмена… Ожидаю завершения фоновых задач.")
            event.ignore()
            return
        super().closeEvent(event)
