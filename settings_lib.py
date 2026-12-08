from PySide6.QtWidgets import (
    QLabel,
    QHBoxLayout,
    QCheckBox,
    QApplication
    )
from PySide6.QtCore import QSettings
from typing import Any
import os, sys, subprocess
from logger import logger

settings = QSettings("3L", "3L Launcher")

# переместить в конфиг
defaults = {
    "check_game_upd_on_start": False,
    "check_launcher_upd_on_start": True,
    "minimize_on_start_game": True,
    "double_check": True,
    "delete_templates": True,
    "version_alpha": True,
    "version_beta": True,
    "version_rc": True,
    "version_release": True,
    "game_path": "",
    "language": "en",
    "word_wrap": False,
    "selected_path_method": "in exe",
    "user_game_path": ""
}

def restart_app(flag: bool):
    if not flag: logger.debug("лаунчер не перезагружается: %s", flag)
    else: logger.info("лаунчер перезагружается: %s", flag)
    
    if flag:
        # Копируем текущее окружение и очищаем следы временной папки PyInstaller,
        # чтобы новый .exe распаковался заново и не упал с ошибкой
        env = os.environ.copy()
        env.pop("_MEIPASS2", None)

        if getattr(sys, 'frozen', False):
            # 1) программа собрана в pyinstaller
            # sys.executable — это путь к самому .exe файлу
            cmd = [sys.executable]
        else:
            # 2) запуск как голый исходник
            # sys.executable — путь к python.exe, sys.argv[0] — путь к main.py
            cmd = [sys.executable, os.path.abspath(sys.argv[0])]

        # Запускаем новый чистый процесс (без старых аргументов)
        subprocess.Popen(cmd, env=env)

        # Закрываем текущее приложение
        QApplication.quit()
        os._exit(0)

def reset_settings() -> None:
    logger.info("сброс настроек")
    for key, default in defaults.items():
        settings.setValue(key, default)
    settings.sync()

    restart_app(True)

def ensure_defaults() -> None:
    global defaults
    
    changed = False
    for key, default in defaults.items():
        if not settings.contains(key):
            settings.setValue(key, default)
            changed = True
    if changed:
        settings.sync()

def add_setting(*, layout: QHBoxLayout,
                text: str,
                settings: QSettings,
                value: str, default_value, type: Any,
                add_stretch=True):
    layout.addWidget(QLabel(text))
    if add_stretch: layout.addStretch()

    checkbox = QCheckBox()
    checkbox.setChecked(settings.value(value, default_value, type))
    checkbox.stateChanged.connect(
        lambda: settings.setValue(value, checkbox.isChecked())
    )
    
    layout.addWidget(checkbox)
