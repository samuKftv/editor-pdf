"""Iconos vectoriales (Material Design Icons vía qtawesome) que siguen el tema."""
from __future__ import annotations

import weakref

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QIconEngine, QPainter, QPainterPath, QPixmap

from .theme import colors, theme

_bound: list[tuple[weakref.ref, str, str | None, str]] = []
_connected = False


HEADER = "@header"  # color especial: iconos sobre la banda corporativa de la cabecera


def icon(name: str, color: str | None = None) -> QIcon:
    import qtawesome as qta

    if color and color.startswith("tile:"):
        return tile(name, color[5:])
    color = _resolve(color)
    c = colors()
    full = name if "." in name else f"mdi6.{name}"
    disabled = c.muted
    if color == HEADER:
        color = c.header_text
        dis = QColor(c.header_text)
        dis.setAlpha(95)
        disabled = dis
    col = color or c.text
    try:
        return qta.icon(
            full,
            color=col,
            color_active=col,
            color_disabled=disabled,
            color_on=color or c.accent,
            color_on_active=color or c.accent,
        )
    except Exception:  # noqa: BLE001 - icono inexistente: devolvemos uno vacío
        return QIcon()


def bind(obj, name: str, color: str | None = None, setter: str = "setIcon"):
    """Asigna el icono a `obj` y lo vuelve a generar al cambiar el tema."""
    global _connected
    getattr(obj, setter)(icon(name, color))
    try:
        _bound.append((weakref.ref(obj), name, color, setter))
    except TypeError:
        return obj
    if not _connected:
        theme().changed.connect(_refresh)
        _connected = True
    return obj


def _refresh():
    alive = []
    for ref, name, color, setter in _bound:
        obj = ref()
        if obj is None:
            continue
        try:
            getattr(obj, setter)(icon(name, color))
            alive.append((ref, name, color, setter))
        except RuntimeError:  # objeto C++ ya destruido
            continue
    _bound[:] = alive


# ----------------------------------------------------------------------------- iconos de color
# Cada acción tiene un color propio (tono) para reconocerla de un vistazo. Se dan dos variantes:
# una para el tema claro y otra, más luminosa, para el oscuro.
TONES: dict[str, tuple[str, str]] = {
    "indigo": ("#383089", "#9d97f2"),
    "blue": ("#1d6ae5", "#62a3ff"),
    "sky": ("#0a8fc2", "#4cc7f0"),
    "teal": ("#13998c", "#59d3c5"),
    "green": ("#168a45", "#4fd486"),
    "amber": ("#d98300", "#ffc045"),
    "yellow": ("#c99400", "#ffd84d"),
    "orange": ("#e0570f", "#ff9455"),
    "red": ("#d62f3a", "#ff7a80"),
    "magenta": ("#c80e81", "#f170bf"),
    "purple": ("#7a3ce0", "#b48cff"),
    "slate": ("#4f5b6e", "#a5b0c2"),
    "word": ("#2b579a", "#6f9de6"),
    "excel": ("#1d7044", "#4fc27f"),
}


def _dark() -> bool:
    return colors().name == "dark"


def tone(name: str | None) -> str:
    """Color (hexadecimal) del tono `name` para el tema actual."""
    pair = TONES.get(name or "", TONES["slate"])
    return pair[1] if _dark() else pair[0]


def _resolve(color: str | None) -> str | None:
    if color and color.startswith("tone:"):
        return tone(color[5:])
    return color


class _TileEngine(QIconEngine):
    """Dibuja un icono dentro de un cuadrado redondeado del color de la acción.

    - Normal: fondo suave del color con el símbolo en color.
    - Activado (botón marcado): fondo sólido con el símbolo en blanco.
    - Desactivado: gris.
    """

    def __init__(self, name: str, tone_name: str):
        super().__init__()
        self.n, self.t = name, tone_name

    def clone(self):
        return _TileEngine(self.n, self.t)

    def paint(self, p: QPainter, rect, mode, state):
        c = colors()
        base = QColor(tone(self.t))
        r = QRectF(rect).adjusted(0.5, 0.5, -0.5, -0.5)
        side = min(r.width(), r.height())
        r = QRectF(r.center().x() - side / 2, r.center().y() - side / 2, side, side)
        if mode == QIcon.Disabled:
            bg = QColor(c.muted)
            bg.setAlphaF(0.14)
            fg = QColor(c.muted)
        elif state == QIcon.On:
            bg = base
            fg = QColor("#15132e" if _dark() else "#ffffff")
        else:
            bg = QColor(base)
            if mode == QIcon.Active:
                bg.setAlphaF(0.32 if _dark() else 0.2)
            else:
                bg.setAlphaF(0.22 if _dark() else 0.13)
            fg = base
        p.save()
        p.setRenderHint(QPainter.Antialiasing, True)
        path = QPainterPath()
        rad = side * 0.28
        path.addRoundedRect(r, rad, rad)
        p.fillPath(path, bg)
        p.restore()
        g = side * 0.62
        gr = QRectF(r.center().x() - g / 2, r.center().y() - g / 2, g, g).toAlignedRect()
        icon(self.n, fg.name()).paint(p, gr, Qt.AlignCenter, QIcon.Normal, QIcon.Off)

    def pixmap(self, size, mode, state):
        key = (size.width(), size.height(), int(mode.value), int(state.value), _dark())
        pm = _TILE_CACHE.get((self.n, self.t) + key)
        if pm is not None:
            return QPixmap(pm)
        pm = QPixmap(size)
        pm.fill(Qt.transparent)
        p = QPainter(pm)
        self.paint(p, pm.rect(), mode, state)
        p.end()
        if len(_TILE_CACHE) > 3000:
            _TILE_CACHE.clear()
        _TILE_CACHE[(self.n, self.t) + key] = pm
        return QPixmap(pm)


_TILE_CACHE: dict = {}


def tile(name: str, tone_name: str) -> QIcon:
    """Icono con fondo de color (para botones grandes, menú lateral y portada)."""
    return QIcon(_TileEngine(name, tone_name))


def bind_tile(obj, name: str, tone_name: str, setter: str = "setIcon"):
    """Como `bind`, pero con icono de color sobre fondo redondeado."""
    return bind(obj, name, f"tile:{tone_name}", setter)
