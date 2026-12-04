"""Estilo actual de cada herramienta (colores, grosores, fuente…), persistente entre sesiones."""
from __future__ import annotations

from PySide6.QtCore import QObject, Signal
from PySide6.QtGui import QColor

from .settings import settings

DEFAULTS = {
    "highlight.color": "#ffd400",
    "underline.color": "#1e9e4a",
    "strike.color": "#e03131",
    "squiggly.color": "#2f6bed",
    "note.color": "#ffc400",
    "ink.color": "#383089",
    "ink.width": 2.0,
    "ink.opacity": 1.0,
    "shape.stroke": "#e03131",
    "shape.fill": "",
    "shape.width": 2.0,
    "shape.opacity": 1.0,
    "shape.dashed": False,
    "freetext.color": "#1f2328",
    "freetext.size": 12.0,
    "freetext.fill": "",
    "freetext.border": 0.0,
    "freetext.font": "helv",
    "text.family": "sans-serif",
    "text.size": 12.0,
    "text.color": "#000000",
    "text.bold": False,
    "text.italic": False,
    "whiteout.color": "#ffffff",
}

# Paleta rápida para los selectores de color
SWATCHES = ["#000000", "#5c5f66", "#ffffff", "#e03131", "#f76707", "#ffd400", "#1e9e4a", "#0ca678",
            "#2f6bed", "#1a3a8f", "#7048e8", "#d6336c"]
# Colores corporativos (índigo, turquesa y magenta) y sus tonos claros para resaltar
BRAND_SWATCHES = [("#383089", "Índigo corporativo"), ("#59bdb3", "Turquesa corporativo"),
                  ("#c80e81", "Magenta corporativo"), ("#9c96d8", "Índigo claro"),
                  ("#aee0db", "Turquesa claro"), ("#f2a5d3", "Magenta claro")]


def hex_to_rgb(h: str):
    if not h:
        return None
    c = QColor(h)
    return (c.redF(), c.greenF(), c.blueF())


def rgb_to_hex(rgb) -> str:
    if not rgb:
        return ""
    c = QColor.fromRgbF(*[max(0.0, min(1.0, float(v))) for v in rgb[:3]])
    return c.name()


class ToolStyle(QObject):
    changed = Signal(str)

    def __init__(self):
        super().__init__()
        self._values = {}
        s = settings()
        for k, v in DEFAULTS.items():
            self._values[k] = s.get(f"style/{k}", v, type(v))

    def get(self, key: str):
        return self._values.get(key, DEFAULTS.get(key))

    def set(self, key: str, value):
        if self._values.get(key) == value:
            return
        self._values[key] = value
        settings().set(f"style/{key}", value)
        self.changed.emit(key)

    def rgb(self, key: str):
        return hex_to_rgb(self.get(key))


_style: ToolStyle | None = None


def tool_style() -> ToolStyle:
    global _style
    if _style is None:
        _style = ToolStyle()
    return _style
