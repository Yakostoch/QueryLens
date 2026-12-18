# Фоновые задачи

[Исходники](../README.md) · [Контроллеры](../controllers/README.md)

Workers наследуют QThread и вызывают сервисы вне интерфейсного потока.
Результат и ошибки передаются сигналами. Работа с виджетами остаётся в UI.

| Модуль | Задача и сигналы |
| --- | --- |
| [analysis_worker.py](analysis_worker.py) | AnalysisWorker вызывает AnalysisService, сигналы result_ready, failed и cancelled |
| [collection_worker.py](collection_worker.py) | CollectionWorker собирает отчёт, сигналы report_ready и failed |
| [monitoring_worker.py](monitoring_worker.py) | MonitoringWorker выдаёт снимки, сигналы sample_ready и failed |

Рабочие потоки копируют параметры запуска. AnalysisWorker дополнительно
использует AnalysisCancellation, а requestInterruption отправляет отмену
диагностическому соединению. Ошибки PostgreSQL преобразуются в сообщения
о синтаксисе, объектах, правах, подключении, блокировках или тайм-ауте.

CollectionWorker передаёт проверку прерывания в сервис сбора. MonitoringWorker
вызывает генератор снимков до остановки. Стандартный сигнал QThread.finished
позволяет контроллеру освободить worker и обновить состояние занятости.
