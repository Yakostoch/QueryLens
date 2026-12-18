# Модели данных

[Исходники](../README.md)

| Модуль | Назначение |
| --- | --- |
| [analysis_result.py](analysis_result.py) | AnalysisResult, диагностические данные и подпись контекста запуска |
| [json_values.py](json_values.py) | Преобразование дат и Decimal для JSON-кодировщика |

AnalysisResult содержит словарь `payload` и строку `context`. Его `to_dict()`
возвращает глубокую копию пакета для независимого использования.
Поля контейнера фиксированы, вложенный словарь остаётся изменяемым.
Модель не зависит от Qt, подключения к PostgreSQL или оформления отчёта.
Структура пакета описана в [форматах данных](../../docs/data_formats.md).

Небольшие классы данных определены рядом со своим использованием, например
Statement и SqlContext в [sql_context.py](../sql_context.py),
SettingsValues в [settings_controller.py](../controllers/settings_controller.py).
