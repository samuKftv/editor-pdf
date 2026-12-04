"""Corrector ortográfico en español (diccionario de LibreOffice, sin conexión).

El diccionario se carga en segundo plano al arrancar; mientras tanto no se marca nada.
"""
from __future__ import annotations

import re
import threading

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtGui import QAction, QColor, QFont, QSyntaxHighlighter, QTextCharFormat, QTextCursor

from .settings import resource_path, settings

WORD_RE = re.compile(r"[A-Za-zÁÉÍÓÚÜÑáéíóúüñ]+")


class Speller(QObject):
    ready = Signal()
    changed = Signal()   # activado/desactivado o palabra añadida: volver a revisar

    def __init__(self):
        super().__init__()
        self._dict = None
        self._started = False
        self._cache: dict[str, bool] = {}
        self._user: set[str] = set(w.lower() for w in settings().get("spell/words", [], list))
        self._ignored: set[str] = set()

    # ------------------------------------------------------------------ carga
    def start(self):
        if self._started:
            return
        self._started = True
        threading.Thread(target=self._load, name="corrector", daemon=True).start()

    def _load(self):
        try:
            from spylls.hunspell import Dictionary
            self._dict = Dictionary.from_files(resource_path("dict", "es_ES"))
        except Exception:  # noqa: BLE001 - sin diccionario, el corrector queda desactivado
            self._dict = None
            return
        self.ready.emit()

    @property
    def available(self) -> bool:
        return self._dict is not None

    @property
    def enabled(self) -> bool:
        return bool(settings().get("spell/enabled", True, bool))

    def set_enabled(self, on: bool):
        settings().set("spell/enabled", bool(on))
        self.changed.emit()

    # ------------------------------------------------------------------ consulta
    def is_correct(self, word: str) -> bool:
        if not self.available or not self.enabled:
            return True
        if len(word) <= 1 or word.isupper() or any(ch.isdigit() for ch in word):
            return True   # siglas (CIFP, ESO…), números, letras sueltas
        low = word.lower()
        if low in self._user or low in self._ignored:
            return True
        ok = self._cache.get(word)
        if ok is None:
            try:
                ok = bool(self._dict.lookup(word))
            except Exception:  # noqa: BLE001
                ok = True
            self._cache[word] = ok
        return ok

    def suggestions(self, word: str, limit: int = 6) -> list[str]:
        if not self.available:
            return []
        out = []
        try:
            for s in self._dict.suggest(word):
                if s not in out:
                    out.append(s)
                if len(out) >= limit:
                    break
        except Exception:  # noqa: BLE001
            pass
        return out

    def add_word(self, word: str):
        self._user.add(word.lower())
        settings().set("spell/words", sorted(self._user))
        self.changed.emit()

    def ignore(self, word: str):
        self._ignored.add(word.lower())
        self.changed.emit()


SPELL = Speller()


class SpellHighlighter(QSyntaxHighlighter):
    """Subraya en rojo ondulado las palabras desconocidas (no cambia el formato real del texto)."""

    def __init__(self, document):
        super().__init__(document)
        self._fmt = QTextCharFormat()
        self._fmt.setUnderlineStyle(QTextCharFormat.SpellCheckUnderline)
        self._fmt.setUnderlineColor(QColor("#e0263a"))
        SPELL.ready.connect(self.rehighlight, Qt.QueuedConnection)
        SPELL.changed.connect(self.rehighlight)
        SPELL.start()

    def highlightBlock(self, text: str):
        if not SPELL.available or not SPELL.enabled:
            return
        for m in WORD_RE.finditer(text):
            if not SPELL.is_correct(m.group(0)):
                self.setFormat(m.start(), m.end() - m.start(), self._fmt)


def word_under(edit, pos) -> QTextCursor | None:
    """Cursor que selecciona la palabra bajo la posición `pos` (coordenadas del widget)."""
    cur = edit.cursorForPosition(pos)
    block = cur.block()
    col = cur.position() - block.position()
    for m in WORD_RE.finditer(block.text()):
        if m.start() <= col <= m.end():
            c = QTextCursor(block)
            c.setPosition(block.position() + m.start())
            c.setPosition(block.position() + m.end(), QTextCursor.KeepAnchor)
            return c
    return None


def add_spell_actions(menu, edit, pos):
    """Añade al principio del menú contextual las sugerencias para la palabra bajo el ratón."""
    if not SPELL.available or not SPELL.enabled:
        return
    cur = word_under(edit, pos)
    if cur is None:
        return
    word = cur.selectedText()
    if SPELL.is_correct(word):
        return
    first = menu.actions()[0] if menu.actions() else None
    sugg = SPELL.suggestions(word)
    acts = []
    if not sugg:
        a = QAction("(sin sugerencias)", menu)
        a.setEnabled(False)
        acts.append(a)
    for s in sugg:
        a = QAction(s, menu)
        f = QFont(a.font())
        f.setBold(True)
        a.setFont(f)

        def repl(_=False, c=QTextCursor(cur), s=s):
            c.insertText(s)
        a.triggered.connect(repl)
        acts.append(a)
    add = QAction(f"Añadir «{word}» al diccionario", menu)
    add.triggered.connect(lambda: SPELL.add_word(word))
    ign = QAction("Ignorar esta palabra", menu)
    ign.triggered.connect(lambda: SPELL.ignore(word))
    acts += [add, ign]
    for a in acts:
        menu.insertAction(first, a)
    menu.insertSeparator(first)


def _make_plain_class():
    from PySide6.QtWidgets import QPlainTextEdit

    class SpellPlainTextEdit(QPlainTextEdit):
        """QPlainTextEdit con corrector ortográfico (notas, campos de varias líneas…)."""

        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            self._spell = SpellHighlighter(self.document())

        def contextMenuEvent(self, ev):
            menu = self.createStandardContextMenu(ev.pos())
            add_spell_actions(menu, self, ev.pos())
            menu.setAttribute(Qt.WA_DeleteOnClose)
            menu.popup(ev.globalPos())

    return SpellPlainTextEdit


SpellPlainTextEdit = _make_plain_class()
