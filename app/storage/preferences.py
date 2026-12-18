from PySide6 import QtCore


class Preferences:
    # Настраивает доступ к пользовательским параметрам через QSettings.
    def __init__(self, settings=None):
        self.settings = settings if settings is not None else QtCore.QSettings()

    # Возвращает сохранённую тему или допустимое значение по умолчанию.
    @property
    def theme(self):
        value = self.settings.value("theme", "dark")
        return value if value in ("light", "dark") else "dark"

    # Возвращает сохранённый размер шрифта в допустимом диапазоне.
    @property
    def font_size(self):
        try:
            return max(10, min(20, int(self.settings.value("font_size", 12))))
        except (TypeError, ValueError):
            return 12

    # Возвращает настройку сохранения истории запросов.
    @property
    def save_history(self):
        return self.settings.value("save_history", True, type=bool)

    # Записывает тему, размер шрифта и настройку истории в QSettings.
    def save(self, theme, font_size, save_history):
        self.settings.setValue("theme", theme)
        self.settings.setValue("font_size", font_size)
        self.settings.setValue("save_history", save_history)
        self.settings.sync()
        if self.settings.status() != QtCore.QSettings.Status.NoError:
            raise OSError("Не удалось сохранить настройки.")
