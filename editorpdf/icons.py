"""Iconos vectoriales (Material Design Icons vía qtawesome) que siguen el tema."""
from __future__ import annotations

import weakref

from PySide6.QtGui import QIcon

from .theme import colors, theme

_bound: list[tuple[weakref.ref, str, str | None, str]] = []
_connected = False


def icon(name: str, color: str | None = None) -> QIcon:
    import qtawesome as qta

    c = colors()
    full = name if "." in name else f"mdi6.{name}"
    col = color or c.text
    try:
        return qta.icon(
            full,
            color=col,
            color_active=col,
            color_disabled=c.muted,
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
