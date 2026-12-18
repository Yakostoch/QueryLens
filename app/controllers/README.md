# Контроллеры

[Исходники](../README.md) · [Рабочие потоки](../workers/README.md)

Контроллеры связывают действия пользователя с сервисами, хранилищем и фоновыми
задачами. Они используют QObject и сигналы QtCore. Виджеты принадлежат слою UI.

| Модуль | Контроллер и назначение |
| --- | --- |
| [workspace_controller.py](workspace_controller.py) | WorkspaceController объединяет сценарии, запускает анализ и закрывает ресурсы |
| [connection_controller.py](connection_controller.py) | ConnectionController проверяет и хранит подключение |
| [collection_controller.py](collection_controller.py) | CollectionController запускает и отменяет сбор показателей |
| [monitoring_controller.py](monitoring_controller.py) | MonitoringController управляет непрерывным мониторингом |
| [history_controller.py](history_controller.py) | HistoryController ищет, добавляет и удаляет записи истории |
| [settings_controller.py](settings_controller.py) | SettingsController сохраняет настройки и выдаёт SettingsValues |

WorkspaceController владеет дочерними контроллерами, AnalysisService и текущим
AnalysisWorker. Важные сигналы — `analysis_ready`, `analysis_failed`,
`analysis_busy_changed` и `close_ready`. Сохранение анализа в историю зависит
от настройки `save_history` и успеха операции хранилища.

ConnectionController возвращает копию параметров. При проверке соединение
закрывается, при успешном переподключении заменяется предыдущее. Пока идёт
анализ или сбор, WorkspaceController ограничивает смену подключения.

CollectionController и MonitoringController хранят свой worker и освобождают
его после сигнала finished. При закрытии WorkspaceController запрашивает
остановку задач и завершает освобождение ресурсов после их окончания.
Новый сценарий, влияющий на несколько панелей, удобно начинать в этом слое.
