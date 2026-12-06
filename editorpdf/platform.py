"""Diferencias entre sistemas (Windows, macOS, Linux)."""
from __future__ import annotations

import re
import sys

IS_WIN = sys.platform.startswith("win")
IS_MAC = sys.platform == "darwin"
SYSTEM_NAME = "Windows" if IS_WIN else "macOS" if IS_MAC else "el sistema"

_KEYS = ((re.compile(r"\bCtrl\b"), "⌘"), (re.compile(r"\bAlt\b"), "⌥"), (re.compile(r"\bSupr\b"), "⌫"),
         (re.compile(r"\bIntro\b"), "↩"))


def kb(text: str) -> str:
    """Adapta los atajos escritos en un texto de ayuda al teclado del sistema (en Mac: ⌘, ⌥…)."""
    if not IS_MAC or not text:
        return text
    for rx, rep in _KEYS:
        text = rx.sub(rep, text)
    return text
