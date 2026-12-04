"""Ajustes persistentes y rutas de la aplicación."""
from __future__ import annotations

import getpass
import os
import sys
from pathlib import Path

from PySide6.QtCore import QSettings, QStandardPaths

from . import APP_ID, ORG_NAME

MAX_RECENT = 12


def resource_path(*parts: str) -> str:
    """Ruta a un recurso empaquetado (funciona con PyInstaller y en desarrollo)."""
    base = getattr(sys, "_MEIPASS", None)
    if base is None:
        base = Path(__file__).resolve().parent.parent
    return str(Path(base, "resources", *parts))


def data_dir() -> Path:
    """Carpeta de datos del usuario (firmas guardadas, certificados, etc.)."""
    loc = QStandardPaths.writableLocation(QStandardPaths.AppDataLocation)
    p = Path(loc) if loc else Path.home() / f".{APP_ID.lower()}"
    p.mkdir(parents=True, exist_ok=True)
    return p


def signatures_dir() -> Path:
    p = data_dir() / "firmas"
    p.mkdir(parents=True, exist_ok=True)
    return p


def tessdata_dir() -> str:
    return resource_path("tessdata")


class Settings:
    """Acceso tipado a QSettings."""

    def __init__(self):
        self._s = QSettings(ORG_NAME, APP_ID)

    # --- genérico -------------------------------------------------------
    def get(self, key: str, default=None, typ=None):
        if typ is None and default is not None:
            typ = type(default)
        val = self._s.value(key, default)
        if val is None:
            return default
        if typ is bool:
            if isinstance(val, str):
                return val.lower() in ("1", "true", "yes")
            return bool(val)
        if typ in (int, float, str):
            try:
                return typ(val)
            except (TypeError, ValueError):
                return default
        if typ is list:
            if isinstance(val, str):
                return [val] if val else []
            return list(val or [])
        return val

    def set(self, key: str, value):
        self._s.setValue(key, value)

    def sync(self):
        self._s.sync()

    # --- propiedades de uso frecuente ------------------------------------
    @property
    def theme(self) -> str:
        return self.get("ui/theme", "system")

    @theme.setter
    def theme(self, v: str):
        self.set("ui/theme", v)

    @property
    def author(self) -> str:
        default = ""
        try:
            default = getpass.getuser()
        except Exception:  # noqa: BLE001
            pass
        return self.get("annot/author", default) or default

    @author.setter
    def author(self, v: str):
        self.set("annot/author", v)

    @property
    def last_dir(self) -> str:
        d = self.get("files/last_dir", "")
        if d and os.path.isdir(d):
            return d
        docs = QStandardPaths.writableLocation(QStandardPaths.DocumentsLocation)
        return docs or str(Path.home())

    @last_dir.setter
    def last_dir(self, v: str):
        if v:
            self.set("files/last_dir", v if os.path.isdir(v) else os.path.dirname(v))

    def recent_files(self) -> list[str]:
        files = self.get("files/recent", [], list)
        return [f for f in files if isinstance(f, str)]

    def add_recent(self, path: str):
        path = os.path.abspath(path)
        files = [f for f in self.recent_files() if os.path.normcase(f) != os.path.normcase(path)]
        files.insert(0, path)
        self.set("files/recent", files[:MAX_RECENT])

    def remove_recent(self, path: str):
        files = [f for f in self.recent_files() if os.path.normcase(f) != os.path.normcase(path)]
        self.set("files/recent", files)

    def clear_recent(self):
        self.set("files/recent", [])


_settings: Settings | None = None


def settings() -> Settings:
    global _settings
    if _settings is None:
        _settings = Settings()
    return _settings
