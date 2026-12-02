import json
from pathlib import Path
from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QMainWindow
import sys

def _default_locales_dir() -> Path:
    if getattr(sys, 'frozen', False):
        base = Path(getattr(sys, '_MEIPASS', Path(sys.executable).parent))
    else:
        base = Path(__file__).resolve().parent
    return base / 'locales'

class TranslationString(str):
    def __call__(self, **kwargs) -> str:
        return self.format(**kwargs)

class LangNode:
    def __init__(
            self,
            data: dict,
            fallback: dict | None = None,
            path: str = ""):
        self._data = data
        self._fallback = fallback or {}
        self._path = path

    def __getattr__(self, key: str):
        current_path = f"{self._path}.{key}" if self._path else key

        value = self._data.get(key)
        fb_value = self._fallback.get(key) if isinstance(self._fallback, dict) else None

        target = value if value is not None else fb_value

        if target is None:
            return TranslationString(f"[{current_path}]")

        if isinstance(target, dict):
            return LangNode(
                value if isinstance(value, dict) else {},
                fb_value if isinstance(fb_value, dict) else {},
                current_path
            )

        return TranslationString(target)

class Translator:
    # main class
    def __init__(self, settings, locales_dir = None, default_lang: str = "en"):
        self._settings = settings
        self._locales_dir = Path(locales_dir) if locales_dir else _default_locales_dir()
        self._default_lang = default_lang
        self._fallback_data = self._load_json(default_lang)
        self._root = LangNode(self._fallback_data)
        self.set_language(
            self._settings.value("language", self._default_lang, type=str)
        )

    def _load_json(self, lang_code: str) -> dict:
        file_path = self._locales_dir / f"{lang_code}.json"
        if not file_path.exists():
            return {}
        with open(file_path, encoding="utf-8") as f:
            return json.load(f)

    def set_language(self, lang_code: str) -> None:
        if lang_code == self._default_lang:
            self._root = LangNode(self._fallback_data)
        else:
            target_data = self._load_json(lang_code)
            self._root = LangNode(target_data, fallback=self._fallback_data)

        self._settings.setValue("language", lang_code)
    
    def get_locales(self) -> list[str]:
        return [locale.name for locale in self._locales_dir.iterdir() if locale.is_file()]

    def __getattr__(self, key: str):
        return getattr(self._root, key)