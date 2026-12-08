import sys
from pathlib import Path
from threading import Event
from PySide6.QtWidgets import (
    QApplication, 
    QMainWindow,
    QWidget,
    QLabel,
    QPushButton,
    QVBoxLayout, QHBoxLayout, QGridLayout, QStackedWidget,
    QCheckBox, QLineEdit,
    QMessageBox,
    QComboBox,
    QFrame,
    QFileDialog,
    QDialog, QProgressBar,
    QScrollArea,
    QSizePolicy,
    QStyle
    )
from PySide6.QtCore import (
    Qt,
    QSettings,
    QTimer,
    QThread,
    QObject,
    Slot,
    QProcess,
    QStandardPaths
    )
from PySide6.QtGui import QColor, QPalette, QFont, QIcon
import subprocess
import os
import stat

def resource_path(relative: str) -> str:
    if getattr(sys, 'frozen', False):
        base = Path(getattr(sys, '_MEIPASS', Path(sys.executable).parent))
    else:
        base = Path(__file__).resolve().parent
    return str(base / relative)

app = QApplication(sys.argv)
app.setApplicationName("3L_Launcher")
app.setWindowIcon(QIcon(resource_path("assets/3l_launcher_icon.ico")))

import install
import delete
import version_setting_lib as vslib
import check_updates
import update_data as upd_data
import settings_lib
import system_definition as sys_def
from translator import Translator
from logger import logger

# IDCB = Install, Delete, Cancel, Button

class BaseUI(QObject):
    def __init__(self, version_selector, window):
        super().__init__()
        self.version_selector = version_selector
        self.window = window

    @Slot(str)
    def on_error(self, message):
        QMessageBox.critical(
            self.window,
            t.common.error,
            message
        )

    @Slot()
    def clear_info(self):
        logger.info("BaseUI: очистка информации")

        info_timer.start(3000) 

    @Slot()
    def on_success(self):
        install.update_registry(version_selector)

    @Slot(str)
    def on_info(self, message):
        info_timer.stop() 
        info.setText(message)

    @Slot(bool)
    def on_waiting(self, value):
        if value:
            progress_bar.setRange(0, 0)
        else:
            progress_bar.setRange(0, 100)

    @Slot(bool)
    def set_operation_enabled(self, enabled):
        install_delete_button.setEnabled(enabled)
        launch_button.setEnabled(enabled)
        update_button.setEnabled(enabled)

    @Slot()
    def reset_progress_bar(self):
        progress_bar.setValue(0)
        progress_bar.setRange(0, 100)

class InstallUI(BaseUI):
    @Slot(int)
    def on_progress(self, value):
        progress_bar.setValue(value)

    @Slot(bool)
    def set_operation_enabled(self, enabled):
        launch_button.setEnabled(enabled)
        update_button.setEnabled(enabled)

class CheckUpdatesUI(BaseUI):
    pass

class DeleteUI(BaseUI):
    @Slot()
    def on_refusal(self):
        self.on_info(t.info.delete.decline)
        self.clear_info()

def get_app_dir() -> Path:
    if getattr(sys, "frozen", False):
        # Если программа собрана в .exe (PyInstaller, cx_Freeze и др.)
        return Path(sys.executable).resolve().parent
    else:
        # Если запущена как обычный .py скрипт
        return Path(sys.argv[0]).resolve().parent

def set_button_state(state):
    global button_state

    logger.debug("idcb: смена %s на %s", button_state, state)

    button_state = state

    texts = {
        "install": t.ui.main_menu.button.install,
        "cancel": t.ui.main_menu.button.cancel,
        "delete": t.ui.main_menu.button.delete,
        "none": t.common.none
    }

    install_delete_button.setText(texts[state])

def main_action():
    info_timer.stop()

    if button_state == "install":
        install_version()

    elif button_state == "cancel":
        cancel_install()

    elif button_state == "delete":
        delete_version()

def question(title="", text="", *, default_no=False, is_warning=False):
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

def on_settings_opened():
    logger.debug("зашел в настройки")

    current_language = settings.value("language", "en", type=str)

    locales = [
        str(locale).removesuffix(".json")
        for locale in t.get_locales()
    ]

    if current_language not in locales:
        current_language = "en"

    languages.blockSignals(True)
    languages.clear()
    languages.addItems(locales)
    languages.setCurrentText(current_language)
    languages.blockSignals(False)

    on_language_changed(current_language)

def restart_app():
    global is_changed_language

    if is_changed_language:
        logger.info("перезапускаем приложение")
        is_changed_language = False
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

version_launcher_value = "0.2.1"

thread = None
installer = None

settings = QSettings("3L", "3L Launcher")
settings_lib.ensure_defaults()

window = QMainWindow()
window.setWindowTitle("3L Launcher")
window.setFixedSize(300, 400)

pages = QStackedWidget()

main_page = QWidget()
settings_page = QWidget()

pages.addWidget(main_page)
pages.addWidget(settings_page)

main_layout = QVBoxLayout(main_page)
settings_page_layout = QVBoxLayout(settings_page)
settings_layout = QVBoxLayout()

window.setCentralWidget(pages)

# ========== переменные которые нужны раньше ==========

t = Translator(settings)
version_selector = QComboBox()
info = QLabel()
info_timer = QTimer()
info_timer.setSingleShot(True)
def clear_info_text():
    info.setText("")
info_timer.timeout.connect(clear_info_text)
launch_button = QPushButton(t.ui.main_menu.button.launch)
languages = QComboBox()
warning_changed_language = QLabel(t.ui.settings.warning_changed_language)
is_changed_language = False

install_ui = InstallUI(version_selector, window)
update_ui = CheckUpdatesUI(version_selector, window)
delete_ui = DeleteUI(version_selector, window)

# ========== главное меню ==========

main_menu_header_layout = QHBoxLayout()

settings_button = QPushButton("⛭")
settings_button.setFixedSize(30, 30)
settings_button.setFont(QFont("Arial", 13))
settings_button.clicked.connect(lambda: (
    on_settings_opened(),
    pages.setCurrentWidget(settings_page)
    ))

main_menu_header_layout.addWidget(QLabel(t.ui.main_menu.title))
main_menu_header_layout.addStretch()
main_menu_header_layout.addWidget(settings_button)

# ========== настройки ==========

# шапка
settings_header_layout = QHBoxLayout()

def on_back_cliked():
    global is_changed_language
    pages.setCurrentWidget(main_page)
    upd_data.populate_version_selector(
        version_selector, upd_data.get_filtered_sorted_versions()
    )
    settings_lib.restart_app(is_changed_language)
    is_changed_language = False

back_button = QPushButton("⮜")
back_button.setFixedSize(30, 30)
back_button.setFont(QFont("Arial", 13))
back_button.clicked.connect(on_back_cliked)

settings_header_layout.addWidget(QLabel(t.ui.settings.title))
settings_header_layout.addStretch()
settings_header_layout.addWidget(back_button)
settings_header_layout.setContentsMargins(9, 9, 9, 0)

settings_page_layout.setContentsMargins(0, 0, 0, 9)
settings_page_layout.addLayout(settings_header_layout)

# настройки

def on_language_changed(
        language=None,
        first_start=False,
        is_user=False
        ):
    global is_changed_language
    logger.debug("смена языка на %s", language)
    if language is None:
        language = languages.currentText()

    if not first_start:
        if is_user:
            is_changed_language = True
            warning_changed_language.show()

    locales = [
        str(locale).removesuffix(".json")
        for locale in t.get_locales()
    ]

    if language not in locales:
        language = "en"

    t.set_language(language)

selected_language = QHBoxLayout()
languages.setPlaceholderText(t.common.language)
# languages.setPlaceholderText(t.common.language)
# selected_language.addWidget(QLabel("Выберите язык:"))
selected_language.addWidget(QLabel(t.ui.settings.selected_language))
selected_language.addStretch()
selected_language.addWidget(languages)

languages.currentTextChanged.connect(
    lambda: settings.setValue("language", languages.currentText())
    )
languages.setCurrentText(settings.value("language", "en", type=str))

languages.currentTextChanged.connect(lambda: on_language_changed(settings.value("language", "en", type=str), is_user=False))
languages.textActivated.connect(lambda: on_language_changed(settings.value("language", "en", type=str), is_user=True))
on_language_changed(
    settings.value("language", "en", type=str),
    first_start=True)

warning_changed_language.setStyleSheet("color: yellow;")
warning_changed_language.hide()

scroll = QScrollArea()
scroll.setWidgetResizable(True)

scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
scroll.setFrameShape(QFrame.Shape.NoFrame)

scroll.horizontalScrollBar().setEnabled(False)
scroll.horizontalScrollBar().rangeChanged.connect(lambda: scroll.horizontalScrollBar().setValue(0))

scroll.resizeEvent = lambda e: (
    container.setFixedWidth(scroll.width()),
    QScrollArea.resizeEvent(scroll, e)
)

container = QWidget()
container.setLayout(settings_layout)

logger.debug("ширина скролл-бара %s", scroll.style().pixelMetric(QStyle.PM_ScrollBarExtent))

container.setContentsMargins(0, 0, scroll.style().pixelMetric(QStyle.PM_ScrollBarExtent), 0)
# logger.debug("scroll.verticalScrollBar().sizeHint().width():", scroll.verticalScrollBar().sizeHint().width())
# logger.debug("scroll.width() - scroll.viewport().width():", scroll.width() - scroll.viewport().width())
# logger.debug("scroll.width():", scroll.width())
# logger.debug("scroll.viewport().width():", scroll.viewport().width())
# logger.debug("scroll.verticalScrollBar().width():", scroll.verticalScrollBar().width())
# QTimer.singleShot(5000, lambda: (
#     logger.debug("===== AFTER 5000 MS (QTimer, 5000) ====="),
#     logger.debug("scroll.verticalScrollBar().sizeHint().width():", scroll.verticalScrollBar().sizeHint().width()),
#     logger.debug("scroll.width() - scroll.viewport().width():", scroll.width() - scroll.viewport().width()),
#     logger.debug("scroll.width():", scroll.width()),
#     logger.debug("scroll.viewport().width():", scroll.viewport().width()),
#     logger.debug("scroll.verticalScrollBar().width():", scroll.verticalScrollBar().width())))

scroll.setWidget(container)

settings_page_layout.addWidget(scroll)

check_game_upd_on_start = QHBoxLayout()
settings_lib.add_setting(layout=check_game_upd_on_start,
                         text=t.ui.settings.check_game_updates,
                         settings=settings,
                         value="check_game_upd_on_start", default_value=False, type=bool,
                         add_stretch=True)

check_launcher_upd_on_start = QHBoxLayout()
settings_lib.add_setting(layout=check_launcher_upd_on_start,
                         text=t.ui.settings.check_launcher_updates,
                         settings=settings,
                         value="check_launcher_upd_on_start", default_value=True, type=bool,
                         add_stretch=True)

minimize_on_start_game = QHBoxLayout()
settings_lib.add_setting(layout=minimize_on_start_game,
                         text=t.ui.settings.minimize_when_started,
                         settings=settings,
                         value="minimize_on_start_game", default_value=True, type=bool,
                         add_stretch=True)

logger.error(t.ui.settings.udd)
logger.error(t.ui.settings.next_to_the_app)
logger.error(t.ui.settings.custom_folder)
text_dict = {
    t.ui.settings.udd: "user data directory",
    t.ui.settings.next_to_the_app: "in exe",
    t.ui.settings.custom_folder: "custom folder"
}
method_dict = {
    "user data directory": t.ui.settings.udd,
    "in exe": t.ui.settings.next_to_the_app,
    "custom folder": t.ui.settings.custom_folder
}

path_layout = QHBoxLayout()
path_input = QLineEdit()
open_button = QPushButton(t.ui.settings.select_folder)
path_text = QLabel(t.ui.settings.game_path)
path_selector = QComboBox()

def on_changed_method(text):
    method = text_dict[text]
    logger.debug("смена метода на %s", method)
    settings.setValue("selected_path_method", method)
    if method == "custom folder":
        path_input.setEnabled(True)
        open_button.setEnabled(True)
        
        path_input.setText(settings.value("user_game_path", "", type=str))
        settings.setValue("game_path", path_input.text())
        settings.setValue("user_game_path", path_input.text())
        logger.debug("game_path: %s", settings.value("game_path", "нету"))
        logger.debug("user_game_path: %s:", settings.value("user_game_path", "нету"))
        return
        
    path_input.setEnabled(False)
    open_button.setEnabled(False)

    if method == "in exe":
        settings.setValue("game_path", str(get_app_dir() / "game"))
    elif method == "user data directory":
        settings.setValue("game_path", str(Path(QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppDataLocation))))
    path_input.setText(settings.value("game_path", "", type=str))
    logger.debug("game_path: %s", settings.value("game_path", "нету"))

def on_text_changed(text):
    method = text_dict[path_selector.currentText()]

    if method == "custom folder":
        settings.setValue("game_path", text)
        settings.setValue("user_game_path", text)
    elif method == "in exe":
        settings.setValue("game_path", str(get_app_dir() / "game"))
    elif method == "user data directory":
        settings.setValue("game_path", str(Path(QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppDataLocation))))

path_selector.setPlaceholderText("select a method")

for i in ["user data directory", "in exe", "custom folder"]:
    path_selector.addItem(method_dict[i])

path_selector.setCurrentText(method_dict[settings.value("selected_path_method", "", type=str)])

path_selector.currentTextChanged.connect(on_changed_method)

logger.debug("game_path: %s", settings.value("game_path", "", type=str))
logger.debug("selected_path_method: %s", settings.value("selected_path_method", "", type=str))

path_input.setText(settings.value("game_path", ""))
path_input.textChanged.connect(on_text_changed)

path_input.setPlaceholderText(t.ui.settings.enter_game_path)

open_button.clicked.connect(
    lambda: (
        on_text_changed(
            QFileDialog.getExistingDirectory(window, t.ui.settings.select_game_folder)
            ),
        on_changed_method(method_dict["custom folder"]),
    )
)
path_layout.addWidget(path_input)
path_layout.addWidget(open_button)

version_layout = QVBoxLayout()
version_layout.addWidget(QLabel(t.ui.settings.show_versions_in_list))

for version in ["alpha", "beta", "rc", "release"]:
    row = QHBoxLayout()
    row.addWidget(QLabel(f"\t- {version}"))
    checkbox = QCheckBox()
    checkbox.setChecked(settings.value(f"version_{version}", True, type=bool))
    checkbox.stateChanged.connect(
        lambda checked, v=version: settings.setValue(f"version_{v}", checked)
    )
    row.addWidget(checkbox)
    version_layout.addLayout(row)

double_check = QHBoxLayout()
settings_lib.add_setting(layout=double_check,
                         text=t.ui.settings.delete_double_check,
                         settings=settings,
                         value="double_check", default_value=True, type=bool,
                         add_stretch=True)

delete_templates = QHBoxLayout()
settings_lib.add_setting(layout=delete_templates,
                         text=t.ui.settings.delete_templates,
                         settings=settings,
                         value="delete_templates", default_value=True, type=bool,
                         add_stretch=True)
delete_temp_button = QPushButton()
delete_temp_button.setText(t.ui.settings.button.clear_templates)
delete_temp_button.clicked.connect(install.on_clear_temp_folder)
# delete_templates.addWidget(delete_temp_button)

def on_reset_settings():
    if question(t.dialog.warning.reset_settings, t.dialog.warning.reset_settings_confirm, is_warning=True):
        settings_lib.reset_settings()

reset_settings = QPushButton()
reset_settings.setText(t.ui.settings.button.reset_settings)
reset_settings.clicked.connect(on_reset_settings)

update_launcher = QPushButton(t.ui.settings.button.check_launcher_updates)

version_launcher = QLabel(version_launcher_value)

version_launcher.setFont(QFont("Arial", 8))
version_launcher.setAlignment(Qt.AlignmentFlag.AlignCenter)

settings_layout.setSpacing(5)


settings_layout.addLayout(selected_language)
settings_layout.addWidget(warning_changed_language)
settings_layout.addLayout(check_game_upd_on_start)
settings_layout.addLayout(check_launcher_upd_on_start)
settings_layout.addLayout(minimize_on_start_game)
settings_layout.addWidget(path_selector)
settings_layout.addWidget(path_text)
settings_layout.addLayout(path_layout)
settings_layout.addLayout(version_layout)
settings_layout.addLayout(double_check)
settings_layout.addLayout(delete_templates)
settings_layout.addWidget(delete_temp_button)
settings_layout.addWidget(reset_settings)
settings_layout.addStretch()
settings_layout.addWidget(update_launcher)
settings_layout.addWidget(version_launcher)

if settings.value("word_wrap", False, type=bool):
    for i in range(settings_layout.count()):
        item = settings_layout.itemAt(i)
        hbox = item.layout()

        if not isinstance(hbox, QHBoxLayout):
            continue

        for j in range(hbox.count()):
            child_item = hbox.itemAt(j)
            widget = child_item.widget()

            if isinstance(widget, QLabel):
                widget.setWordWrap(True)

# ========== описание ==========

top_layout = QVBoxLayout()

desc_versions = QLabel(t.ui.main_menu.description.title)
desc_versions.setAlignment(
    Qt.AlignmentFlag.AlignTop
)

logger.debug("версии: %s", " ".join(f"| {v} |" for v in (vslib.read_versions() or [])))
description = QLabel()
def set_desc_version(description: QLabel):
    current_text_version_selector = version_selector.currentText()
    logger.debug("ставим описание для версии %s", current_text_version_selector)
    if current_text_version_selector == "":
        description.setText(t.ui.main_menu.description.select_version)
    else:
        description.setText(
            vslib.read_versions()
            .get(current_text_version_selector, {"body": t.ui.main_menu.description.missing_version})
            .get("body", t.ui.main_menu.description.missing_description)
        )
    return description

description = set_desc_version(description)
description.setAlignment(
    Qt.AlignmentFlag.AlignCenter
)
version_selector.currentTextChanged.connect(lambda: set_desc_version(description))

top_layout.addWidget(desc_versions)
top_layout.addWidget(description, 1)

# ========== разделитель ==========

line = QFrame()
line.setFrameShape(QFrame.Shape.HLine)
line.setFrameShadow(QFrame.Shadow.Sunken)

# ========== нижняя часть =========

bottom_layout = QGridLayout()
bottom_layout.setSpacing(5)

progress_bar = QProgressBar()
progress_bar.setTextVisible(False)
progress_bar.setFixedWidth(280)
progress_bar.setFixedHeight(9)

info.setFont(QFont("Arial", 8))
info.setAlignment(
    Qt.AlignmentFlag.AlignCenter
)

def cancel_install():
    cancel_event.set()
    info_timer.stop()

    install_ui.on_info(t.info.install.cancellation)
    install_ui.on_waiting(False)
    install_delete_button.setEnabled(False)
    install_ui.reset_progress_bar()
    set_button_state("install")
    install_delete_button.setEnabled(True)
    install_ui.on_info(t.info.install.cancelled)

def delete_version():
    logger.debug("удаляем версию")

    version = version_selector.currentText()

    if question(t.info.delete.deleting_version, t.dialog.warning.delete_version(version=version)) and (
        not settings.value("double_check", True, type=bool)
        or question(
            t.dialog.warning.double_check,
            t.dialog.warning.all_files_will_be_deleted(version=version),
            is_warning=True,
            default_no=True)
            ):
        logger.debug("удаление версии с согласием")
        global thread, deleter

        if not delete.check(version, version_selector):
            return

        cancel_event.clear()
        set_button_state("cancel")

        thread = QThread()
        deleter = delete.Deleter(version, cancel_event)

        delete_ui.set_operation_enabled(False)

        deleter.moveToThread(thread)

        thread.started.connect(deleter.run)

        deleter.info.connect(delete_ui.on_info)
        deleter.is_waiting.connect(delete_ui.on_waiting)

        deleter.success.connect(delete_ui.on_success)

        deleter.error.connect(delete_ui.on_error)

        deleter.final.connect(delete_ui.clear_info)
        deleter.final.connect(delete_ui.reset_progress_bar)
        deleter.final.connect(on_version_changed)

        deleter.final.connect(
            lambda: delete_ui.set_operation_enabled(True)
        )

        deleter.final.connect(thread.quit)

        thread.start()
    else:
        logger.warning("пользователь отказался от удаления")
        delete_ui.on_refusal()

def check_updates_main():
    global thread, updater

    if not check_updates.check():
        return
    
    thread = QThread()
    updater = check_updates.Updater()

    update_ui.set_operation_enabled(False)

    updater.moveToThread(thread)

    thread.started.connect(updater.run)

    updater.info.connect(update_ui.on_info)
    updater.is_waiting.connect(install_ui.on_waiting)

    updater.success.connect(install_ui.on_success)

    updater.error.connect(update_ui.on_error)

    updater.final.connect(update_ui.clear_info)
    updater.final.connect(update_ui.reset_progress_bar)
    updater.final.connect(
        lambda: update_ui.set_operation_enabled(True)
    )
    updater.final.connect(on_version_changed)
    
    updater.final.connect(thread.quit)

    thread.start()

def install_version():
    global thread, installer

    version = version_selector.currentText()

    if not install.check(version, version_selector):
        return

    cancel_event.clear()
    set_button_state("cancel")

    thread = QThread()
    installer = install.Installer(version, cancel_event)

    install_ui.set_operation_enabled(False)

    installer.moveToThread(thread)

    thread.started.connect(installer.run)

    installer.progress.connect(progress_bar.setValue)
    installer.info.connect(install_ui.on_info)
    installer.is_waiting.connect(install_ui.on_waiting)

    installer.success.connect(install_ui.on_success)

    installer.error.connect(install_ui.on_error)

    installer.final.connect(install_ui.clear_info)
    installer.final.connect(install_ui.reset_progress_bar)
    installer.final.connect(on_version_changed)

    installer.final.connect(
        lambda: install_ui.set_operation_enabled(True)
    )

    installer.final.connect(thread.quit)

    thread.start()

def on_version_changed():
    logger.debug("меняем версию на %s", version_selector.currentText())
    installed_versions = vslib.read_versions()

    if version_selector.currentText() != "":

        install_delete_button.setEnabled(True)
        launch_button.setEnabled(True)

        if (current_version := installed_versions.get(version_selector.currentText(), False)) and \
            current_version["is_installed"]:
            set_button_state("delete")
        else:
            set_button_state("install")
    else:
        install_delete_button.setEnabled(False)
        launch_button.setEnabled(False)
        set_button_state("none")

def launch_version():
    version = version_selector.currentText()

    if not vslib.read_versions().get(version, {}).get("is_installed", False):
        QMessageBox.critical(window, t.common.error, t.dialog.error.launch.version_not_installed)
        return

    game = Path(settings.value("game_path", "")) / "versions" / version / f"last_light_leaving{sys_def.get_game_extension()}"

    if not game.exists():
        QMessageBox.critical(window, t.common.error, t.dialog.error.launch.file_not_found)
        return

    if os.name == "posix":
        try:
            mode = game.stat().st_mode
            if not (mode & stat.S_IXUSR):
                game.chmod(mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
        except OSError:
            QMessageBox.critical(window, t.common.error, t.dialog.error.launch.chmod)
            return

    process = QProcess(window)

    def on_finished():
        if settings.value("minimize_on_start_game", True, type=bool):
            window.showNormal()

    def on_error(_err):
        QMessageBox.critical(window, t.common.error, t.dialog.error.launch.game_startup_failed)

    process.finished.connect(on_finished)
    process.errorOccurred.connect(on_error)

    if os.name == "posix" and game.suffix.lower() == ".exe":
        process.start("wine", [str(game)])
    else:
        process.start(str(game))

    if not process.waitForStarted(3000):
        QMessageBox.critical(window, t.common.error, t.dialog.error.launch.game_startup_failed)
        return

    if settings.value("minimize_on_start_game", True, type=bool):
        window.showMinimized()

button_state = "install"
cancel_event = Event()

install_delete_button = QPushButton(t.ui.main_menu.button.install)
install_delete_button.clicked.connect(main_action)

launch_button.clicked.connect(launch_version)

update_button = QPushButton(t.ui.main_menu.button.check_updates)
update_button.clicked.connect(check_updates_main)

versions = upd_data.get_filtered_sorted_versions()

version_selector.currentTextChanged.connect(on_version_changed)

version_selector.setPlaceholderText(t.ui.main_menu.version_selector.select)
version_selector.setCurrentIndex(-1)
for version, is_installed in versions.items():
    version_selector.addItem(version)
    if is_installed: version_selector.setItemData(
        version_selector.count() - 1,
        QColor(version_selector.palette().color(QPalette.ColorRole.Base).darker(115)),
        Qt.ItemDataRole.BackgroundRole
        )
if len(versions.keys()) > 0: version_selector.setCurrentIndex(0)
on_version_changed()

bottom_layout.addWidget(install_delete_button, 1, 0)
bottom_layout.addWidget(launch_button, 1, 1)
bottom_layout.addWidget(update_button, 2, 0, 1, 2)
bottom_layout.addWidget(version_selector, 0, 0, 1, 2)
bottom_layout.addWidget(progress_bar, 3, 0, 1, 2)
bottom_layout.addWidget(info, 4, 0, 1, 2)

# ========== сборка ==========

logger.info("main: запуск")

main_layout.addLayout(main_menu_header_layout)

main_layout.addLayout(top_layout, 2)
main_layout.addWidget(line)
main_layout.addLayout(bottom_layout, 1)

window.show()

if settings.value("check_game_upd_on_start") == "true":
    check_updates_main()

sys.exit(app.exec())