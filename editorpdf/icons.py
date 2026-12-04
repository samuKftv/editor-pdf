"""Iconos vectoriales (Material Design Icons vía qtawesome) que siguen el tema."""
from __future__ import annotations

import weakref

from PySide6.QtGui import QIcon

from .theme import colors, theme

_bound: list[tuple[weakref.ref, str, str | None, str]] = []
_connected = False


HEADER = "@header"  # color especial: iconos sobre la banda corporativa de la cabecera


def icon(name: str, color: str | None = None) -> QIcon:
    import qtawesome as qta
    from PySide6.QtGui import QColor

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
