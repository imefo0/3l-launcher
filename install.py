import requests
from PySide6.QtCore import QSettings, QObject, Signal, Slot
from PySide6.QtWidgets import QMessageBox, QMainWindow, QComboBox
import version_setting_lib as vslib
from pathlib import Path
import zipfile
import shutil
import update_data as upd_data
import system_definition as sys_def
import hash_checker
import github_api as gh_api
import os
from translator import Translator
from logger import logger

settings = QSettings("3L", "3L Launcher")
window = QMainWindow()

t = Translator(settings)

url = "https://api.github.com/repos/imefo0/3l-launcher-test/releases"

build_name = "last_light_leaving"

log_step = 20

def on_clear_temp_folder():
    temp_path = Path(settings.value("game_path", "")) / "templates"
    if os.path.exists(temp_path):
        logger.debug("временный каталог очищен")
        shutil.rmtree(temp_path)
        return
    logger.warning("во временном каталоге ничего нет")

def check(version: str, version_selector: QComboBox) -> bool:
    # TODO: добавить потом чтобы мы могли вручную добавить папку игры
    # если будет ошибка то предложить создать
    if version_selector.currentText() == "":
        QMessageBox.information(
            window,
            t.common.help,
            t.dialog.help.first_select_version
        )
        return False

    versions = vslib.read_versions()
    if versions[version].get("is_installed", False):
        QMessageBox.information(
            window,
            t.common.help,
            t.dialog.help.is_installed
        )
        return False

    if settings.value("game_path", "") == "":
        QMessageBox.critical(
            window,
            t.common.error,
            t.dialog.error.install.missing_game_path
        )
        return False

    return True

def update_registry(version_selector: QComboBox):
    upd_data.populate_version_selector(
        version_selector, 
        upd_data.get_filtered_sorted_versions()
        )

def install(
        version, 
        progress_callback=None,
        info_callback=None,
        is_waiting=None,
        cancel_event=None
        ):
    def check_cancel():
        if cancel_event and cancel_event.is_set():
            raise InterruptedError(t.info.install.cancelled)

    try:
        logger.info("установка началась")
        if info_callback: info_callback.emit(t.info.common.preparing)
        if progress_callback and is_waiting is not None: is_waiting.emit(True)

        chunk_size = 8192
        
        temp_path = Path(settings.value("game_path", "")) / "templates"
        versions_path = Path(settings.value("game_path", "")) / "versions"

        moved = False
        installation_completed = False

        versions = vslib.read_versions()

        versions_path.mkdir(parents=True, exist_ok=True)
        temp_path.mkdir(parents=True, exist_ok=True)

        os_name, arch = sys_def.get_system_info()

        executable_names = {
            # HACK
            "windows": f"{build_name}.exe",
            "linux": build_name,
            "macos": f"{build_name}.app"
        }

        check_cancel()

        if info_callback: info_callback.emit(t.info.install.checking_compatibility)
        if os_name not in executable_names:
            raise Exception(t.dialog.error.install.os_not_supported)

        if arch is None:
            raise Exception(t.dialog.error.install.arch_not_supported)

        # game-(windows/linux/macos)-(x86/x64/arm64).zip
        expected_name = f"3l-{os_name}-{arch}.zip"

        archive_path = temp_path / expected_name
        temp_version_path = temp_path / version
        final_version_path = versions_path / version

        check_cancel()
        if info_callback: info_callback.emit(t.info.install.getting_data_about_version)
        response = gh_api.github_get(url)
        response.raise_for_status()

        releases = response.json()

        release = next(
            (r for r in releases if r["tag_name"] == version),
            None
        )

        check_cancel()

        if release is None:
            raise Exception(t.dialog.error.install.release_not_found)
        logger.debug("установка: релиз есть")

        if info_callback: info_callback.emit(t.info.install.search_build)

        assets = release.get("assets", [])

        for asset in assets:
            logger.info(f"{asset["name"]}: {asset["browser_download_url"]}")

        asset = next(
            (a for a in assets if a["name"] == expected_name),
            None
        )

        check_cancel()

        if asset is None:
            raise Exception(t.dialog.error.install.build_not_found)
        logger.debug("установка: сборка найдена")

        if info_callback: info_callback.emit(t.info.install.getting_metadata)
        download_url = asset["browser_download_url"]
        file_size = asset["size"]
        file_hash = str(asset["digest"]).removeprefix("sha256:")

        if file_size <= 0:
            raise Exception(t.dialog.error.install.incorrect_archive_size)

        response = gh_api.github_get(download_url, stream=True, timeout=30)
        response.raise_for_status()

        downloaded = 0

        check_cancel()

        if progress_callback and is_waiting is not None: is_waiting.emit(False)
        if info_callback: info_callback.emit(t.info.install.installing_version)
        
        with open(archive_path, "wb") as file:
            last_step = -1
            for chunk in response.iter_content(chunk_size=chunk_size):
                check_cancel()

                if chunk:
                    file.write(chunk)
                    downloaded += len(chunk)
                    if file_size > 0:
                        percent = int(downloaded / file_size * 100)
                        step = percent // log_step  # Целое число десятков: 0, 1, 2 ... 10
                        if step > last_step:
                            last_step = step
                            logger.debug(f"установка: {step * log_step}%")
                    if progress_callback:
                        progress_callback.emit(int(downloaded / file_size * 100))

        if progress_callback: progress_callback.emit(0)

        check_cancel()

        if progress_callback and is_waiting is not None: is_waiting.emit(True)
        if info_callback: info_callback.emit(t.info.install.checking_hash)

        if not hash_checker.check_hash_2_files((temp_path / expected_name), file_hash):
            logger.error("sha256 не совпали")
            raise Exception(t.dialog.error.install.hashes_dont_match)
        else: logger.debug("установка: sha256 совпали")

        if progress_callback and is_waiting is not None: is_waiting.emit(False)
        if info_callback: info_callback.emit(t.info.install.extracting_archive)

        check_cancel()

        with zipfile.ZipFile((temp_path / expected_name), "r") as archive:
            bad_file = archive.testzip()

            if bad_file is not None:
                raise Exception(t.dialog.error.install.file_is_corrupted)

            members = archive.infolist()
            total_size = sum(member.file_size for member in members)
            extracted_size = 0

            for member in members:
                check_cancel()

                target = temp_version_path / member.filename

                if member.is_dir():
                    target.mkdir(parents=True, exist_ok=True)
                    continue

                target.parent.mkdir(parents=True, exist_ok=True)

                with archive.open(member) as source, open(target, "wb") as destination:
                    last_step = -1
                    while True:
                        check_cancel()

                        chunk = source.read(chunk_size)

                        if not chunk:
                            break

                        destination.write(chunk)
                        extracted_size += len(chunk)
                        if file_size > 0:
                            percent = int(extracted_size / total_size * 100)
                            step = percent // log_step  # Целое число десятков: 0, 1, 2 ... 10
                            if step > last_step:
                                last_step = step
                                logger.debug(f"установка: {step * log_step}%")
                        if progress_callback and total_size > 0:
                            progress_callback.emit(
                                int(extracted_size / total_size * 100)
                            )

            executable = temp_path / version / executable_names[os_name]

            if not executable.exists():
                logger.error("нет исполняемого файла игры")
                raise Exception(t.dialog.error.install.executable_missing)

            logger.debug("установка: есть исполняемый файл игры")

            if (versions_path / version).exists():
                raise Exception(t.dialog.error.install.folder_is_exist)

            check_cancel()

            shutil.move(
                temp_path / version,
                versions_path / version
            )
            moved = True

            logger.debug("установка: архив переместился")

        if progress_callback: progress_callback.emit(0)

        if info_callback: info_callback.emit(t.info.common.writing_to_registry)
        if progress_callback and is_waiting is not None: is_waiting.emit(True)
        versions[version]["is_installed"] = True
        vslib.write_versions(versions)

        if settings.value("delete_templates", True, type=bool):
            if info_callback: info_callback.emit("Удаление временных файлов")

            on_clear_temp_folder()

        installation_completed = True

        if progress_callback and is_waiting is not None: is_waiting.emit(False)
        if info_callback: info_callback.emit(t.info.install.completed)
        logger.info("установка завершена")

        # TODO: добавить потом защиту от zip slip
        # TODO: прям потом

    except requests.exceptions.RequestException:
        raise Exception(t.dialog.error.install.server_error)

    finally:
        if not installation_completed:

            if archive_path.exists():
                archive_path.unlink()

            if temp_version_path.exists():
                shutil.rmtree(temp_version_path)

            if moved and final_version_path.exists():
                shutil.rmtree(final_version_path)

    # сделать кнопку отменить
    # показать прогресс
    # потом разархивировать
    # переместить файл
    # сказать готово
    # поставить кнопку "удалить"

class Installer(QObject):
    finished = Signal()
    error = Signal(str)
    success = Signal()
    final = Signal()
    progress = Signal(int)
    is_waiting = Signal(bool)
    info = Signal(str)

    def __init__(self, version, cancel_event):
        super().__init__()
        self.version = version
        self.cancel_event = cancel_event

    @Slot()
    def run(self):
        try:
            install(
                self.version,
                self.progress,
                self.info,
                self.is_waiting,
                self.cancel_event
            )
            self.success.emit()
        except InterruptedError:
            logger.warning("установка отменена")
        except Exception as e:
            self.error.emit(str(e))
        finally:
            self.final.emit()
