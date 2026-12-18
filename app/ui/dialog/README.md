# Диалоги

[Интерфейс](../README.md)

| Модуль | Форма и результат |
| --- | --- |
| [connection_dialog.py](connection_dialog.py) | ConnectionDialog собирает параметры и отправляет connection_requested |
| [settings_dialog.py](settings_dialog.py) | SettingsDialog позволяет выбрать тему, шрифт и сохранение истории |
| [database_options_dialog.py](database_options_dialog.py) | DatabaseOptionsDialog задаёт конфигурацию, метаданные и область структуры |

ConnectionDialog показывает занятость, ошибку и результат проверки.
MainWindow связывает его с контроллером подключения и отключает временные
связи после закрытия диалога. Подключение создаёт сервис DatabaseService.

SettingsDialog получает снимок SettingsValues, принятые значения сохраняет
контроллер настроек. DatabaseOptionsDialog содержит переключатели и выбор
области `query`/`database`, по умолчанию выбрана вся база. Его элементы
используются панелью DatabasePanel для запуска последующего сбора.
