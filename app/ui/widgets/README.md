# Виджеты

[Интерфейс](../README.md) · [Представление отчёта](../../reporters/analysis_presentation.py)

| Модуль | Компоненты и назначение |
| --- | --- |
| [sql_editor.py](sql_editor.py) | SqlEditor и LineNumbers, текст, курсор, автодополнение и номера строк |
| [sql_highlighter.py](sql_highlighter.py) | SqlHighlighter, подсветка SQL с учётом строк и комментариев |
| [analysis_report.py](analysis_report.py) | AnalysisReportView, ReportSection и ReportSql, секции и метрики диагностики |
| [database_panel.py](database_panel.py) | Опции сбора, отчёт и поиск по структуре базы |
| [database_report.py](database_report.py) | Представление настроек, статистики и ошибок сбора |
| [database_structure.py](database_structure.py) | Карточки объектов и фильтрация столбцов |
| [relation_report.py](relation_report.py) | Подробности объекта, индексы, ограничения и статистика |
| [history_panel.py](history_panel.py) | Поиск, выбор, открытие и удаление записей истории |
| [resource_panel.py](resource_panel.py) | ResourcePanel и LiveChart, настройки мониторинга, графики и журнал |
| [toggle_switch.py](toggle_switch.py) | Переключатель с собственной отрисовкой |
| [icons.py](icons.py) | Рисование значков с учётом плотности пикселей |

SqlEditor использует `app/sql_context.py` для границ выражений и преобразования
позиций UTF-16 Qt. `sql_for_analysis` выбирает выделение или запрос под курсором.
Обработка клавиатуры и мыши также управляет подсказками и подсветкой наведения.

AnalysisReportView хранит текстовое представление и строит секции отчёта.
ReportSection управляет раскрытием, пояснениями и вложенными проверками.
DatabaseReportView и DatabaseStructureView используют общие компоненты.
Столбцы и подробности карточек создаются при раскрытии из уже собранных данных.

ResourcePanel отображает снимки ОС. LiveChart рисует линии средствами Qt,
хранит ограниченную серию точек и обновляет шкалы. Получение измерений
выполняет MonitoringWorker. HistoryPanel отправляет сигналы действий,
чтение и запись SQLite выполняет контроллер истории.
