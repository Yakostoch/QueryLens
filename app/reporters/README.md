# Оформление результатов

[Исходники](../README.md) · [Модель результата](../models/README.md)

Папка формирует представления уже вычисленных результатов. AnalysisService
возвращает AnalysisResult, а форматтеры получают этот объект и не запускают
SQL или диагностические проверки повторно.

| Модуль | Назначение |
| --- | --- |
| [analysis_text.py](analysis_text.py) | Подробный текст и совместимый текстовый отчёт с JSON-блоком |
| [analysis_presentation.py](analysis_presentation.py) | Краткая сводка, SQL-кандидаты и представление для интерфейса |
| [diagnostic_tree.py](diagnostic_tree.py) | Текстовое отображение готового дерева диагностики |
| [collection.py](collection.py) | Отчёт сбора БД, форматирование размеров и настроек |
| [serialization.py](serialization.py) | Диагностический JSON, формат истории и чтение старых записей |

`present_report(result)` возвращает краткий текст, подробности, JSON и сам
диагностический пакет в `payload`. Интерфейс использует пакет напрямую.
Функция также читает новый JSON-конверт истории и старые текстовые отчёты.

`format_analysis_report(result)` нужен для получения прежнего формата
«текст и JSON после маркера». Сервис анализа его не вызывает.
`serialize_analysis_result` сохраняет данные и контекст в JSON-конверте
с `record_type="querylens.analysis"` и `version=1`. Изменение оформления
не требует изменения диагностического пакета или схемы SQLite.

Прежние модули services/analysis_presentation.py и services/report_formatter.py
содержат совместимые импорты. Новый код импортирует оформление из reporters.
