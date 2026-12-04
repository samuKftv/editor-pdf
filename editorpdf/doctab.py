"""Pestaña de documento: visor + contexto que usan las herramientas."""
from __future__ import annotations

import pymupdf as fitz
from PySide6.QtCore import QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QApplication, QFrame, QHBoxLayout, QLabel, QPushButton, QToolButton, QVBoxLayout, QWidget

from . import icons
from .document import PdfDocument
from .ops.fonts import FontResolver
from .ops.text import PageText
from .settings import settings
from .toolstyle import tool_style
from .view.pdfview import PdfView


class InfoBar(QFrame):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("InfoBar")
        lay = QHBoxLayout(self)
        lay.setContentsMargins(12, 6, 8, 6)
        self.icon = QLabel()
        lay.addWidget(self.icon)
        self.label = QLabel()
        self.label.setWordWrap(True)
        lay.addWidget(self.label, 1)
        self.button = QPushButton()
        self.button.hide()
        lay.addWidget(self.button)
        close = QToolButton()
        close.setAutoRaise(True)
        close.setIconSize(QSize(14, 14))
        close.setToolTip("Cerrar aviso")
        icons.bind(close, "close")
        close.clicked.connect(self.hide)
        lay.addWidget(close)
        self.hide()
        self._cb = None
        self.button.clicked.connect(self._clicked)

    def show_message(self, text: str, icon_name: str = "information-outline", button: str | None = None, cb=None):
        self.label.setText(text)
        self.icon.setPixmap(icons.icon(icon_name).pixmap(18, 18))
        self._cb = cb
        if button:
            self.button.setText(button)
            self.button.show()
        else:
            self.button.hide()
        self.show()

    def _clicked(self):
        if self._cb:
            self._cb()


class DocumentTab(QWidget):
    """Implementa la interfaz de contexto que usan las herramientas (view/tools.py)."""

    titleChanged = Signal()

    def __init__(self, model: PdfDocument, win):
        super().__init__()
        self.model = model
        self.win = win
        self.style = tool_style()
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        self.infobar = InfoBar()
        lay.addWidget(self.infobar)
        self.view = PdfView(model)
        lay.addWidget(self.view, 1)
        self._text_cache: dict[int, PageText] = {}
        self._resolver: FontResolver | None = None
        model.pagesChanged.connect(self._pages_changed)
        model.structureChanged.connect(self._structure_changed)
        model.modifiedChanged.connect(lambda *_: self.titleChanged.emit())
        model.pathChanged.connect(lambda *_: self.titleChanged.emit())
        self._signature_warned = False

    # ------------------------------------------------------------------ caches
    def _pages_changed(self, pages):
        for p in pages:
            self._text_cache.pop(p, None)

    def _structure_changed(self):
        self._text_cache.clear()
        self._resolver = None
        tool = self.view.tool
        if tool is not None:
            tool.on_document_changed()

    def page_text(self, i: int) -> PageText:
        pt = self._text_cache.get(i)
        if pt is None:
            pt = PageText(self.model.doc.load_page(i))
            self._text_cache[i] = pt
        return pt

    def invalidate_text(self, i: int):
        self._text_cache.pop(i, None)

    def resolver(self) -> FontResolver:
        if self._resolver is None or self._resolver.doc is not self.model.doc:
            self._resolver = FontResolver(self.model.doc)
        return self._resolver

    # ------------------------------------------------------------------ propiedades
    @property
    def author(self) -> str:
        return settings().author

    def title_text(self) -> str:
        return self.model.title + (" •" if self.model.modified else "")

    # ------------------------------------------------------------------ interfaz para herramientas
    def status(self, msg: str):
        self.win.show_status(msg)

    def hint(self, msg: str):
        """Ayuda de la herramienta activa (línea de ayuda bajo los botones)."""
        self.win.task_area.set_hint(msg)

    def selection_changed(self, sel):
        self.win.on_selection_changed(self, sel)

    def text_selection_changed(self, has: bool):
        self.win.on_text_selection_changed(self, has)

    def finish_tool(self):
        self.win.set_tool("select")

    def follow_link(self, ln: dict):
        kind = ln.get("kind")
        if kind in (fitz.LINK_GOTO, fitz.LINK_NAMED) and ln.get("page", -1) >= 0:
            to = ln.get("to")
            self.view.go_to_page(ln["page"], pdf_y=to.y if to is not None else None)
        elif kind == fitz.LINK_URI and ln.get("uri"):
            self.win.open_external_link(ln["uri"])
        elif kind == fitz.LINK_GOTOR and ln.get("file"):
            self.win.show_status(f"Enlace a otro archivo: {ln['file']}")

    def edit_freetext(self, pno: int, xref: int):
        self.win.edit_freetext(self, pno, xref)

    def edit_annot_note(self, pno: int, xref: int):
        self.win.edit_annot_note(self, pno, xref)

    def show_properties(self):
        self.win.show_properties_panel(True)

    def copy_text(self, text: str):
        QApplication.clipboard().setText(text)
        self.win.show_status("Texto copiado al portapapeles.")

    def search_text(self, text: str):
        self.win.open_search(text)

    def sign_in_field(self, pno: int, name: str, rect):
        self.win.digital_sign(field=(pno, name, rect))

    def ask_text(self, title: str, label: str, text: str = ""):
        from .dialogs.basic import ask_text
        return ask_text(self.win, title, label, text)

    def ask_options(self):
        from .dialogs.basic import ask_options
        return ask_options(self.win)

    def ask_radio_group(self):
        from PySide6.QtWidgets import QInputDialog
        from .ops import forms as F
        groups = sorted({w.field_name for p in self.model.doc for w in (p.widgets() or [])
                         if w.field_type == fitz.PDF_WIDGET_TYPE_RADIOBUTTON})
        default = F.unique_name(self.model.doc, "Grupo")
        items = groups + [default] if default not in groups else groups
        name, ok = QInputDialog.getItem(self.win, "Botón de opción",
                                        "Grupo (los botones del mismo grupo se excluyen entre sí):",
                                        items, len(items) - 1, True)
        return name.strip() if ok and name.strip() else None

    def edit_field_props(self, pno: int, xref: int):
        self.win.edit_field_props(self, pno, xref)

    def sample_background(self, pno: int, local: QRectF) -> QColor:
        item = self.view.pages[pno]
        if item.pix is None or item.pix.isNull():
            return QColor(255, 255, 255)
        img = item.pix.toImage()
        sx = img.width() / max(item.pix_rect.width(), 1)
        sy = img.height() / max(item.pix_rect.height(), 1)
        samples = []
        for px, py in ((local.left() - 2, local.top() - 2), (local.right() + 2, local.top() - 2),
                       (local.left() - 2, local.bottom() + 2), (local.right() + 2, local.bottom() + 2)):
            x = int((px - item.pix_rect.left()) * sx)
            y = int((py - item.pix_rect.top()) * sy)
            if 0 <= x < img.width() and 0 <= y < img.height():
                samples.append(img.pixelColor(x, y))
        if not samples:
            return QColor(255, 255, 255)
        # el color más claro suele ser el fondo
        samples.sort(key=lambda c: c.lightness(), reverse=True)
        c = samples[0]
        return QColor(c.red(), c.green(), c.blue())

    def text_editor_changed(self, editor):
        self.win.on_text_editor(self, editor)

    def replace_image(self, pno: int, xref: int):
        self.win.replace_image(self, pno, xref)

    def save_image(self, xref: int):
        self.win.save_image(self, xref)

    # ------------------------------------------------------------------ utilidades
    def selected_or_current_pages(self) -> list[int]:
        return self.win.target_pages(self)
