import requests
import version_setting_lib as vslib
from pathlib import Path
from PySide6.QtCore import QSettings, Signal, Slot, QObject
from PySide6.QtWidgets import QMainWindow, QMessageBox
import platform
import os
import shutil
import system_definition as sys_def
import github_api as gh_api
from translator import Translator
from logger import logger

url = "https://api.github.com/repos/imefo0/3l-launcher-test/releases"

settings = QSettings("3L", "3L Launcher")
window = QMainWindow()

t = Translator(settings)

build_name = "last_light_leaving"

local_path = Path(settings.value("game_path", "")) / "versions"

def format_versions(versions: dict) -> str:
    lines = []
    for version, info in versions.items():
        status = "установлен" if info.get("is_installed", False) else "не установлен"
        kind = "пререлиз" if info.get("prerelease", False) else "релиз"
        date = info.get("user_published_at", "??.??.???? ??:??")
        body = info.get("body", "нет описания")

        lines.append(f'- {version} | {status}, {kind} | {date} | "{body}"')
        
    return "\n".join(lines)

def check() -> bool:
    logger.debug("check_updates: проверка")
    if settings.value("game_path", "") == "":
        QMessageBox.critical(
            window,
            "Ошибка",
            f"Не удалось проверить на обновления версий. Введите путь к папке игры"
        )
        return False

    return True

def update_versions(info_callback=None, is_waiting=None):
    global local_path
    local_path = Path(settings.value("game_path", "")) / "versions"

    if is_waiting is not None: 
        is_waiting.emit(True)
    versions = synchronize_versions(info_callback)

    if info_callback: info_callback.emit(t.info.common.writing_to_registry)
    vslib.write_versions(versions)

    logger.info("local versions:\n" + format_versions(versions))
    if info_callback: info_callback.emit(t.info.check_updates.updated)
    logger.info("check updates: список версий обновлен")

    if is_waiting is not None: is_waiting.emit(False)

def get_remote_versions(info_callback=None) -> dict[str, dict[str, str | bool]]:
    if info_callback: info_callback.emit(t.info.check_updates.getting_remote_versions)
    logger.debug("check updates: получение списка remote версий")

    response = gh_api.github_get(url, params={"per_page": 100})
    response.raise_for_status()
    releases = response.json()
    logger.debug(f"check updates: всего релизов: {len(releases)}")

    versions = { }

    for release in releases:
        tag = release["tag_name"]

        published_at = release.get("published_at")
        is_prerelease = release.get("prerelease", False)

        versions[tag] = {
            "body": release.get("body", t.ui.main_menu.description.missing_description),
            "published_at": published_at,
            "user_published_at": vslib.format_date(published_at) if published_at else t.info.common.unknown_time,
            "prerelease": is_prerelease,
            "user_prerelease": "prerelease" if is_prerelease else "release"
        }

    logger.info("remote versions:\n" + format_versions(versions))
    return versions

def get_local_versions(info_callback=None) -> dict[str, bool]:
    result = {} # TODO: сделать формат вывода

    if info_callback: info_callback.emit(t.info.check_updates.getting_os_data)
    logger.debug("check updates: проверка ОС")
    format_start_game = {
        "windows": ".exe",
        "macos": "", # HACK: тут спорный момент
        "linux": ""
    }
    os_name = sys_def.get_system_info()[0]

    if not local_path.exists():
        os.makedirs(os.path.dirname(local_path), exist_ok=True)
        return result

    if info_callback: info_callback.emit(t.info.check_updates.getting_local_versions)
    logger.debug("check updates: получаем локальный список версий")

    versions_names = [version.name for version in local_path.iterdir() if version.is_dir()]

    if info_callback: info_callback.emit(t.info.install.checking_executable)
    logger.debug("check updates: проверяем на исполняемый файл")
    for version_name in versions_names:
        start_game_file = local_path / version_name / f"{build_name}{format_start_game.get(os_name, "")}"
        if start_game_file.exists() and start_game_file.is_file():
            result[version_name] = True
            logger.info("check updates: есть исполняемый файл")
        else:
            result[version_name] = False
            logger.warning("check updates: нет исполняемого файла")
            # shutil.rmtree(local_path / version_name)

    return result

def synchronize_versions(info_callback=None) -> dict[str, dict[str, str | bool]]:
    remote_versions = get_remote_versions(info_callback)
    local_versions = get_local_versions(info_callback)

    logger.debug("check updates: синхронизация remote и local")
    if info_callback: info_callback.emit(t.info.install.syncing_versions)

    for version in remote_versions:
        remote_versions[version]["is_installed"] = local_versions.get(version, False)

    for local_version, is_installed in local_versions.items():
        if local_version not in remote_versions:
            remote_versions[local_version] = {
                "is_installed": is_installed
            }

    return remote_versions

class Updater(QObject):
    error = Signal(str)
    success = Signal()
    final = Signal()
    is_waiting = Signal(bool)
    info = Signal(str)

    def __init__(self):
        super().__init__()

    @Slot()
    def run(self):
        try:
            update_versions(self.info, self.is_waiting)
            self.success.emit()
        except Exception as e:
            self.error.emit(str(e))
        finally:
            self.final.emit()
