import tomllib
import tomli_w
from pathlib import Path
from datetime import datetime
from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QMessageBox, QMainWindow
import os
import platform
import shutil
from translator import Translator
import json
import to_json
from logger import logger

settings = QSettings("3L", "3L Launcher")
window = QMainWindow()

t = Translator(settings)

# versions_path = Path(settings.value("game_path", "")) / "config" / "versions.toml"
# installed_path = Path(settings.value("game_path", "")) / "config" / "installed.toml"
local_versions_path = Path(settings.value("game_path", "")) / "versions"

def get_versions_path():
    config_path = Path(settings.value("game_path", "")) / "config"

    json_path = config_path / "versions.json"
    toml_path = config_path / "versions.toml"

    if json_path.exists():
        return json_path
    elif toml_path.exists():
        return toml_path
    else:
        return json_path

def _question(title="", text="", *, default_no=False, is_warning=False):
    logger.info("вопрос у vslib: %s", text)
    msg_box = QMessageBox(window)
    msg_box.setWindowTitle(title)
    msg_box.setText(text)

    if is_warning:
        msg_box.setIcon(QMessageBox.Icon.Warning)
    else:
        msg_box.setIcon(QMessageBox.Icon.Question)

    msg_box.setStandardButtons(
        QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
    )

    if default_no:
        msg_box.setDefaultButton(QMessageBox.StandardButton.No)
    else:
        msg_box.setDefaultButton(QMessageBox.StandardButton.Yes)
        
    return msg_box.exec() == QMessageBox.StandardButton.Yes

def check_file(file_path, message=True) -> bool:
    if not file_path or not Path(file_path).exists():
        if message:
            QMessageBox.critical(
                window,
                t.common.error,
                t.common.missing_game_path
            )
        return False
    return True

def write_versions(versions: dict, raise_warn=True):
    versions_path = get_versions_path()

    if not check_file(Path(settings.value("game_path", ""))):
        return

    os.makedirs(versions_path.parent, exist_ok=True)

    suffix = versions_path.suffix.lower()

    if suffix == ".toml":
        if raise_warn and _question(
            "Старый формат списка версий",
            "Хотите ли вы изменить формат списка версий на новый?"
        ):
            json_path = to_json.to_json(versions_path)
            with open(json_path, "w", encoding="utf-8") as f:
                json.dump(versions, f, indent=4, ensure_ascii=False)
            return

        with open(versions_path, "wb") as f:
            tomli_w.dump(versions, f)

    elif suffix == ".json":
        with open(versions_path, "w", encoding="utf-8") as f:
            json.dump(versions, f, indent=4, ensure_ascii=False)

    else:
        raise ValueError(f"Unsupported file format: {suffix}")

def read_versions(raise_warn=True) -> dict:
    versions_path = get_versions_path()

    if not check_file(Path(settings.value("game_path", "")), message=False):
        return {}

    os.makedirs(versions_path.parent, exist_ok=True)

    if not versions_path.exists():
        return {}

    if versions_path.suffix.lower() == ".toml" and raise_warn and _question(
        "Старый формат списка версий",
        "Хотите ли вы изменить формат списка версий на новый?"
    ):
        versions_path = to_json.to_json(versions_path)

    suffix = versions_path.suffix.lower()

    if suffix == ".toml":
        with open(versions_path, "rb") as f:
            return tomllib.load(f)

    if suffix == ".json":
        with open(versions_path, "r", encoding="utf-8") as f:
            return json.load(f)

    raise ValueError(f"Unsupported file format: {suffix}")

def format_date(date):
    df = datetime.fromisoformat(date.replace("Z", "+00:00")).astimezone()

    return df.strftime("%d.%m.%Y %H:%M")