# Сервисы

[Исходники](../README.md) · [Архитектура](../../docs/architecture.md) · [Форматы](../../docs/data_formats.md)

Сервисы выполняют операции приложения с данными и соединениями. Контроллеры
и рабочие потоки вызывают их без передачи виджетов. Оформление результатов
вынесено в [reporters](../reporters/README.md).

| Модуль | Ответственность |
| --- | --- |
| [analysis_service.py](analysis_service.py) | Основной анализ SQL, плана и контекста с возвратом AnalysisResult |
| [analysis_context.py](analysis_context.py) | Метаданные и конфигурация для анализа |
| [analysis_execution.py](analysis_execution.py) | Событие отмены, привязка соединения и прерывание запроса |
| [analysis_presentation.py](analysis_presentation.py) | Совместимые импорты из reporters/analysis_presentation |
| [collection_service.py](collection_service.py) | Независимый сбор источников и отчёт для панели БД |
| [database_service.py](database_service.py) | Нормализация параметров и создание соединения |
| [query_structure.py](query_structure.py) | Разрешение источников и используемых полей через SQLGlot и каталог БД |
| [report_formatter.py](report_formatter.py) | Совместимые импорты из reporters/collection |
| [monitoring_service.py](monitoring_service.py) | Последовательная выдача снимков выбранных ресурсов |
| [dataset_service.py](dataset_service.py) | Импорт, экспорт, отпечатки SQL, проверка разметки и разделение наборов |
| [evaluation_service.py](evaluation_service.py) | Предсказания правил и сравнение с ручной разметкой |
| [query_comparison.py](query_comparison.py) | Чередующиеся замеры двух SELECT и медианы времени |
| [experiment_service.py](experiment_service.py) | Проверка результатов запросов перед сравнением времени |
| [validation_report.py](validation_report.py) | Сводка прохождения SQL-сценариев и групп правил |

Основная точка входа `AnalysisService.analyze(sql, parameters, ...)`
возвращает `AnalysisResult` с полями `payload` и `context`. `consumer_context`
принимает требования к полям и COUNT, `analyze` включает измерения,
`cancellation` позволяет запросить отмену. Вызов открывает соединение,
поэтому при работе из интерфейса выполняется в AnalysisWorker.

`collect_features` возвращает до пяти независимых источников, `collect_report`
используется для отображения сбора в UI. У этих результатов разные структуры.
`monitor_resources` — генератор снимков до запроса отмены.

`compare_queries` сравнивает время без проверки равенства результатов.
`run_experiment` сначала проверяет поля и мультимножества строк на снимке,
после совпадения выполняет замеры. Оба пути действительно выполняют SELECT.
`dataset_service` и `evaluation_service` работают с сохранёнными примерами
без нового SQL-выполнения. Примеры вызова доступны в [scripts](../../scripts/README.md).
