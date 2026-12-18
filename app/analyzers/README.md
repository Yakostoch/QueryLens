# Анализаторы

[Исходники](../README.md) · [Правила для пользователя](../../docs/user_guide.md)

Модули анализируют уже полученные SQL, планы и метаданные. Они не открывают
соединение и не управляют интерфейсом. Основной вызов выполняет `AnalysisService`.

Подпапка [rules/](rules/README.md) содержит конкретные проверки AP01–AP15.
Общий слой готовит структуру SQL, источники и связи с планом. Правила получают
один AnalysisContext, возвращают Finding и используют общее дерево только
для чтения. Кандидаты SQL строятся на копиях дерева.

| Модуль | Ответственность |
| --- | --- |
| [sql_parser.py](sql_parser.py) | Проверка допустимого SELECT и разбор SQL PostgreSQL |
| [sql_structure.py](sql_structure.py) | Обход выражений, области SELECT, скобки и шаблоны LIKE |
| [sql_features.py](sql_features.py) | Извлечение синтаксических признаков из готового дерева |
| [expression_matching.py](expression_matching.py) | Сравнение выражений с учётом полей и псевдонимов |
| [source_binding.py](source_binding.py) | Разрешение таблиц, столбцов, NULL и уникальности |
| [plan_binding.py](plan_binding.py) | Обход плана, метрики и сопоставление условий |
| [index_binding.py](index_binding.py) | Метаданные индексов и соответствие выражениям |
| [context.py](context.py) | ParsedQuery, SelectScope и общий AnalysisContext |
| [findings.py](findings.py) | Finding и создание диагностических записей |
| [registry.py](registry.py) | Обработчики правил, идентификаторы и необходимые данные |
| [runner.py](runner.py) | Запуск правил, отмена и стабильный порядок результатов |
| [limitations.py](limitations.py) | Ограничения групп в сохранённом формате диагностики |
| [source_graph.py](source_graph.py) | Связи источников SELECT и независимые группы для AP12 |
| [plan_features.py](plan_features.py) | Проверка JSON-плана, извлечение узлов, путей и метрик |
| [diagnostic_router.py](diagnostic_router.py) | Предварительный выбор проверок через единый реестр |
| [access_analysis.py](access_analysis.py) | Совместимый вход группы AP02/AP03 |
| [volume_analysis.py](volume_analysis.py) | Совместимый вход группы AP01/AP08/AP11 |
| [predicate_analysis.py](predicate_analysis.py) | Совместимый вход группы AP04/AP05 |
| [operation_analysis.py](operation_analysis.py) | Совместимый вход группы операций |
| [runtime_analysis.py](runtime_analysis.py) | Фактические строки, циклы, буферы и признаки дисковых операций |
| [diagnostic_tree.py](diagnostic_tree.py) | Состояния правил, доказательства, приоритеты и дерево диагностики |

Типичный путь проходит через `prepare_query`, `extract_plan_features`,
`AnalysisContext`, `run_analysis` и `build_diagnostic_tree`. `parse_query` отклоняет
несколько команд, изменение данных, SELECT INTO и блокировку строк.

Правила сохраняют SQL-выражение, область SELECT и ссылки на подтверждающие
данные. Неоднозначные сопоставления оставляют явную неопределённость. AP10
требует контекста операции приложения, одного SQL для подтверждения N+1 мало.

При изменении правила проверьте маршрутизацию, дерево, представление отчёта
и тесты соответствующей группы. Новый статус также учитывается в
`reporters/analysis_presentation.py` и оценке размеченных примеров.

Исходный SQL разбирается один раз для всех правил. Сборщики PostgreSQL
независимо проверяют запрос перед выполнением и разрешают имена по каталогам.
Контекст анализа не открывает соединений. Сервис, лаборатория и аудит используют
общий исполнитель. Прежние функции групп сохранены для совместимости.
