"""Panel de propiedades contextual (herramienta activa, comentario seleccionado o texto en edición)."""
from __future__ import annotations

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDoubleSpinBox, QFrame, QHBoxLayout, QLabel, QPlainTextEdit,
                               QPushButton, QScrollArea, QSlider, QToolButton, QVBoxLayout, QWidget)

from .. import icons
from ..ops.fonts import GENERIC_MONO, GENERIC_SANS, GENERIC_SERIF, PREFERRED_FAMILIES, SYSTEM_FONTS
from ..toolstyle import rgb_to_hex
from .colorbutton import ColorButton

TOOL_FIELDS = {
    "highlight": [("color", "Color", "highlight.color")],
    "underline": [("color", "Color", "underline.color")],
    "strike": [("color", "Color", "strike.color")],
    "squiggly": [("color", "Color", "squiggly.color")],
    "note": [("color", "Color del icono", "note.color")],
    "ink": [("color", "Color", "ink.color"), ("width", "Grosor", "ink.width"), ("opacity", "Opacidad", "ink.opacity")],
    "shape": [("color", "Color del borde", "shape.stroke"), ("color_none", "Relleno", "shape.fill"),
              ("width", "Grosor", "shape.width"), ("opacity", "Opacidad", "shape.opacity"),
              ("check", "Línea discontinua", "shape.dashed")],
    "freetext": [("color", "Color del texto", "freetext.color"), ("size", "Tamaño de letra", "freetext.size"),
                 ("font3", "Fuente", "freetext.font"), ("color_none", "Fondo", "freetext.fill"),
                 ("width", "Borde", "freetext.border")],
    "addtext": [("family", "Fuente", "text.family"), ("size", "Tamaño", "text.size"),
                ("color", "Color", "text.color"), ("check", "Negrita", "text.bold"),
                ("check", "Cursiva", "text.italic")],
    "whiteout": [("color", "Color de relleno", "whiteout.color")],
}

TOOL_TITLES = {
    "highlight": "Resaltar", "underline": "Subrayar", "strike": "Tachar", "squiggly": "Subrayado ondulado",
    "note": "Nota", "ink": "Dibujo a mano", "shape": "Forma", "freetext": "Cuadro de texto",
    "addtext": "Añadir texto", "whiteout": "Tapar zona",
}


def font_families() -> list[tuple[str, str]]:
    out = [(GENERIC_SANS, "Sans (Helvetica)"), (GENERIC_SERIF, "Serif (Times)"), (GENERIC_MONO, "Monoespaciada (Courier)")]
    fams = SYSTEM_FONTS.families()
    pref = [f for f in PREFERRED_FAMILIES if f in fams]
    rest = [f for f in fams if f not in pref]
    out += [(f, f) for f in pref] + [(f, f) for f in rest]
    return out


class _Row(QWidget):
    def __init__(self, label: str, widget: QWidget, stacked: bool = False):
        super().__init__()
        lay = QVBoxLayout(self) if stacked else QHBoxLayout(self)
        lay.setContentsMargins(0, 2, 0, 2)
        lab = QLabel(label)
        lay.addWidget(lab)
        if not stacked:
            lay.addStretch(1)
        lay.addWidget(widget)


def _clear_layout(lay):
    while lay.count():
        it = lay.takeAt(0)
        w = it.widget()
        if w is not None:
            w.hide()
            w.setParent(None)
            w.deleteLater()
        elif it.layout() is not None:
            _clear_layout(it.layout())
            it.layout().deleteLater()


class PropertiesPanel(QWidget):
    annotChanged = Signal(int, int, dict)     # página, xref, props
    annotDelete = Signal(int, int)
    closeRequested = Signal()

    def __init__(self, style, parent=None):
        super().__init__(parent)
        self.setObjectName("PropsPanel")
        self.style_model = style
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        head = QHBoxLayout()
        head.setContentsMargins(0, 0, 6, 0)
        self.title = QLabel("Propiedades")
        self.title.setObjectName("PanelTitle")
        head.addWidget(self.title)
        head.addStretch(1)
        close = QToolButton()
        close.setAutoRaise(True)
        icons.bind(close, "close")
        close.setIconSize(QSize(14, 14))
        close.setToolTip("Ocultar panel")
        close.clicked.connect(self.closeRequested)
        head.addWidget(close)
        outer.addLayout(head)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        self.body = QWidget()
        self.body_lay = QVBoxLayout(self.body)
        self.body_lay.setContentsMargins(12, 4, 12, 12)
        self.body_lay.setSpacing(6)
        scroll.setWidget(self.body)
        outer.addWidget(scroll, 1)
        self._editor = None
        self.show_empty()

    # ------------------------------------------------------------------ util
    def _clear(self):
        _clear_layout(self.body_lay)
        self._editor = None

    def _hint(self, text: str):
        lab = QLabel(text)
        lab.setObjectName("Hint")
        lab.setWordWrap(True)
        self.body_lay.addWidget(lab)

    def _subtitle(self, text: str):
        lab = QLabel(text.upper())
        lab.setObjectName("PanelSubtitle")
        self.body_lay.addWidget(lab)

    def show_empty(self):
        self._clear()
        self.title.setText("Propiedades")
        self._hint("Elige una herramienta para ajustar su color y estilo, o selecciona un comentario del "
                   "documento para modificarlo.")
        self.body_lay.addStretch(1)

    # ------------------------------------------------------------------ herramienta
    def show_tool(self, key: str):
        if key not in TOOL_FIELDS:
            self.show_empty()
            return
        self._clear()
        self.title.setText(TOOL_TITLES.get(key, "Propiedades"))
        self._subtitle("Estilo de la herramienta")
        for kind, label, skey in TOOL_FIELDS[key]:
            self.body_lay.addWidget(self._style_widget(kind, label, skey))
        self._hint("Los cambios se aplican a lo próximo que crees. Se recuerdan para la próxima vez.")
        self.body_lay.addStretch(1)

    def _style_widget(self, kind: str, label: str, key: str) -> QWidget:
        st = self.style_model
        if kind in ("color", "color_none"):
            b = ColorButton(st.get(key) or "", allow_none=(kind == "color_none"))
            b.colorChanged.connect(lambda c, k=key: st.set(k, c))
            return _Row(label, b)
        if kind == "width":
            sp = QDoubleSpinBox()
            sp.setRange(0.0 if key == "freetext.border" else 0.25, 30)
            sp.setSingleStep(0.5)
            sp.setDecimals(2)
            sp.setSuffix(" pt")
            sp.setValue(float(st.get(key)))
            sp.valueChanged.connect(lambda v, k=key: st.set(k, float(v)))
            return _Row(label, sp)
        if kind == "size":
            sp = QDoubleSpinBox()
            sp.setRange(4, 200)
            sp.setDecimals(1)
            sp.setSuffix(" pt")
            sp.setValue(float(st.get(key)))
            sp.valueChanged.connect(lambda v, k=key: st.set(k, float(v)))
            return _Row(label, sp)
        if kind == "opacity":
            sl = QSlider(Qt.Horizontal)
            sl.setRange(10, 100)
            sl.setValue(int(float(st.get(key)) * 100))
            sl.setFixedWidth(120)
            sl.valueChanged.connect(lambda v, k=key: st.set(k, v / 100.0))
            return _Row(label, sl)
        if kind == "check":
            cb = QCheckBox(label)
            cb.setChecked(bool(st.get(key)))
            cb.toggled.connect(lambda v, k=key: st.set(k, bool(v)))
            return cb
        if kind == "font3":
            cb = QComboBox()
            for val, text in (("helv", "Helvetica"), ("tiro", "Times"), ("cour", "Courier")):
                cb.addItem(text, val)
            cb.setCurrentIndex(max(0, cb.findData(st.get(key))))
            cb.currentIndexChanged.connect(lambda _i, c=cb, k=key: st.set(k, c.currentData()))
            return _Row(label, cb)
        if kind == "family":
            cb = QComboBox()
            for val, text in font_families():
                cb.addItem(text, val)
            cb.setCurrentIndex(max(0, cb.findData(st.get(key))))
            cb.currentIndexChanged.connect(lambda _i, c=cb, k=key: st.set(k, c.currentData()))
            return _Row(label, cb, stacked=True)
        return QWidget()

    # ------------------------------------------------------------------ anotación seleccionada
    def show_annot(self, page: int, xref: int, props: dict):
        from ..ops import annots as A
        import pymupdf as fitz
        self._clear()
        self.title.setText(props.get("type_name", "Comentario"))
        info = []
        if props.get("author"):
            info.append(f"Autor: {props['author']}")
        if props.get("date"):
            info.append(f"Modificado: {A.format_pdf_date(props['date'])}")
        info.append(f"Página {page + 1}")
        self._hint("\n".join(info))
        t = props.get("type")

        def emit(**kw):
            self.annotChanged.emit(page, xref, kw)

        self._subtitle("Apariencia")
        if t == fitz.PDF_ANNOT_FREE_TEXT:
            b = ColorButton(rgb_to_hex(props.get("text_color")) or "#000000")
            b.colorChanged.connect(lambda c: emit(text_color=QColor(c).getRgbF()[:3]))
            self.body_lay.addWidget(_Row("Color del texto", b))
            sp = QDoubleSpinBox()
            sp.setRange(4, 200)
            sp.setSuffix(" pt")
            sp.setValue(float(props.get("fontsize", 12)))
            sp.editingFinished.connect(lambda: emit(fontsize=float(sp.value())))
            self.body_lay.addWidget(_Row("Tamaño", sp))
            fb = ColorButton(rgb_to_hex(props.get("fill")) or "", allow_none=True)
            fb.colorChanged.connect(lambda c: emit(fill=QColor(c).getRgbF()[:3] if c else None))
            self.body_lay.addWidget(_Row("Fondo", fb))
        else:
            if t not in (fitz.PDF_ANNOT_STAMP,):
                b = ColorButton(rgb_to_hex(props.get("stroke")) or "#000000")
                b.colorChanged.connect(lambda c: emit(stroke=QColor(c).getRgbF()[:3]))
                self.body_lay.addWidget(_Row("Color", b))
            if t in (fitz.PDF_ANNOT_SQUARE, fitz.PDF_ANNOT_CIRCLE, fitz.PDF_ANNOT_POLYGON):
                fb = ColorButton(rgb_to_hex(props.get("fill")) or "", allow_none=True)
                fb.colorChanged.connect(lambda c: emit(fill=QColor(c).getRgbF()[:3] if c else None))
                self.body_lay.addWidget(_Row("Relleno", fb))
            if t in (fitz.PDF_ANNOT_SQUARE, fitz.PDF_ANNOT_CIRCLE, fitz.PDF_ANNOT_POLYGON, fitz.PDF_ANNOT_LINE,
                     fitz.PDF_ANNOT_INK, fitz.PDF_ANNOT_POLY_LINE):
                sp = QDoubleSpinBox()
                sp.setRange(0.25, 30)
                sp.setSingleStep(0.5)
                sp.setSuffix(" pt")
                sp.setValue(float(props.get("width", 1)))
                sp.editingFinished.connect(lambda: emit(width=float(sp.value())))
                self.body_lay.addWidget(_Row("Grosor", sp))
            sl = QSlider(Qt.Horizontal)
            sl.setRange(10, 100)
            sl.setFixedWidth(120)
            sl.setValue(int(float(props.get("opacity", 1)) * 100))
            sl.sliderReleased.connect(lambda: emit(opacity=sl.value() / 100.0))
            self.body_lay.addWidget(_Row("Opacidad", sl))
        if t != fitz.PDF_ANNOT_FREE_TEXT:
            self._subtitle("Comentario")
            ed = QPlainTextEdit(props.get("content", ""))
            ed.setPlaceholderText("Escribe un comentario…")
            ed.setFixedHeight(90)
            self.body_lay.addWidget(ed)
            save = QPushButton("Guardar comentario")
            save.clicked.connect(lambda: emit(content=ed.toPlainText()))
            self.body_lay.addWidget(save)
        self.body_lay.addSpacing(8)
        delete = QPushButton("Eliminar")
        icons.bind(delete, "delete-outline")
        delete.clicked.connect(lambda: self.annotDelete.emit(page, xref))
        self.body_lay.addWidget(delete)
        self.body_lay.addStretch(1)

    # ------------------------------------------------------------------ editor de texto
    def show_editor(self, editor, resolver_factory):
        self._clear()
        self._editor = editor
        self.title.setText("Formato de texto")
        self._hint("Selecciona parte del texto para cambiar solo esa parte; si no hay selección se cambia todo. "
                   "Ctrl+Intro o clic fuera para aplicar; Esc para cancelar.")
        fam = QComboBox()
        for val, text in font_families():
            fam.addItem(text, val)
        fam.setCurrentIndex(-1)
        fam.setPlaceholderText("(fuente original)")

        def set_family(_i):
            val = fam.currentData()
            if val is None:
                return
            fmt = editor.currentCharFormat()
            choice = resolver_factory().for_family(val, fmt.font().bold(), fmt.font().italic())
            editor.set_choice(choice)
            editor.setFocus()

        fam.activated.connect(set_family)
        self.body_lay.addWidget(_Row("Fuente", fam, stacked=True))
        size = QDoubleSpinBox()
        size.setRange(4, 200)
        size.setDecimals(1)
        size.setSuffix(" pt")
        cur_size = editor.currentCharFormat().font().pointSizeF() / (72 / 96) if editor.currentCharFormat().font().pointSizeF() > 0 else 12
        size.setValue(cur_size)
        size.editingFinished.connect(lambda: (editor.set_size(size.value()), editor.setFocus()))
        self.body_lay.addWidget(_Row("Tamaño", size))
        row = QHBoxLayout()
        bold = QToolButton()
        icons.bind(bold, "format-bold")
        bold.setCheckable(True)
        bold.setToolTip("Negrita (Ctrl+B)")
        italic = QToolButton()
        icons.bind(italic, "format-italic")
        italic.setCheckable(True)
        italic.setToolTip("Cursiva (Ctrl+I)")
        under = QToolButton()
        icons.bind(under, "format-underline")
        under.setCheckable(True)
        under.setToolTip("Subrayado (Ctrl+U)")
        color = ColorButton(editor.currentCharFormat().foreground().color().name())
        for b in (bold, italic, under):
            b.setAutoRaise(True)
            b.setIconSize(QSize(18, 18))
            row.addWidget(b)
        row.addStretch(1)
        row.addWidget(color)
        holder = QWidget()
        holder.setLayout(row)
        self.body_lay.addWidget(holder)
        bold.toggled.connect(lambda v: (editor.set_bold(v), editor.setFocus()))
        italic.toggled.connect(lambda v: (editor.set_italic(v), editor.setFocus()))
        under.toggled.connect(lambda v: (editor.set_underline(v), editor.setFocus()))
        color.colorChanged.connect(lambda c: (editor.set_color(QColor(c)), editor.setFocus()))

        def sync():
            if self._editor is not editor:
                return
            f = editor.currentCharFormat().font()
            for w, v in ((bold, f.bold()), (italic, f.italic()), (under, f.underline())):
                w.blockSignals(True)
                w.setChecked(v)
                w.blockSignals(False)
            size.blockSignals(True)
            if f.pointSizeF() > 0:
                size.setValue(f.pointSizeF() / (72 / 96))
            size.blockSignals(False)
            color.set_color(editor.currentCharFormat().foreground().color().name())

        editor.formatChanged.connect(sync)
        sync()
        apply_btn = QPushButton("Aplicar cambios")
        apply_btn.setProperty("primary", True)
        apply_btn.clicked.connect(editor.commitRequested)
        cancel_btn = QPushButton("Cancelar")
        cancel_btn.clicked.connect(editor.cancelRequested)
        self.body_lay.addSpacing(8)
        self.body_lay.addWidget(apply_btn)
        self.body_lay.addWidget(cancel_btn)
        self.body_lay.addStretch(1)
        # atajos de formato dentro del editor
        from PySide6.QtGui import QKeySequence, QShortcut
        for seq, btn in (("Ctrl+B", bold), ("Ctrl+I", italic), ("Ctrl+U", under)):
            sc = QShortcut(QKeySequence(seq), editor)
            sc.setContext(Qt.WidgetShortcut)
            sc.activated.connect(btn.toggle)
