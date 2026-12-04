"""Editor de texto enriquecido incrustado sobre la página (editar/añadir texto, cuadros de texto)."""
from __future__ import annotations

from PySide6.QtCore import QEvent, QObject, QRectF, QSize, Qt, Signal
from PySide6.QtGui import (QColor, QFont, QFontDatabase, QPalette, QTextCharFormat, QTextCursor, QTextFormat,
                           QTextOption)
from PySide6.QtWidgets import QFrame, QGraphicsProxyWidget, QTextEdit

from ..ops.fonts import GENERIC_MONO, GENERIC_SERIF, FontChoice
from ..ops.text import Run

PROP_CHOICE = QTextFormat.UserProperty + 1
PT_TO_QT = 72.0 / 96.0  # tamaño en puntos PDF -> pointSize de Qt (1 unidad de escena = 1 pt)

_qt_family_cache: dict[str, str] = {}


def qt_family_for(choice: FontChoice) -> str:
    """Familia Qt que se parece a la fuente (registrando la incrustada si hace falta)."""
    key = choice.css_family
    if key in _qt_family_cache:
        return _qt_family_cache[key]
    fam = None
    if choice.data is not None:
        try:
            fid = QFontDatabase.addApplicationFontFromData(choice.data)
            fams = QFontDatabase.applicationFontFamilies(fid) if fid >= 0 else []
            fam = fams[0] if fams else None
        except Exception:  # noqa: BLE001
            fam = None
    if fam is None:
        if choice.generic == GENERIC_SERIF:
            fam = _first_available(["Times New Roman", "Liberation Serif", "DejaVu Serif", "Serif"])
        elif choice.generic == GENERIC_MONO:
            fam = _first_available(["Courier New", "Liberation Mono", "DejaVu Sans Mono", "Monospace"])
        else:
            fam = _first_available(["Arial", "Helvetica", "Liberation Sans", "DejaVu Sans", "Sans Serif"])
    _qt_family_cache[key] = fam
    return fam


def _first_available(names: list[str]) -> str:
    fams = set(QFontDatabase.families())
    for n in names:
        if n in fams:
            return n
    return names[0]


class _KeyFilter(QObject):
    def __init__(self, editor: "InlineTextEditor"):
        super().__init__(editor)
        self.editor = editor

    _FORMAT_KEYS = (Qt.Key_B, Qt.Key_I, Qt.Key_U)
    _ARROWS = {Qt.Key_Left: (-1, 0), Qt.Key_Right: (1, 0), Qt.Key_Up: (0, -1), Qt.Key_Down: (0, 1)}

    def _is_format_key(self, ev) -> bool:
        mods = ev.modifiers() & ~Qt.KeypadModifier
        return mods == Qt.ControlModifier and ev.key() in self._FORMAT_KEYS

    def eventFilter(self, obj, ev):
        if ev.type() == QEvent.ShortcutOverride and (self._is_format_key(ev) or ev.key() == Qt.Key_Escape or (
                ev.modifiers() & Qt.AltModifier and ev.key() in self._ARROWS)):
            ev.accept()  # que no los capture ningún atajo de la ventana
            return True
        if ev.type() == QEvent.KeyPress:
            if self._is_format_key(ev):
                {Qt.Key_B: self.editor.toggle_bold, Qt.Key_I: self.editor.toggle_italic,
                 Qt.Key_U: self.editor.toggle_underline}[ev.key()]()
                return True
            if ev.key() == Qt.Key_Escape:
                self.editor.cancelRequested.emit()
                return True
            if ev.key() in (Qt.Key_Return, Qt.Key_Enter) and ev.modifiers() & Qt.ControlModifier:
                self.editor.commitRequested.emit()
                return True
            if ev.modifiers() & Qt.AltModifier and ev.key() in self._ARROWS:
                # Alt + flechas: mover el párrafo (Mayús: 10 puntos)
                step = 10.0 if ev.modifiers() & Qt.ShiftModifier else 1.0
                dx, dy = self._ARROWS[ev.key()]
                self.editor.nudgeRequested.emit(dx * step, dy * step)
                return True
        return False


class InlineTextEditor(QTextEdit):
    """QTextEdit sin marco. Se coloca en la escena con un QGraphicsProxyWidget (escala con el zoom)."""

    commitRequested = Signal()
    cancelRequested = Signal()
    formatChanged = Signal()
    nudgeRequested = Signal(float, float)

    def __init__(self, background: QColor | None = None, wrap_width: float | None = None):
        super().__init__()
        self.setFrameShape(QFrame.NoFrame)
        self.setAcceptRichText(False)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.document().setDocumentMargin(0)
        self.setWordWrapMode(QTextOption.WrapAtWordBoundaryOrAnywhere)
        self.setLineWrapMode(QTextEdit.WidgetWidth if wrap_width else QTextEdit.NoWrap)
        pal = self.palette()
        bg = background or QColor(255, 255, 255)
        pal.setColor(QPalette.Base, bg)
        pal.setColor(QPalette.Text, QColor(0, 0, 0))
        pal.setColor(QPalette.Highlight, QColor(56, 48, 137, 95))  # índigo corporativo translúcido
        pal.setColor(QPalette.HighlightedText, QColor(0, 0, 0))
        self.setPalette(pal)
        self.setStyleSheet(f"QTextEdit {{ background: rgba({bg.red()},{bg.green()},{bg.blue()},{bg.alpha()});"
                           " border: none; padding: 0; color: black; }")
        self.choices: list[FontChoice] = []
        self.default_index = 0
        self.line_height = 1.2
        self._filter = _KeyFilter(self)
        self.installEventFilter(self._filter)
        self.currentCharFormatChanged.connect(lambda *_: self.formatChanged.emit())
        self.document().contentsChanged.connect(self._autosize)
        self._min_w = 20.0
        self._min_h = 12.0
        self._fixed_width = wrap_width
        # sin tamaño mínimo propio de QTextEdit: el área que recibe clics coincide con el texto visible
        self.setMinimumSize(1, 1)
        from ..spell import SpellHighlighter
        self._spell = SpellHighlighter(self.document())

    def contextMenuEvent(self, ev):
        from ..spell import add_spell_actions
        menu = self.createStandardContextMenu(ev.pos())
        add_spell_actions(menu, self, ev.pos())
        menu.setAttribute(Qt.WA_DeleteOnClose)
        menu.popup(ev.globalPos())

    # ------------------------------------------------------------------ contenido
    def choice_index(self, choice: FontChoice) -> int:
        for i, c in enumerate(self.choices):
            if c is choice or c.css_family == choice.css_family:
                return i
        self.choices.append(choice)
        return len(self.choices) - 1

    def make_format(self, choice: FontChoice, size: float, bold=False, italic=False, color=(0, 0, 0),
                    underline=False) -> QTextCharFormat:
        fmt = QTextCharFormat()
        f = QFont(qt_family_for(choice))
        f.setPointSizeF(max(size, 1.0) * PT_TO_QT)
        f.setBold(bold)
        f.setItalic(italic)
        f.setUnderline(underline)
        fmt.setFont(f)
        fmt.setForeground(QColor.fromRgbF(*[max(0.0, min(1.0, c)) for c in color[:3]]))
        fmt.setProperty(PROP_CHOICE, self.choice_index(choice))
        return fmt

    def set_paragraphs(self, paragraphs: list[list[Run]], default: Run | None = None):
        self.clear()
        cur = self.textCursor()
        first = True
        first_fmt = None
        last_fmt = None
        for para in paragraphs:
            if not first:
                cur.insertBlock()
            first = False
            para_fmt = None
            for run in para:
                fmt = self.make_format(run.choice, run.size, run.bold, run.italic, run.color, run.underline)
                if para_fmt is None:
                    para_fmt = fmt
                    # formato del párrafo: lo que se escriba al principio o tras borrarlo todo usa esta letra
                    cur.setBlockCharFormat(fmt)
                cur.insertText(run.text, fmt)
                last_fmt = fmt
                first_fmt = first_fmt or fmt
        if last_fmt is None and default is not None:
            last_fmt = self.make_format(default.choice, default.size, default.bold, default.italic, default.color)
        base = first_fmt or last_fmt
        if base is not None:
            # letra por defecto del documento = la del texto original (nunca la de la interfaz)
            self.document().setDefaultFont(base.font())
            cur.setBlockCharFormat(cur.blockCharFormat() if first_fmt else base)
        if last_fmt is not None:
            cur.setCharFormat(last_fmt)
            self.setCurrentCharFormat(last_fmt)
        self.setTextCursor(cur)
        self._autosize()

    def set_alignment_all(self, align: str):
        qa = {"left": Qt.AlignLeft, "center": Qt.AlignHCenter, "right": Qt.AlignRight,
              "justify": Qt.AlignJustify}.get(align, Qt.AlignLeft)
        cur = QTextCursor(self.document())
        cur.select(QTextCursor.Document)
        bf = cur.blockFormat()
        bf.setAlignment(qa)
        bf.setLineHeight(self.line_height * 100, 1)  # ProportionalHeight
        cur.mergeBlockFormat(bf)

    def paragraphs(self) -> list[list[Run]]:
        out: list[list[Run]] = []
        block = self.document().begin()
        while block.isValid():
            runs: list[Run] = []
            it = block.begin()
            while not it.atEnd():
                frag = it.fragment()
                if frag.isValid():
                    fmt = frag.charFormat()
                    idx = fmt.property(PROP_CHOICE)
                    try:
                        choice = self.choices[int(idx)]
                    except (TypeError, ValueError, IndexError):
                        choice = self.choices[self.default_index] if self.choices else FontChoice("sans-serif")
                    f = fmt.font()
                    size = (f.pointSizeF() / PT_TO_QT) if f.pointSizeF() > 0 else 12.0
                    col = fmt.foreground().color()
                    runs.append(Run(frag.text().replace(" ", " "), choice, round(size, 2),
                                    f.bold(), f.italic(), (col.redF(), col.greenF(), col.blueF()),
                                    f.underline()))
                it += 1
            out.append(runs)
            block = block.next()
        return out

    def plain(self) -> str:
        return self.toPlainText()

    def focus_editor(self):
        """Devuelve el foco del teclado al editor (p. ej. tras pulsar un botón del panel de formato)."""
        proxy = self.graphicsProxyWidget()
        if proxy is not None and proxy.scene() is not None:
            for view in proxy.scene().views():
                if view.isVisible():
                    view.setFocus(Qt.OtherFocusReason)
                    break
            proxy.setFocus(Qt.OtherFocusReason)
        self.setFocus(Qt.OtherFocusReason)

    # ------------------------------------------------------------------ formato de la selección
    def set_size(self, pt: float):
        fmt = QTextCharFormat()
        fmt.setFontPointSize(max(pt, 1.0) * PT_TO_QT)
        self._apply_to_selection_or_all(fmt)

    def set_bold(self, on: bool):
        fmt = QTextCharFormat()
        fmt.setFontWeight(QFont.Bold if on else QFont.Normal)
        self._apply_to_selection_or_all(fmt)

    def set_italic(self, on: bool):
        fmt = QTextCharFormat()
        fmt.setFontItalic(on)
        self._apply_to_selection_or_all(fmt)

    def set_underline(self, on: bool):
        fmt = QTextCharFormat()
        fmt.setFontUnderline(on)
        self._apply_to_selection_or_all(fmt)

    def toggle_bold(self):
        self.set_bold(not self.currentCharFormat().font().bold())

    def toggle_italic(self):
        self.set_italic(not self.currentCharFormat().font().italic())

    def toggle_underline(self):
        self.set_underline(not self.currentCharFormat().font().underline())

    def set_color(self, color: QColor):
        fmt = QTextCharFormat()
        fmt.setForeground(color)
        self._apply_to_selection_or_all(fmt)

    def set_choice(self, choice: FontChoice):
        fmt = QTextCharFormat()
        fmt.setFontFamilies([qt_family_for(choice)])
        fmt.setProperty(PROP_CHOICE, self.choice_index(choice))
        self._apply_to_selection_or_all(fmt)

    def _apply_to_selection_or_all(self, fmt: QTextCharFormat):
        cur = self.textCursor()
        if cur.hasSelection():
            cur.mergeCharFormat(fmt)
        else:
            whole = QTextCursor(self.document())
            whole.select(QTextCursor.Document)
            whole.mergeCharFormat(fmt)
        self.mergeCurrentCharFormat(fmt)
        self._autosize()
        self.formatChanged.emit()

    # ------------------------------------------------------------------ tamaño
    def minimumSizeHint(self):
        return QSize(1, 1)

    def sizeHint(self):
        return self.size()

    def set_min_size(self, w: float, h: float):
        self._min_w = w
        self._min_h = h
        self._autosize()

    def _autosize(self):
        doc = self.document()
        if self._fixed_width:
            doc.setTextWidth(self._fixed_width)
            w = self._fixed_width
        else:
            doc.setTextWidth(-1)
            w = max(self._min_w, doc.idealWidth() + 6)
        h = max(self._min_h, doc.size().height() + 2)
        self.resize(int(w + 1), int(h + 1))


class EditorProxy(QGraphicsProxyWidget):
    def __init__(self, editor: InlineTextEditor, parent_item, pos: QRectF):
        super().__init__(parent_item)
        self.setWidget(editor)
        self.setPos(pos.topLeft())
        self.setZValue(1000)
