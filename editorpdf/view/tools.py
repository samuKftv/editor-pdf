"""Herramientas interactivas del visor."""
from __future__ import annotations

import math
from dataclasses import dataclass

import pymupdf as fitz
from PySide6.QtCore import QEvent, QObject, QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QBrush, QColor, QCursor, QImage, QKeySequence, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import (QApplication, QGraphicsEllipseItem, QGraphicsItem, QGraphicsLineItem,
                               QGraphicsPathItem, QGraphicsPixmapItem, QGraphicsProxyWidget, QGraphicsRectItem,
                               QGraphicsSimpleTextItem, QLineEdit, QMenu, QPlainTextEdit, QTextEdit)

from ..ops import annots as A
from ..ops import forms as F
from ..ops import images as IM
from ..ops import text as T
from ..theme import BRAND_INDIGO, BRAND_MAGENTA, colors
from ..widgets.inline_editor import EditorProxy, InlineTextEditor
from .pdfview import ToolEvent, cosmetic_pen

HANDLE = 7.0  # px en pantalla
DRAG_THRESHOLD = 3.0


@dataclass
class Selection:
    kind: str          # 'annot' | 'image' | 'field'
    page: int
    xref: int
    rect: fitz.Rect    # sin rotar
    resizable: bool = True


def _accent(alpha: int = 255) -> QColor:
    c = QColor(colors().accent)
    c.setAlpha(alpha)
    return c


class RubberBand(QGraphicsRectItem):
    def __init__(self, parent):
        super().__init__(parent)
        self.setPen(cosmetic_pen(_accent(), 1.2, Qt.DashLine))
        self.setBrush(QBrush(_accent(30)))
        self.setZValue(500)


class SelectionOverlay(QGraphicsItem):
    """Rectángulo de selección con tiradores para mover/redimensionar."""

    def __init__(self, parent, rect: QRectF, resizable: bool = True):
        super().__init__(parent)
        self._rect = QRectF(rect)
        self.resizable = resizable
        self.setZValue(600)

    def set_rect(self, r: QRectF):
        self.prepareGeometryChange()
        self._rect = QRectF(r).normalized()
        self.update()

    def rect(self) -> QRectF:
        return QRectF(self._rect)

    def _hs(self) -> float:
        view = self.scene().views()[0] if self.scene() and self.scene().views() else None
        z = view.zoom if view is not None and hasattr(view, "zoom") else 1.0
        return HANDLE / max(z, 0.01)

    def boundingRect(self) -> QRectF:
        m = self._hs() * 1.5 + 2
        return self._rect.adjusted(-m, -m, m, m)

    def handle_rects(self) -> list[QRectF]:
        r = self._rect
        s = self._hs()
        pts = [r.topLeft(), QPointF(r.center().x(), r.top()), r.topRight(), QPointF(r.right(), r.center().y()),
               r.bottomRight(), QPointF(r.center().x(), r.bottom()), r.bottomLeft(),
               QPointF(r.left(), r.center().y())]
        return [QRectF(p.x() - s / 2, p.y() - s / 2, s, s) for p in pts]

    def handle_at(self, p: QPointF):
        if self.resizable:
            for i, hr in enumerate(self.handle_rects()):
                if hr.adjusted(-2, -2, 2, 2).contains(p):
                    return i
        if self._rect.adjusted(-2, -2, 2, 2).contains(p):
            return "move"
        return None

    def paint(self, painter: QPainter, option, widget=None):
        painter.setPen(cosmetic_pen(_accent(), 1.3, Qt.DashLine))
        painter.setBrush(Qt.NoBrush)
        painter.drawRect(self._rect)
        if self.resizable:
            painter.setPen(cosmetic_pen(_accent(), 1.2))
            painter.setBrush(QColor("#ffffff"))
            for hr in self.handle_rects():
                painter.drawRect(hr)


HANDLE_CURSORS = {0: Qt.SizeFDiagCursor, 4: Qt.SizeFDiagCursor, 2: Qt.SizeBDiagCursor, 6: Qt.SizeBDiagCursor,
                  1: Qt.SizeVerCursor, 5: Qt.SizeVerCursor, 3: Qt.SizeHorCursor, 7: Qt.SizeHorCursor,
                  "move": Qt.SizeAllCursor}


def resize_rect(orig: QRectF, handle, delta: QPointF, keep_ratio: bool = False) -> QRectF:
    r = QRectF(orig)
    if handle == "move":
        r.translate(delta)
        return r
    if handle in (0, 6, 7):
        r.setLeft(orig.left() + delta.x())
    if handle in (2, 3, 4):
        r.setRight(orig.right() + delta.x())
    if handle in (0, 1, 2):
        r.setTop(orig.top() + delta.y())
    if handle in (4, 5, 6):
        r.setBottom(orig.bottom() + delta.y())
    r = r.normalized()
    if keep_ratio and orig.width() > 0 and orig.height() > 0 and handle in (0, 2, 4, 6):
        ratio = orig.width() / orig.height()
        if r.width() / max(r.height(), 0.01) > ratio:
            w = r.height() * ratio
            if handle in (0, 6):
                r.setLeft(r.right() - w)
            else:
                r.setRight(r.left() + w)
        else:
            h = r.width() / ratio
            if handle in (0, 2):
                r.setTop(r.bottom() - h)
            else:
                r.setBottom(r.top() + h)
    if r.width() < 4:
        r.setWidth(4)
    if r.height() < 4:
        r.setHeight(4)
    return r


# =========================================================================== base
class Tool:
    name = "tool"
    pans = False
    hint = ""

    def __init__(self, ctx):
        self.ctx = ctx
        self.view = ctx.view
        self._items: list[QGraphicsItem] = []

    @property
    def model(self):
        return self.ctx.model

    def cursor(self):
        return QCursor(Qt.ArrowCursor)

    def activate(self):
        if self.hint:
            self.ctx.hint(self.hint)

    def deactivate(self):
        self.clear_items()

    def press(self, te: ToolEvent) -> bool:
        return False

    def move(self, te: ToolEvent) -> bool:
        return False

    def release(self, te: ToolEvent) -> bool:
        return False

    def double_click(self, te: ToolEvent) -> bool:
        return False

    def hover(self, te: ToolEvent):
        pass

    def key_press(self, ev) -> bool:
        if ev.key() == Qt.Key_Escape:
            self.cancel()
            return True
        return False

    def context_menu(self, te: ToolEvent, gpos) -> bool:
        return False

    def cancel(self):
        self.clear_items()

    def on_view_changed(self):
        pass

    def on_document_changed(self):
        """El documento se recargó (deshacer, etc.): soltar referencias."""
        self.clear_items()

    # -- utilidades
    def page(self, i: int) -> fitz.Page:
        return self.model.doc.load_page(i)

    def add_item(self, page: int, item: QGraphicsItem) -> QGraphicsItem:
        item.setParentItem(self.view.pages[page])
        self._items.append(item)
        return item

    def remove_item(self, item: QGraphicsItem | None):
        if item is None:
            return
        try:
            if item in self._items:
                self._items.remove(item)
            sc = item.scene()
            if sc is not None:
                sc.removeItem(item)
        except RuntimeError:
            pass

    def clear_items(self):
        for it in list(self._items):
            self.remove_item(it)
        self._items = []

    def set_cursor(self, shape):
        self.view.viewport().setCursor(shape)

    def edit(self, label: str, pages: list[int] | None = None, structural: bool = False):
        return self.model.edit(label, pages=pages, structural=structural)


# =========================================================================== selección de texto
class TextSelection:
    def __init__(self, tool: Tool):
        self.tool = tool
        self.page = -1
        self.anchor = None
        self.a = None
        self.b = None

    def clear(self):
        self.page = -1
        self.a = self.b = self.anchor = None
        self.tool.view.set_selection_marks({})
        self.tool.ctx.text_selection_changed(False)

    def has(self) -> bool:
        return self.page >= 0 and self.a is not None and self.b is not None and self.a != self.b

    def start(self, page: int, pt: fitz.Point, mode: str = "char", extend: bool = False) -> bool:
        pt_text = self.tool.ctx.page_text(page)
        if pt_text.empty:
            return False
        c = pt_text.caret_at(pt)
        if c is None:
            return False
        if extend and self.page == page and self.anchor is not None:
            self.a, self.b = min(self.anchor, c), max(self.anchor, c)
        elif mode == "word":
            self.a, self.b = pt_text.word_range(min(c, len(pt_text.chars) - 1))
            self.anchor = self.a
        elif mode == "line":
            self.a, self.b = pt_text.line_range(min(c, len(pt_text.chars) - 1))
            self.anchor = self.a
        else:
            self.anchor = c
            self.a = self.b = c
        self.page = page
        self._show()
        return True

    def update(self, pt: fitz.Point):
        if self.page < 0 or self.anchor is None:
            return
        c = self.tool.ctx.page_text(self.page).caret_at(pt)
        if c is None:
            return
        self.a, self.b = min(self.anchor, c), max(self.anchor, c)
        self._show()

    def select_all(self, page: int):
        pt_text = self.tool.ctx.page_text(page)
        if pt_text.empty:
            return
        self.page = page
        self.anchor = 0
        self.a, self.b = 0, len(pt_text.chars)
        self._show()

    def rects(self) -> list[fitz.Rect]:
        if not self.has():
            return []
        return self.tool.ctx.page_text(self.page).line_rects(self.a, self.b)

    def text(self) -> str:
        if not self.has():
            return ""
        return self.tool.ctx.page_text(self.page).text(self.a, self.b)

    def _show(self):
        view = self.tool.view
        marks = {self.page: [view.pdf_rect_to_local(self.page, r) for r in self.rects()]} if self.has() else {}
        view.set_selection_marks(marks)
        self.tool.ctx.text_selection_changed(self.has())


# =========================================================================== mano
class HandTool(Tool):
    name = "hand"
    pans = True
    hint = "Arrastra para desplazarte por el documento."

    def cursor(self):
        return QCursor(Qt.OpenHandCursor)


# =========================================================================== seleccionar
class SelectTool(Tool):
    name = "select"
    hint = "Selecciona texto, comentarios o rellena campos. Doble clic para editar."

    def __init__(self, ctx):
        super().__init__(ctx)
        self.textsel = TextSelection(self)
        self.sel: Selection | None = None
        self.overlay: SelectionOverlay | None = None
        self.drag = None
        self._click_count_time = 0
        self._field_proxy = None
        self._pending_link = None
        self._text_drag = False

    # -- selección de objetos
    def select(self, sel: Selection | None):
        self.remove_item(self.overlay)
        self.overlay = None
        self.sel = sel
        if sel is not None:
            local = self.view.pdf_rect_to_local(sel.page, sel.rect)
            self.overlay = self.add_item(sel.page, SelectionOverlay(None, local, sel.resizable))
        self.ctx.selection_changed(sel)

    def refresh_selection(self):
        """Tras un cambio externo (panel de propiedades) se recalcula el rectángulo."""
        if self.sel is None:
            return
        page = self.page(self.sel.page)
        a = A.find_annot(page, self.sel.xref) if self.sel.kind == "annot" else None
        if a is None:
            self.select(None)
            return
        self.select(Selection("annot", self.sel.page, a.xref, fitz.Rect(a.rect), A.can_transform(a)))

    def deactivate(self):
        self._close_field_editor(commit=True)
        self.textsel.clear()
        self.select(None)
        super().deactivate()

    def on_document_changed(self):
        self.overlay = None
        self._items = [i for i in self._items if i.scene() is not None]
        super().on_document_changed()
        self.sel = None
        self.ctx.selection_changed(None)
        self.textsel.clear()

    # -- eventos
    def hover(self, te: ToolEvent):
        if te.page < 0:
            self.set_cursor(Qt.ArrowCursor)
            return
        if self.overlay is not None and self.sel and self.sel.page == te.page:
            h = self.overlay.handle_at(te.local)
            if h is not None and self.sel.resizable:
                self.set_cursor(HANDLE_CURSORS.get(h, Qt.ArrowCursor))
                return
        page = self.page(te.page)
        if F.widget_at(page, te.pdf) is not None:
            self.set_cursor(Qt.PointingHandCursor)
            return
        if A.annot_at(page, te.pdf) is not None:
            self.set_cursor(Qt.PointingHandCursor)
            return
        for ln in page.get_links():
            if fitz.Rect(ln["from"]).contains(te.pdf):
                self.set_cursor(Qt.PointingHandCursor)
                self.ctx.status(_link_label(ln))
                return
        if self.ctx.page_text(te.page).is_over_text(te.pdf):
            self.set_cursor(Qt.IBeamCursor)
        else:
            self.set_cursor(Qt.ArrowCursor)

    def press(self, te: ToolEvent) -> bool:
        if te.button != Qt.LeftButton:
            return False
        if self._field_proxy is not None:
            if self._field_proxy.sceneBoundingRect().contains(te.scene):
                return False
            self._close_field_editor(commit=True)
        self.view.setFocus()
        if te.page < 0:
            self.textsel.clear()
            self.select(None)
            return True
        page = self.page(te.page)
        # 1) tiradores de la selección actual
        if self.overlay is not None and self.sel and self.sel.page == te.page:
            h = self.overlay.handle_at(te.local)
            if h is not None:
                annot = A.find_annot(page, self.sel.xref)
                if annot is not None and A.can_transform(annot):
                    self.drag = {"mode": "transform", "handle": h, "start": QPointF(te.local),
                                 "orig": self.overlay.rect(), "moved": False}
                    return True
        # 2) campos de formulario
        w = F.widget_at(page, te.pdf)
        if w is not None:
            self.textsel.clear()
            self.select(None)
            self._activate_field(te.page, w, te)
            return True
        # 3) anotaciones
        annot = A.annot_at(page, te.pdf)
        if annot is not None:
            self.textsel.clear()
            self.select(Selection("annot", te.page, annot.xref, fitz.Rect(annot.rect), A.can_transform(annot)))
            if A.can_transform(annot):
                self.drag = {"mode": "transform", "handle": "move", "start": QPointF(te.local),
                             "orig": self.overlay.rect(), "moved": False}
            return True
        self.select(None)
        # 4) enlaces
        for ln in page.get_links():
            if fitz.Rect(ln["from"]).contains(te.pdf):
                self._pending_link = (ln, QPointF(te.local))
                return True
        # 5) texto
        extend = bool(te.modifiers & Qt.ShiftModifier)
        if self.textsel.start(te.page, te.pdf, "char", extend):
            self._text_drag = True
        else:
            self.textsel.clear()
        return True

    def move(self, te: ToolEvent) -> bool:
        if self.drag is not None and self.sel is not None:
            ev = self.view.make_event_for_page(te.qevent, self.sel.page)
            delta = ev.local - self.drag["start"]
            if not self.drag["moved"] and math.hypot(delta.x(), delta.y()) * self.view.zoom < DRAG_THRESHOLD:
                return True
            self.drag["moved"] = True
            keep = bool(te.modifiers & Qt.ShiftModifier)
            self.overlay.set_rect(resize_rect(self.drag["orig"], self.drag["handle"], delta, keep))
            return True
        if self._text_drag and self.textsel.page >= 0:
            ev = self.view.make_event_for_page(te.qevent, self.textsel.page)
            self.textsel.update(ev.pdf)
            return True
        if self._pending_link is not None:
            return True
        return False

    def release(self, te: ToolEvent) -> bool:
        if self.drag is not None and self.sel is not None:
            drag, self.drag = self.drag, None
            if drag["moved"]:
                new_local = self.overlay.rect()
                new_pdf = self.view.local_rect_to_pdf(self.sel.page, new_local)
                pno = self.sel.page
                with self.edit("Mover/redimensionar comentario", pages=[pno]):
                    annot = A.transform_annot(self.page(pno), self.sel.xref, new_pdf)
                if annot is not None:
                    a2 = A.find_annot(self.page(pno), annot.xref)
                    if a2 is not None:
                        self.select(Selection("annot", pno, a2.xref, fitz.Rect(a2.rect), True))
            return True
        if self._pending_link is not None:
            ln, start = self._pending_link
            self._pending_link = None
            self.ctx.follow_link(ln)
            return True
        if self._text_drag:
            self._text_drag = False
            return True
        return False

    def double_click(self, te: ToolEvent) -> bool:
        if te.page < 0:
            return False
        page = self.page(te.page)
        annot = A.annot_at(page, te.pdf)
        if annot is not None:
            t = annot.type[0]
            if t == fitz.PDF_ANNOT_FREE_TEXT:
                self.ctx.edit_freetext(te.page, annot.xref)
            else:
                self.ctx.edit_annot_note(te.page, annot.xref)
            return True
        if F.widget_at(page, te.pdf) is not None:
            return True
        if not self.ctx.page_text(te.page).empty:
            self.textsel.start(te.page, te.pdf, "word")
            return True
        return False

    def key_press(self, ev) -> bool:
        if ev.key() in (Qt.Key_Delete, Qt.Key_Backspace) and self.sel is not None:
            self.delete_selected()
            return True
        if ev.key() == Qt.Key_Escape:
            self.textsel.clear()
            self.select(None)
            return True
        if ev.matches(QKeySequence.Copy) and self.textsel.has():
            self.ctx.copy_text(self.textsel.text())
            return True
        if ev.key() == Qt.Key_A and ev.modifiers() & Qt.ControlModifier:
            self.textsel.select_all(self.view.current_page())
            return True
        return False

    def delete_selected(self):
        if self.sel is None:
            return
        sel = self.sel
        self.select(None)
        with self.edit("Eliminar comentario", pages=[sel.page]):
            A.delete_annot(self.page(sel.page), sel.xref)

    def context_menu(self, te: ToolEvent, gpos) -> bool:
        menu = QMenu(self.view)
        if te.page >= 0:
            page = self.page(te.page)
            annot = A.annot_at(page, te.pdf)
            if annot is not None:
                self.select(Selection("annot", te.page, annot.xref, fitz.Rect(annot.rect), A.can_transform(annot)))
                xref, pno = annot.xref, te.page
                if annot.type[0] == fitz.PDF_ANNOT_FREE_TEXT:
                    menu.addAction("Editar texto", lambda: self.ctx.edit_freetext(pno, xref))
                else:
                    menu.addAction("Editar nota…", lambda: self.ctx.edit_annot_note(pno, xref))
                menu.addAction("Propiedades", lambda: self.ctx.show_properties())
                menu.addSeparator()
                menu.addAction("Eliminar", self.delete_selected)
                menu.exec(gpos)
                return True
        if self.textsel.has():
            menu.addAction("Copiar", lambda: self.ctx.copy_text(self.textsel.text()))
            menu.addSeparator()
            for label, kind in (("Resaltar", fitz.PDF_ANNOT_HIGHLIGHT), ("Subrayar", fitz.PDF_ANNOT_UNDERLINE),
                                ("Tachar", fitz.PDF_ANNOT_STRIKE_OUT)):
                menu.addAction(label, lambda k=kind: self.markup_selection(k))
            menu.addAction("Buscar este texto", lambda: self.ctx.search_text(self.textsel.text()))
            menu.exec(gpos)
            return True
        return False

    def markup_selection(self, kind: int):
        if not self.textsel.has():
            return
        pno = self.textsel.page
        quads = [r.quad for r in self.textsel.rects()]
        color = self.ctx.style.rgb(MarkupTool.COLOR_KEYS[kind])
        with self.edit(MarkupTool.LABELS[kind], pages=[pno]):
            A.add_markup(self.page(pno), kind, quads, color, 1.0, self.ctx.author)
        self.textsel.clear()

    # -- formularios
    def _activate_field(self, pno: int, w, te: ToolEvent):
        t = w.field_type
        xref = w.xref
        if t in (fitz.PDF_WIDGET_TYPE_CHECKBOX, fitz.PDF_WIDGET_TYPE_RADIOBUTTON):
            on = w.field_value not in (False, "Off", "", None, "False")
            with self.edit("Rellenar formulario", pages=[pno]):
                F.set_value(self.page(pno), xref, not on if t == fitz.PDF_WIDGET_TYPE_CHECKBOX else True)
            return
        if t in (fitz.PDF_WIDGET_TYPE_COMBOBOX, fitz.PDF_WIDGET_TYPE_LISTBOX):
            menu = QMenu(self.view)
            for opt in w.choice_values or []:
                label = opt[1] if isinstance(opt, (list, tuple)) else str(opt)
                val = opt[0] if isinstance(opt, (list, tuple)) else opt
                act = menu.addAction(label)
                act.setCheckable(True)
                act.setChecked(str(val) == str(w.field_value))
                act.triggered.connect(lambda _=False, v=val: self._set_field(pno, xref, v))
            local = self.view.pdf_rect_to_local(pno, w.rect)
            vp = self.view.local_to_viewport(pno, local.bottomLeft())
            menu.exec(self.view.viewport().mapToGlobal(vp.toPoint()))
            return
        if t == fitz.PDF_WIDGET_TYPE_SIGNATURE:
            self.ctx.sign_in_field(pno, w.field_name, fitz.Rect(w.rect))
            return
        if t == fitz.PDF_WIDGET_TYPE_TEXT:
            self._open_field_editor(pno, w)

    def _set_field(self, pno, xref, value):
        with self.edit("Rellenar formulario", pages=[pno]):
            F.set_value(self.page(pno), xref, value)

    def _open_field_editor(self, pno: int, w):
        multiline = bool(w.field_flags & fitz.PDF_TX_FIELD_IS_MULTILINE)
        editor = QPlainTextEdit() if multiline else QLineEdit()
        size = w.text_fontsize or max(8.0, min(14.0, fitz.Rect(w.rect).height * 0.65))
        f = editor.font()
        f.setPointSizeF(size * 72 / 96)
        editor.setFont(f)
        editor.setStyleSheet("QLineEdit, QPlainTextEdit { background: #fffbe6; border: 1px solid %s;" % BRAND_INDIGO +
                             " color: black; padding: 0 1px; border-radius: 0; }")
        val = w.field_value or ""
        if multiline:
            editor.setPlainText(str(val))
        else:
            editor.setText(str(val))
            editor.selectAll()
        local = self.view.pdf_rect_to_local(pno, w.rect)
        editor.setFixedSize(int(max(local.width(), 20)), int(max(local.height(), 10)))
        proxy = QGraphicsProxyWidget(self.view.pages[pno])
        proxy.setWidget(editor)
        proxy.setPos(local.topLeft())
        proxy.setZValue(1000)
        self._field_proxy = proxy
        self._field_info = (pno, w.xref, str(val))
        if not multiline:
            editor.returnPressed.connect(lambda: self._close_field_editor(True))
        editor.installEventFilter(_EscFilter(editor, lambda: self._close_field_editor(False)))
        proxy.setFocus()
        editor.setFocus()

    def _close_field_editor(self, commit: bool):
        proxy = self._field_proxy
        if proxy is None:
            return
        self._field_proxy = None
        editor = proxy.widget()
        text = editor.toPlainText() if isinstance(editor, QPlainTextEdit) else editor.text()
        pno, xref, old = self._field_info
        try:
            proxy.scene().removeItem(proxy)
        except Exception:  # noqa: BLE001
            pass
        proxy.deleteLater()
        if commit and text != old:
            with self.edit("Rellenar formulario", pages=[pno]):
                F.set_value(self.page(pno), xref, text)
        self.view.setFocus()


class _EscFilter(QObject):
    def __init__(self, parent, on_escape):
        super().__init__(parent)
        self.on_escape = on_escape

    def eventFilter(self, obj, ev):
        if ev.type() == QEvent.KeyPress and ev.key() == Qt.Key_Escape:
            self.on_escape()
            return True
        return False


def _link_label(ln) -> str:
    if ln.get("kind") == fitz.LINK_URI:
        return f"Enlace: {ln.get('uri', '')}"
    if ln.get("kind") in (fitz.LINK_GOTO, fitz.LINK_NAMED):
        return f"Ir a la página {ln.get('page', 0) + 1}"
    return "Enlace"


# =========================================================================== marcado de texto
class MarkupTool(Tool):
    name = "markup"
    LABELS = {fitz.PDF_ANNOT_HIGHLIGHT: "Resaltar", fitz.PDF_ANNOT_UNDERLINE: "Subrayar",
              fitz.PDF_ANNOT_STRIKE_OUT: "Tachar", fitz.PDF_ANNOT_SQUIGGLY: "Subrayado ondulado"}
    COLOR_KEYS = {fitz.PDF_ANNOT_HIGHLIGHT: "highlight.color", fitz.PDF_ANNOT_UNDERLINE: "underline.color",
                  fitz.PDF_ANNOT_STRIKE_OUT: "strike.color", fitz.PDF_ANNOT_SQUIGGLY: "squiggly.color"}

    def __init__(self, ctx, kind: int):
        super().__init__(ctx)
        self.kind = kind
        self.textsel = TextSelection(self)
        self.area = None
        self.band = None
        self.hint = f"{self.LABELS[kind]}: arrastra sobre el texto (o dibuja un área en documentos escaneados)."

    def cursor(self):
        return QCursor(Qt.IBeamCursor)

    def hover(self, te):
        if te.page >= 0 and not self.ctx.page_text(te.page).is_over_text(te.pdf):
            self.set_cursor(Qt.CrossCursor)
        else:
            self.set_cursor(Qt.IBeamCursor)

    def press(self, te):
        if te.button != Qt.LeftButton or te.page < 0:
            return te.button == Qt.LeftButton
        if self.ctx.page_text(te.page).is_over_text(te.pdf, margin=2) and self.textsel.start(te.page, te.pdf):
            return True
        self.area = (te.page, QPointF(te.local))
        self.band = self.add_item(te.page, RubberBand(None))
        self.band.setRect(QRectF(te.local, te.local))
        return True

    def move(self, te):
        if self.area is not None:
            pno, start = self.area
            ev = self.view.make_event_for_page(te.qevent, pno)
            self.band.setRect(QRectF(start, ev.local).normalized())
            return True
        if self.textsel.page >= 0:
            ev = self.view.make_event_for_page(te.qevent, self.textsel.page)
            self.textsel.update(ev.pdf)
            return True
        return False

    def release(self, te):
        color = self.ctx.style.rgb(self.COLOR_KEYS[self.kind])
        if self.area is not None:
            pno, _ = self.area
            rect = self.band.rect()
            self.remove_item(self.band)
            self.band = None
            self.area = None
            if rect.width() * self.view.zoom > 4 and rect.height() * self.view.zoom > 4:
                r = self.view.local_rect_to_pdf(pno, rect)
                with self.edit(self.LABELS[self.kind], pages=[pno]):
                    A.add_markup(self.page(pno), self.kind, [r.quad], color, 1.0, self.ctx.author)
            return True
        if self.textsel.has():
            pno = self.textsel.page
            quads = [r.quad for r in self.textsel.rects()]
            self.textsel.clear()
            with self.edit(self.LABELS[self.kind], pages=[pno]):
                A.add_markup(self.page(pno), self.kind, quads, color, 1.0, self.ctx.author)
            return True
        self.textsel.clear()
        return True

    def deactivate(self):
        self.textsel.clear()
        super().deactivate()


# =========================================================================== herramientas de rectángulo
class RectTool(Tool):
    """Base: el usuario arrastra un rectángulo (o hace clic para un tamaño por defecto)."""
    default_size = (0.0, 0.0)  # 0 = el clic sin arrastre no hace nada
    min_size = 4.0
    keep_square_with_shift = False

    def __init__(self, ctx):
        super().__init__(ctx)
        self.start = None
        self.band = None

    def cursor(self):
        return QCursor(Qt.CrossCursor)

    def make_band(self, page: int) -> QGraphicsItem:
        return RubberBand(None)

    def update_band(self, rect: QRectF):
        self.band.setRect(rect)

    def press(self, te):
        if te.button != Qt.LeftButton:
            return False
        if te.page < 0:
            return True
        self.start = (te.page, QPointF(te.local))
        self.band = self.add_item(te.page, self.make_band(te.page))
        self.update_band(QRectF(te.local, te.local))
        return True

    def _current_rect(self, te) -> QRectF:
        pno, s = self.start
        ev = self.view.make_event_for_page(te.qevent, pno)
        p = ev.local
        if self.keep_square_with_shift and te.modifiers & Qt.ShiftModifier:
            d = max(abs(p.x() - s.x()), abs(p.y() - s.y()))
            p = QPointF(s.x() + math.copysign(d, p.x() - s.x()), s.y() + math.copysign(d, p.y() - s.y()))
        return QRectF(s, p).normalized()

    def move(self, te):
        if self.start is None:
            return False
        self.update_band(self._current_rect(te))
        return True

    def release(self, te):
        if self.start is None:
            return False
        pno, s = self.start
        rect = self._current_rect(te)
        self.remove_item(self.band)
        self.band = None
        self.start = None
        if rect.width() * self.view.zoom < self.min_size or rect.height() * self.view.zoom < self.min_size:
            w, h = self.default_size
            if not w or not h:
                return True
            rect = QRectF(s.x(), s.y(), w, h)
            item = self.view.pages[pno]
            rect.moveLeft(min(rect.left(), item.w - w))
            rect.moveTop(min(rect.top(), item.h - h))
        self.on_rect(pno, rect, self.view.local_rect_to_pdf(pno, rect))
        return True

    def on_rect(self, pno: int, local: QRectF, pdf_rect: fitz.Rect):
        raise NotImplementedError


class ShapeTool(RectTool):
    name = "shape"
    keep_square_with_shift = True
    LABELS = {"rect": "Rectángulo", "ellipse": "Elipse", "line": "Línea", "arrow": "Flecha"}

    def __init__(self, ctx, kind: str):
        super().__init__(ctx)
        self.kind = kind
        self.hint = f"{self.LABELS[kind]}: arrastra sobre la página. Mayús para proporciones exactas."

    def _pen(self) -> QPen:
        st = self.ctx.style
        pen = QPen(QColor(st.get("shape.stroke") or "#e03131"), float(st.get("shape.width")))
        if st.get("shape.dashed"):
            pen.setStyle(Qt.DashLine)
        return pen

    def make_band(self, page):
        if self.kind == "ellipse":
            it = QGraphicsEllipseItem()
        elif self.kind in ("line", "arrow"):
            it = QGraphicsLineItem()
        else:
            it = QGraphicsRectItem()
        it.setPen(self._pen())
        fill = self.ctx.style.get("shape.fill")
        if fill and hasattr(it, "setBrush"):
            it.setBrush(QColor(fill))
        it.setOpacity(float(self.ctx.style.get("shape.opacity")))
        it.setZValue(500)
        return it

    def update_band(self, rect):
        if self.kind in ("line", "arrow"):
            return
        self.band.setRect(rect)

    def move(self, te):
        if self.start is None:
            return False
        if self.kind in ("line", "arrow"):
            pno, s = self.start
            ev = self.view.make_event_for_page(te.qevent, pno)
            p = ev.local
            if te.modifiers & Qt.ShiftModifier:
                ang = math.atan2(p.y() - s.y(), p.x() - s.x())
                ang = round(ang / (math.pi / 4)) * (math.pi / 4)
                d = math.hypot(p.x() - s.x(), p.y() - s.y())
                p = QPointF(s.x() + d * math.cos(ang), s.y() + d * math.sin(ang))
            self._end = p
            self.band.setLine(s.x(), s.y(), p.x(), p.y())
            return True
        return super().move(te)

    def release(self, te):
        if self.start is None:
            return False
        if self.kind in ("line", "arrow"):
            pno, s = self.start
            end = getattr(self, "_end", s)
            self.remove_item(self.band)
            self.band = None
            self.start = None
            if math.hypot(end.x() - s.x(), end.y() - s.y()) * self.view.zoom < 4:
                return True
            p1 = self.view.local_to_pdf(pno, s)
            p2 = self.view.local_to_pdf(pno, end)
            self._create(pno, (p1, p2))
            return True
        return super().release(te)

    def on_rect(self, pno, local, pdf_rect):
        self._create(pno, pdf_rect)

    def _create(self, pno, geom):
        st = self.ctx.style
        fill = st.rgb("shape.fill") if st.get("shape.fill") else None
        with self.edit(self.LABELS[self.kind], pages=[pno]):
            A.add_shape(self.page(pno), self.kind, geom, stroke=st.rgb("shape.stroke"), fill=fill,
                        width=float(st.get("shape.width")), opacity=float(st.get("shape.opacity")),
                        dashed=bool(st.get("shape.dashed")), author=self.ctx.author)


class InkTool(Tool):
    name = "ink"
    hint = "Dibujo a mano alzada: arrastra para dibujar."

    def __init__(self, ctx):
        super().__init__(ctx)
        self.points = []
        self.pno = -1
        self.path_item = None

    def cursor(self):
        return QCursor(Qt.CrossCursor)

    def press(self, te):
        if te.button != Qt.LeftButton or te.page < 0:
            return te.button == Qt.LeftButton
        self.pno = te.page
        self.points = [QPointF(te.local)]
        st = self.ctx.style
        self.path_item = self.add_item(te.page, QGraphicsPathItem())
        pen = QPen(QColor(st.get("ink.color")), float(st.get("ink.width")), Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
        self.path_item.setPen(pen)
        self.path_item.setOpacity(float(st.get("ink.opacity")))
        self.path_item.setZValue(500)
        return True

    def move(self, te):
        if self.pno < 0:
            return False
        ev = self.view.make_event_for_page(te.qevent, self.pno)
        p = ev.local
        last = self.points[-1]
        if math.hypot(p.x() - last.x(), p.y() - last.y()) * self.view.zoom >= 1.5:
            self.points.append(QPointF(p))
            path = QPainterPath(self.points[0])
            for q in self.points[1:]:
                path.lineTo(q)
            self.path_item.setPath(path)
        return True

    def release(self, te):
        if self.pno < 0:
            return False
        pno, pts = self.pno, self.points
        self.pno = -1
        self.remove_item(self.path_item)
        self.path_item = None
        if len(pts) < 2:
            return True
        pdf_pts = [tuple(self.view.local_to_pdf(pno, p)) for p in _simplify(pts, 0.6)]
        st = self.ctx.style
        with self.edit("Dibujo", pages=[pno]):
            A.add_ink(self.page(pno), [pdf_pts], color=st.rgb("ink.color"), width=float(st.get("ink.width")),
                      opacity=float(st.get("ink.opacity")), author=self.ctx.author)
        return True


def _simplify(pts: list[QPointF], tol: float) -> list[QPointF]:
    """Douglas-Peucker sencillo."""
    if len(pts) < 3:
        return pts

    def dist(p, a, b):
        dx, dy = b.x() - a.x(), b.y() - a.y()
        if dx == dy == 0:
            return math.hypot(p.x() - a.x(), p.y() - a.y())
        t = max(0, min(1, ((p.x() - a.x()) * dx + (p.y() - a.y()) * dy) / (dx * dx + dy * dy)))
        return math.hypot(p.x() - (a.x() + t * dx), p.y() - (a.y() + t * dy))

    def rec(seg):
        if len(seg) < 3:
            return seg
        idx, dmax = 0, 0.0
        for i in range(1, len(seg) - 1):
            d = dist(seg[i], seg[0], seg[-1])
            if d > dmax:
                idx, dmax = i, d
        if dmax > tol:
            left = rec(seg[: idx + 1])
            return left[:-1] + rec(seg[idx:])
        return [seg[0], seg[-1]]

    return rec(pts)


class NoteTool(Tool):
    name = "note"
    hint = "Nota: haz clic donde quieras añadir un comentario."

    def cursor(self):
        return QCursor(Qt.CrossCursor)

    def press(self, te):
        if te.button != Qt.LeftButton or te.page < 0:
            return te.button == Qt.LeftButton
        text = self.ctx.ask_text("Nueva nota", "Escribe el comentario:", "")
        if text is None:
            return True
        with self.edit("Nota", pages=[te.page]):
            A.add_note(self.page(te.page), te.pdf, text, color=self.ctx.style.rgb("note.color"),
                       author=self.ctx.author)
        self.ctx.finish_tool()
        return True


class PlaceImageTool(RectTool):
    """Coloca una imagen (contenido) o un sello/firma (anotación) arrastrando o haciendo clic."""
    name = "place"

    def __init__(self, ctx, png: bytes | None, natural_size: tuple[float, float], mode: str, label: str,
                 filename: str | None = None):
        super().__init__(ctx)
        self.png = png
        self.filename = filename
        self.mode = mode  # 'content' | 'stamp'
        self.label = label
        w, h = natural_size
        maxw = 180.0 if mode == "stamp" else 260.0
        if w > maxw:
            h = h * maxw / w
            w = maxw
        self.default_size = (w, h)
        self.ratio = w / h if h else 1.0
        self.hint = f"{label}: haz clic para colocar o arrastra para elegir el tamaño."
        self.ghost = None

    def hover(self, te):
        if te.page < 0:
            self.remove_item(self.ghost)
            self.ghost = None
            return
        w, h = self.default_size
        r = QRectF(te.local.x(), te.local.y(), w, h)
        if self.ghost is None or self.ghost.parentItem() is not self.view.pages[te.page]:
            self.remove_item(self.ghost)
            self.ghost = self.add_item(te.page, RubberBand(None))
        self.ghost.setRect(r)

    def press(self, te):
        self.remove_item(self.ghost)
        self.ghost = None
        return super().press(te)

    def _current_rect(self, te):
        r = super()._current_rect(te)
        if self.ratio and r.height() > 0:
            if r.width() / r.height() > self.ratio:
                r.setWidth(r.height() * self.ratio)
            else:
                r.setHeight(r.width() / self.ratio)
        return r

    def on_rect(self, pno, local, pdf_rect):
        page = self.page(pno)
        with self.edit(self.label, pages=[pno]):
            if self.mode == "stamp":
                A.add_image_stamp(page, pdf_rect, self.png, author=self.ctx.author, content=self.label)
            else:
                IM.insert_image(page, pdf_rect, filename=self.filename, stream=None if self.filename else self.png)
        self.ctx.finish_tool()


class WhiteoutTool(RectTool):
    name = "whiteout"
    hint = "Tapar: arrastra sobre la zona que quieres cubrir (se pinta sobre el contenido)."

    def on_rect(self, pno, local, pdf_rect):
        with self.edit("Tapar zona", pages=[pno]):
            IM.whiteout(self.page(pno), pdf_rect, self.ctx.style.rgb("whiteout.color") or (1, 1, 1))


class RegionTool(RectTool):
    """Rectángulo genérico que llama a un callback (OCR de zona, firma digital, recorte…)."""
    name = "region"

    def __init__(self, ctx, callback, hint: str, default_size=(0.0, 0.0)):
        super().__init__(ctx)
        self.callback = callback
        self.hint = hint
        self.default_size = default_size

    def on_rect(self, pno, local, pdf_rect):
        self.callback(pno, pdf_rect)


# =========================================================================== cuadro de texto (anotación)
class FreeTextTool(RectTool):
    name = "freetext"
    hint = "Cuadro de texto: haz clic o arrastra y escribe. Clic fuera o Ctrl+Intro para terminar."
    default_size = (200.0, 30.0)

    def __init__(self, ctx, edit_existing: tuple[int, int] | None = None):
        super().__init__(ctx)
        self.editor = None
        self.proxy = None
        self.target = None  # (pno, rect, xref|None)
        if edit_existing is not None:
            QTimer.singleShot(0, lambda: self._open_existing(*edit_existing))

    def press(self, te):
        if self.proxy is not None:
            if self.proxy.sceneBoundingRect().contains(te.scene):
                return False
            self.commit()
            return True
        return super().press(te)

    def on_rect(self, pno, local, pdf_rect):
        st = self.ctx.style
        self._open(pno, local, "", float(st.get("freetext.size")), QColor(st.get("freetext.color")), None)

    def _open_existing(self, pno, xref):
        page = self.page(pno)
        annot = A.find_annot(page, xref)
        if annot is None:
            return
        props = A.annot_props(annot)
        local = self.view.pdf_rect_to_local(pno, annot.rect)
        col = QColor.fromRgbF(*props.get("text_color", (0, 0, 0)))
        self._open(pno, local, props.get("content", ""), props.get("fontsize", 12), col, xref)

    def _open(self, pno, local: QRectF, text: str, size: float, color: QColor, xref):
        fill = self.ctx.style.get("freetext.fill")
        bg = QColor(fill) if fill else QColor(255, 255, 255, 235)
        ed = InlineTextEditor(background=bg, wrap_width=max(local.width(), 40))
        from ..ops.fonts import FontChoice
        fam = {"tiro": "serif", "cour": "monospace"}.get(self.ctx.style.get("freetext.font"), "sans-serif")
        choice = FontChoice(fam, fam, label=fam)
        run = T.Run(text, choice, size, color=(color.redF(), color.greenF(), color.blueF()))
        ed.set_paragraphs([[run]] if text else [[]], default=run)
        ed.set_min_size(local.width(), max(local.height(), size * 1.4))
        ed.setStyleSheet(ed.styleSheet() + f" QTextEdit {{ border: 1px dashed {BRAND_INDIGO}; }}")
        ed.commitRequested.connect(self.commit)
        ed.cancelRequested.connect(self.cancel)
        self.editor = ed
        self.proxy = EditorProxy(ed, self.view.pages[pno], local)
        self._items.append(self.proxy)
        self.target = (pno, local, xref)
        ed.focus_editor()
        self.ctx.text_editor_changed(ed)

    def commit(self):
        if self.editor is None:
            return
        pno, local, xref = self.target
        text = self.editor.plain().rstrip()
        size = local.size()
        ed_size = self.editor.size()
        rect_local = QRectF(local.topLeft(), size.expandedTo(type(size)(ed_size.width(), ed_size.height())))
        runs = [r for p in self.editor.paragraphs() for r in p]
        fsize = runs[0].size if runs else float(self.ctx.style.get("freetext.size"))
        tcolor = runs[0].color if runs else self.ctx.style.rgb("freetext.color")
        self._close()
        pdf_rect = self.view.local_rect_to_pdf(pno, rect_local)
        st = self.ctx.style
        if xref is not None:
            with self.edit("Editar cuadro de texto", pages=[pno]):
                if text:
                    annot = A.set_props(self.page(pno), xref, content=text, fontsize=fsize, text_color=tcolor)
                    if annot is not None:
                        A.transform_annot(self.page(pno), annot.xref, pdf_rect)
                else:
                    A.delete_annot(self.page(pno), xref)
        elif text:
            with self.edit("Cuadro de texto", pages=[pno]):
                A.add_freetext(self.page(pno), pdf_rect, text, fontsize=fsize, fontname=st.get("freetext.font"),
                               text_color=tcolor, fill_color=st.rgb("freetext.fill") if st.get("freetext.fill") else None,
                               border_width=float(st.get("freetext.border")), author=self.ctx.author)
        self.ctx.finish_tool()

    def _close(self):
        if self.proxy is not None:
            self.remove_item(self.proxy)
            self.proxy.deleteLater()
        self.proxy = None
        self.editor = None
        self.ctx.text_editor_changed(None)
        self.view.setFocus()

    def cancel(self):
        self._close()
        super().cancel()

    def deactivate(self):
        if self.editor is not None:
            self.commit()
        super().deactivate()


# =========================================================================== editar / añadir texto del contenido
class _EditHandle(QGraphicsPathItem):
    """Asa del editor de párrafos: «mover» (arriba a la izquierda) o «ancho» (borde derecho)."""

    def __init__(self, kind: str):
        super().__init__()
        self.kind = kind
        self.setZValue(1003)
        self.setAcceptedMouseButtons(Qt.NoButton)  # el clic lo gestiona la herramienta
        self.setCursor(Qt.SizeAllCursor if kind == "move" else Qt.SizeHorCursor)
        self.setToolTip("Arrastra para mover el párrafo" if kind == "move" else "Arrastra para cambiar el ancho")
        self.setPen(QPen(QColor("#ffffff"), 1.2))
        self.setBrush(QBrush(QColor(BRAND_INDIGO)))
        path = QPainterPath()
        if kind == "move":
            path.addRoundedRect(QRectF(0, 0, 56, 18), 5, 5)
        else:
            path.addRoundedRect(QRectF(-4, -12, 8, 24), 4, 4)
        self.setPath(path)
        if kind == "move":
            self._label = QGraphicsSimpleTextItem("✥ Mover", self)
            self._label.setBrush(QColor("#ffffff"))
            f = self._label.font()
            f.setPixelSize(10)
            f.setBold(True)
            self._label.setFont(f)
            br = self._label.boundingRect()
            self._label.setPos((56 - br.width()) / 2, (18 - br.height()) / 2)
            self._label.setAcceptedMouseButtons(Qt.NoButton)

    def set_anchor(self, rect: QRectF):
        """Coloca el asa respecto al marco del editor (coordenadas de la página)."""
        if self.kind == "move":
            self.setPos(rect.left(), rect.top() - 21)
        else:
            self.setPos(rect.right(), rect.center().y())


class _SnapGuides:
    """Líneas guía al mover párrafos: alinea bordes y centros con el resto del texto y con la página.

    - Se «pega» al borde izquierdo, al centro o al borde derecho de otros párrafos (y a su propia
      posición de partida, para moverlo recto) y a la parte de arriba o de abajo.
    - Mayús: solo en horizontal o solo en vertical.  Alt: sin guías (movimiento libre).
    """

    SNAP_PX = 7.0  # distancia en píxeles de pantalla a la que se engancha

    def __init__(self, tool: "Tool", pno: int, moving: QRectF, exclude: fitz.Rect | None):
        self.tool = tool
        self.view = tool.view
        self.pno = pno
        self.lines: list[QGraphicsLineItem] = []
        page = tool.page(pno)
        self.page_local = self.view.pdf_rect_to_local(pno, page.rect)
        xs: list[float] = []
        ys: list[float] = []
        try:
            blocks = page.get_text("blocks")
        except Exception:  # noqa: BLE001
            blocks = []
        for b in blocks:
            if len(b) > 6 and b[6] != 0:
                continue
            r = fitz.Rect(b[:4])
            if r.is_empty or (exclude is not None and all(abs(a - c) < 1.5 for a, c in zip(r, exclude))):
                continue
            lr = self.view.pdf_rect_to_local(pno, r)
            xs += [lr.left(), lr.center().x(), lr.right()]
            ys += [lr.top(), lr.bottom()]
        # su propia posición de partida: permite bajarlo o subirlo en línea recta
        xs += [moving.left(), moving.center().x()]
        ys += [moving.top()]
        # centro de la página
        xs.append(self.page_local.center().x())
        ys.append(self.page_local.center().y())
        self.xs, self.ys = xs, ys

    def _best(self, values, targets, thr):
        best = None
        for v in values:
            for t in targets:
                diff = t - v
                if abs(diff) <= thr and (best is None or abs(diff) < abs(best)):
                    best = diff
        return best

    def snap(self, rect: QRectF, d: QPointF, modifiers) -> QPointF:
        """Desplazamiento corregido para `rect` (posición inicial) movido `d`, y dibuja las guías."""
        lock = None
        if modifiers & Qt.ShiftModifier:
            lock = "y" if abs(d.x()) >= abs(d.y()) else "x"   # eje que queda fijo
            d = QPointF(d.x(), 0.0) if lock == "y" else QPointF(0.0, d.y())
        gx: list[float] = []
        gy: list[float] = []
        if not modifiers & Qt.AltModifier:
            thr = self.SNAP_PX / max(self.view.zoom, 0.05)
            r = rect.translated(d)
            vx = (r.left(), r.center().x(), r.right())
            vy = (r.top(), r.bottom())
            if lock != "x":
                bx = self._best(vx, self.xs, thr)
                if bx is not None:
                    d = QPointF(d.x() + bx, d.y())
            if lock != "y":
                by = self._best(vy, self.ys, thr)
                if by is not None:
                    d = QPointF(d.x(), d.y() + by)
            r = rect.translated(d)
            gx = sorted({round(t, 2) for t in self.xs for v in (r.left(), r.center().x(), r.right())
                         if abs(t - v) < 0.6})
            gy = sorted({round(t, 2) for t in self.ys for v in (r.top(), r.bottom()) if abs(t - v) < 0.6})
        self._draw(gx, gy)
        return d

    def _draw(self, gx, gy):
        pr = self.page_local
        wanted = [(x, pr.top(), x, pr.bottom()) for x in gx] + [(pr.left(), y, pr.right(), y) for y in gy]
        while len(self.lines) < len(wanted):
            ln = self.tool.add_item(self.pno, QGraphicsLineItem())
            ln.setPen(cosmetic_pen(QColor(BRAND_MAGENTA), 1.0, Qt.DashLine))
            ln.setZValue(1010)
            ln.setAcceptedMouseButtons(Qt.NoButton)
            self.lines.append(ln)
        for i, ln in enumerate(self.lines):
            if i < len(wanted):
                ln.setLine(*wanted[i])
                ln.setVisible(True)
            else:
                ln.setVisible(False)

    def clear(self):
        for ln in self.lines:
            self.tool.remove_item(ln)
        self.lines = []


class EditTextTool(Tool):
    name = "edittext"
    hint = ("Editar texto: haz clic en un párrafo para cambiarlo o arrástralo para moverlo (las guías rosas lo "
            "alinean con el resto; Mayús = en línea recta, Alt = libre). Mientras escribes, usa el asa «Mover» "
            "y el borde derecho para el ancho. Clic fuera o Ctrl+Intro para aplicar; Esc para cancelar.")
    DRAG_START = 4.0

    def __init__(self, ctx):
        super().__init__(ctx)
        self.hover_item = None
        self.editor = None
        self.proxy = None
        self.block = None
        self.cover = None
        self._frame = None
        self._handles: list[_EditHandle] = []
        self._orig_local: QRectF | None = None   # posición original del párrafo (coordenadas de página)
        self._resized = False
        self._pending = None   # clic sobre un párrafo aún sin decidir (editar o arrastrar)
        self._drag = None      # arrastre en curso: mover/ancho del editor o mover un párrafo sin abrirlo

    def cursor(self):
        return QCursor(Qt.IBeamCursor)

    def hover(self, te):
        if self.editor is not None or self._drag is not None:
            return
        if te.page < 0:
            self.remove_item(self.hover_item)
            self.hover_item = None
            return
        b = T.block_at(self.page(te.page), te.pdf)
        if b is None:
            self.remove_item(self.hover_item)
            self.hover_item = None
            self.set_cursor(Qt.ArrowCursor)
            return
        self.set_cursor(Qt.IBeamCursor)
        local = self.view.pdf_rect_to_local(te.page, fitz.Rect(b["bbox"])).adjusted(-2, -2, 2, 2)
        if self.hover_item is None or self.hover_item.parentItem() is not self.view.pages[te.page]:
            self.remove_item(self.hover_item)
            self.hover_item = self.add_item(te.page, QGraphicsRectItem())
            self.hover_item.setPen(cosmetic_pen(_accent(), 1.0, Qt.DashLine))
            self.hover_item.setBrush(QBrush(_accent(18)))
            self.hover_item.setZValue(400)
        self.hover_item.setRect(local)

    # ------------------------------------------------------------------ ratón
    def _handle_at(self, te) -> _EditHandle | None:
        for h in self._handles:
            if h.isVisible() and h.sceneBoundingRect().adjusted(-3, -3, 3, 3).contains(te.scene):
                return h
        return None

    def press(self, te):
        if te.button != Qt.LeftButton:
            return False
        if self.proxy is not None:
            h = self._handle_at(te)
            if h is not None:
                self._drag = {"mode": h.kind, "start": QPointF(te.scene), "pos": QPointF(self.proxy.pos()),
                              "width": float(self.editor.width())}
                if h.kind == "move":
                    start = QRectF(self.proxy.pos(), self.editor.size())
                    self._drag["rect"] = start
                    self._drag["guides"] = _SnapGuides(self, self.block.page, QRectF(self._orig_local),
                                                       self.block.rect)
                return True
            if self.proxy.sceneBoundingRect().contains(te.scene):
                return False
            self.commit()
            return True
        if te.page < 0:
            return True
        page = self.page(te.page)
        b = T.block_at(page, te.pdf)
        if b is None:
            self.ctx.status("No hay texto editable ahí. Usa «Añadir texto» para escribir texto nuevo.")
            return True
        self._pending = {"page": te.page, "block": b, "start": QPointF(te.scene), "pdf": te.pdf}
        return True

    def move(self, te):
        if self._drag is not None and self._drag["mode"] in ("move", "width"):
            d = te.scene - self._drag["start"]
            if self._drag["mode"] == "move":
                d = self._drag["guides"].snap(self._drag["rect"], d, te.modifiers)
                self.proxy.setPos(self._drag["pos"] + d)
            else:
                self._set_editor_width(max(30.0, self._drag["width"] + d.x()))
            self._update_frame()
            return True
        if self._drag is not None and self._drag["mode"] == "block":
            d = te.scene - self._drag["start"]
            inner = self._drag["rect"].adjusted(2, 2, -2, -2)
            d = self._drag["guides"].snap(inner, d, te.modifiers)
            self._drag["ghost"].setPos(d)
            return True
        if self._pending is not None:
            d = te.scene - self._pending["start"]
            if abs(d.x()) + abs(d.y()) >= self.DRAG_START:
                self._start_block_drag()
                return self.move(te)
            return True
        return False

    def release(self, te):
        if self._drag is not None:
            drag, self._drag = self._drag, None
            if drag.get("guides") is not None:
                drag["guides"].clear()
            if drag["mode"] == "block":
                self._finish_block_drag(drag, te)
            return True
        if self._pending is not None:
            pend, self._pending = self._pending, None
            page = self.page(pend["page"])
            self.remove_item(self.hover_item)
            self.hover_item = None
            block = T.extract_block(page, pend["block"], self.ctx.resolver(), pend["page"])
            self._open(pend["page"], block)
            return True
        return False

    # ------------------------------------------------------------------ mover un párrafo sin abrirlo
    def _start_block_drag(self):
        pend, self._pending = self._pending, None
        pno = pend["page"]
        self.remove_item(self.hover_item)
        self.hover_item = None
        rect = self.view.pdf_rect_to_local(pno, fitz.Rect(pend["block"]["bbox"])).adjusted(-2, -2, 2, 2)
        ghost = self.add_item(pno, QGraphicsRectItem(rect))
        ghost.setPen(cosmetic_pen(_accent(), 1.5, Qt.DashLine))
        ghost.setBrush(QBrush(_accent(28)))
        ghost.setZValue(950)
        bbox = fitz.Rect(pend["block"]["bbox"])
        self._add_preview(ghost, pno, bbox, rect.adjusted(2, 2, -2, -2))
        self._drag = {"mode": "block", "page": pno, "block": pend["block"], "ghost": ghost, "rect": rect,
                      "start": QPointF(pend["start"]),
                      "guides": _SnapGuides(self, pno, self.view.pdf_rect_to_local(pno, bbox), bbox)}
        self.set_cursor(Qt.SizeAllCursor)

    def _add_preview(self, ghost, pno, bbox: fitz.Rect, local: QRectF):
        """Muestra una copia semitransparente del párrafo dentro del recuadro que se arrastra."""
        try:
            page = self.page(pno)
            if page.rotation != 0:
                return
            pix = page.get_pixmap(matrix=fitz.Matrix(2, 2), clip=bbox, alpha=False)
            img = QImage(pix.samples, pix.width, pix.height, pix.stride, QImage.Format_RGB888).copy()
        except Exception:  # noqa: BLE001 - la vista previa es opcional
            return
        item = QGraphicsPixmapItem(QPixmap.fromImage(img), ghost)
        item.setTransformationMode(Qt.SmoothTransformation)
        item.setPos(local.topLeft())
        item.setScale(local.width() / max(1, pix.width))
        item.setOpacity(0.85)
        item.setAcceptedMouseButtons(Qt.NoButton)

    def _finish_block_drag(self, drag, te):
        pno = drag["page"]
        ghost = drag["ghost"]
        new_local = ghost.rect().translated(ghost.pos())
        self.remove_item(ghost)
        self.set_cursor(Qt.IBeamCursor)
        dx, dy = self._pdf_delta(pno, drag["rect"].topLeft(), new_local.topLeft())
        if abs(dx) < 0.5 and abs(dy) < 0.5:
            return
        page = self.page(pno)
        block = T.extract_block(page, drag["block"], self.ctx.resolver(), pno)
        with self.edit("Mover texto", pages=[pno]):
            r = T.apply_block_edit(self.page(pno), block, block.paragraphs, self.ctx.resolver(), offset=(dx, dy))
            self.model.fonts_inserted = True
        self.ctx.invalidate_text(pno)
        self._warn_overflow(pno, r)

    def _pdf_delta(self, pno, a: QPointF, b: QPointF):
        pa = self.view.local_to_pdf(pno, a)
        pb = self.view.local_to_pdf(pno, b)
        return pb.x - pa.x, pb.y - pa.y

    def _warn_overflow(self, pno, rect):
        if rect is not None and rect.y1 > self.page(pno).rect.height + 1:
            self.ctx.status("Atención: el texto sobrepasa el final de la página y la parte de abajo no se ve. "
                            "Hazlo más ancho, súbelo o acórtalo (Ctrl+Z para deshacer).")

    # ------------------------------------------------------------------ editor
    def _open(self, pno: int, block: T.EditBlock):
        local = self.view.pdf_rect_to_local(pno, block.rect)
        bg = self.ctx.sample_background(pno, local)
        wrap = None if block.single_line else local.width() + 2
        ed = InlineTextEditor(background=bg, wrap_width=wrap)
        ed.line_height = block.line_height
        ed.set_paragraphs(block.paragraphs)
        ed.set_alignment_all(block.align)
        ed.set_min_size(local.width() + 2, local.height())
        ed.commitRequested.connect(self.commit)
        ed.cancelRequested.connect(self.cancel)
        # tapa el texto original mientras se edita
        cover = QGraphicsRectItem(local.adjusted(-1, -1, 1, 1))
        cover.setPen(Qt.NoPen)
        cover.setBrush(bg)
        self.cover = self.add_item(pno, cover)
        self.cover.setZValue(900)
        self.proxy = EditorProxy(ed, self.view.pages[pno], local)
        self._items.append(self.proxy)
        frame = self.add_item(pno, QGraphicsRectItem(local.adjusted(-2, -2, 2, 2)))
        frame.setPen(cosmetic_pen(_accent(), 1.2))
        frame.setAcceptedMouseButtons(Qt.NoButton)
        frame.setZValue(1001)
        self._frame = frame
        self._handles = [self.add_item(pno, _EditHandle("move")), self.add_item(pno, _EditHandle("width"))]
        self._orig_local = QRectF(local)
        self._resized = False
        ed.document().contentsChanged.connect(self._update_frame)
        self.editor = ed
        self.block = block
        self._update_frame()
        ed.focus_editor()
        ed.moveCursor(ed.textCursor().MoveOperation.End)
        self.ctx.text_editor_changed(ed)

    def _set_editor_width(self, w: float):
        ed = self.editor
        if ed.lineWrapMode() != QTextEdit.WidgetWidth:
            ed.setLineWrapMode(QTextEdit.WidgetWidth)
        ed._fixed_width = w
        ed._min_w = min(ed._min_w, w)
        ed._autosize()
        self._resized = True

    def _update_frame(self):
        if self.proxy is None or self.editor is None:
            return
        r = QRectF(self.proxy.pos(), self.editor.size())
        self._frame.setRect(r.adjusted(-2, -2, 2, 2))
        for h in self._handles:
            h.set_anchor(r.adjusted(-2, -2, 2, 2))
        if not self._moved():
            self.cover.setRect(self.cover.rect().united(r))

    def _moved(self) -> bool:
        if self.proxy is None or self._orig_local is None:
            return False
        d = self.proxy.pos() - self._orig_local.topLeft()
        return abs(d.x()) > 0.5 or abs(d.y()) > 0.5

    def commit(self):
        if self.editor is None:
            return
        paragraphs = self.editor.paragraphs()
        new_text = "\n".join("".join(r.text for r in p) for p in paragraphs)
        block = self.block
        pno = block.page
        moved = self._moved()
        offset = self._pdf_delta(pno, self._orig_local.topLeft(), self.proxy.pos()) if moved else (0.0, 0.0)
        width = None
        if self._resized:
            pr = self.view.local_rect_to_pdf(pno, QRectF(self.proxy.pos(), self.editor.size()))
            width = pr.height if self.page(pno).rotation in (90, 270) else pr.width
        changed = (new_text != block.original_text or _styles_changed(block.paragraphs, paragraphs)
                   or moved or self._resized)
        self._close()
        if not changed:
            return
        with self.edit("Mover texto" if moved and new_text == block.original_text else "Editar texto", pages=[pno]):
            r = T.apply_block_edit(self.page(pno), block, paragraphs, self.ctx.resolver(), offset=offset,
                                   width=width)
            self.model.fonts_inserted = True
        self.ctx.invalidate_text(pno)
        self._warn_overflow(pno, r)

    def _close(self):
        for it in [self.proxy, self.cover, self._frame] + list(self._handles):
            self.remove_item(it)
        if self.proxy is not None:
            self.proxy.deleteLater()
        self.proxy = self.editor = self.cover = None
        self._frame = None
        self._handles = []
        self._drag = None
        self.ctx.text_editor_changed(None)
        self.view.setFocus()

    def cancel(self):
        if self._drag is not None and self._drag.get("guides") is not None:
            self._drag["guides"].clear()
        if self._drag is not None and self._drag.get("mode") == "block":
            self.remove_item(self._drag["ghost"])
        self._drag = None
        self._pending = None
        self._close()

    def deactivate(self):
        if self.editor is not None:
            self.commit()
        super().deactivate()

    def key_press(self, ev):
        if ev.key() == Qt.Key_Escape:
            self.cancel()
            return True
        return False


def _styles_changed(old, new) -> bool:
    def sig(paras):
        return [(r.size, r.bold, r.italic, tuple(round(c, 3) for c in r.color), r.underline, r.choice.css_family)
                for p in paras for r in p]
    return sig(old) != sig(new)


class AddTextTool(Tool):
    name = "addtext"
    hint = "Añadir texto: haz clic donde quieras escribir. Clic fuera o Ctrl+Intro para aplicar."

    def __init__(self, ctx):
        super().__init__(ctx)
        self.editor = None
        self.proxy = None
        self.target = None

    def cursor(self):
        return QCursor(Qt.IBeamCursor)

    def press(self, te):
        if te.button != Qt.LeftButton:
            return False
        if self.proxy is not None:
            if self.proxy.sceneBoundingRect().contains(te.scene):
                return False
            self.commit()
            return True
        if te.page < 0:
            return True
        st = self.ctx.style
        size = float(st.get("text.size"))
        local = QRectF(te.local.x(), te.local.y() - size * 0.6, 40, size * 1.3)
        ed = InlineTextEditor(background=QColor(255, 255, 255, 0))
        choice = self.ctx.resolver().for_family(st.get("text.family"), bool(st.get("text.bold")),
                                                bool(st.get("text.italic")))
        run = T.Run("", choice, size, bool(st.get("text.bold")), bool(st.get("text.italic")),
                    st.rgb("text.color") or (0, 0, 0))
        ed.set_paragraphs([[]], default=run)
        ed.set_min_size(30, size * 1.3)
        ed.setStyleSheet(ed.styleSheet() + f" QTextEdit {{ border: 1px dashed {BRAND_INDIGO}; }}")
        ed.commitRequested.connect(self.commit)
        ed.cancelRequested.connect(self.cancel)
        self.editor = ed
        self.proxy = EditorProxy(ed, self.view.pages[te.page], local)
        self._items.append(self.proxy)
        self.target = (te.page, local)
        ed.focus_editor()
        self.ctx.text_editor_changed(ed)
        return True

    def commit(self):
        if self.editor is None:
            return
        pno, local = self.target
        paragraphs = self.editor.paragraphs()
        size = self.editor.size()
        self._close()
        if not any(r.text.strip() for p in paragraphs for r in p):
            return
        rect = QRectF(local.left(), local.top(), max(size.width(), 20), max(size.height(), 10))
        pdf_rect = self.view.local_rect_to_pdf(pno, rect)
        with self.edit("Añadir texto", pages=[pno]):
            T.insert_text(self.page(pno), pdf_rect, paragraphs, resolver=self.ctx.resolver())
            self.model.fonts_inserted = True
        self.ctx.invalidate_text(pno)

    def _close(self):
        if self.proxy is not None:
            self.remove_item(self.proxy)
            self.proxy.deleteLater()
        self.proxy = self.editor = None
        self.ctx.text_editor_changed(None)
        self.view.setFocus()

    def cancel(self):
        self._close()

    def deactivate(self):
        if self.editor is not None:
            self.commit()
        super().deactivate()


# =========================================================================== editar imágenes
class EditImageTool(Tool):
    name = "editimage"
    hint = "Editar imágenes: haz clic en una imagen para moverla, redimensionarla, sustituirla o eliminarla (Supr)."

    def __init__(self, ctx):
        super().__init__(ctx)
        self.sel = None
        self.overlay = None
        self.hover_item = None
        self.drag = None

    def _select(self, pno, im):
        self.remove_item(self.overlay)
        self.overlay = None
        self.sel = (pno, im) if im else None
        if im:
            self.overlay = self.add_item(pno, SelectionOverlay(None, self.view.pdf_rect_to_local(pno, im["bbox"])))

    def hover(self, te):
        if te.page < 0:
            return
        if self.overlay is not None and self.sel and self.sel[0] == te.page:
            h = self.overlay.handle_at(te.local)
            if h is not None:
                self.set_cursor(HANDLE_CURSORS[h])
                return
        im = IM.image_at(self.page(te.page), te.pdf)
        self.set_cursor(Qt.PointingHandCursor if im else Qt.ArrowCursor)
        if im is None:
            self.remove_item(self.hover_item)
            self.hover_item = None
            return
        local = self.view.pdf_rect_to_local(te.page, im["bbox"])
        if self.hover_item is None or self.hover_item.parentItem() is not self.view.pages[te.page]:
            self.remove_item(self.hover_item)
            self.hover_item = self.add_item(te.page, QGraphicsRectItem())
            self.hover_item.setPen(cosmetic_pen(_accent(), 1.0, Qt.DashLine))
            self.hover_item.setZValue(400)
        self.hover_item.setRect(local)

    def press(self, te):
        if te.button != Qt.LeftButton or te.page < 0:
            return te.button == Qt.LeftButton
        if self.overlay is not None and self.sel and self.sel[0] == te.page:
            h = self.overlay.handle_at(te.local)
            if h is not None:
                self.drag = {"handle": h, "start": QPointF(te.local), "orig": self.overlay.rect(), "moved": False}
                return True
        im = IM.image_at(self.page(te.page), te.pdf)
        self._select(te.page, im)
        if im:
            self.drag = {"handle": "move", "start": QPointF(te.local), "orig": self.overlay.rect(), "moved": False}
        return True

    def move(self, te):
        if self.drag is None or self.sel is None:
            return False
        ev = self.view.make_event_for_page(te.qevent, self.sel[0])
        delta = ev.local - self.drag["start"]
        if not self.drag["moved"] and math.hypot(delta.x(), delta.y()) * self.view.zoom < DRAG_THRESHOLD:
            return True
        self.drag["moved"] = True
        keep = not bool(te.modifiers & Qt.ShiftModifier)
        self.overlay.set_rect(resize_rect(self.drag["orig"], self.drag["handle"], delta, keep))
        return True

    def release(self, te):
        if self.drag is None:
            return False
        drag, self.drag = self.drag, None
        if drag["moved"] and self.sel is not None:
            pno, im = self.sel
            new_pdf = self.view.local_rect_to_pdf(pno, self.overlay.rect())
            with self.edit("Mover imagen", pages=[pno]):
                IM.move_image(self.page(pno), im["xref"], im["bbox"], new_pdf)
            new_im = IM.image_at(self.page(pno), fitz.Point((new_pdf.x0 + new_pdf.x1) / 2,
                                                             (new_pdf.y0 + new_pdf.y1) / 2))
            self._select(pno, new_im)
        return True

    def key_press(self, ev):
        if ev.key() in (Qt.Key_Delete, Qt.Key_Backspace) and self.sel is not None:
            self.delete_selected()
            return True
        if ev.key() == Qt.Key_Escape:
            self._select(None, None)
            return True
        return False

    def delete_selected(self):
        if self.sel is None:
            return
        pno, im = self.sel
        self._select(None, None)
        with self.edit("Eliminar imagen", pages=[pno]):
            IM.delete_image(self.page(pno), im["xref"], im["bbox"])

    def context_menu(self, te, gpos):
        if te.page < 0:
            return False
        im = IM.image_at(self.page(te.page), te.pdf)
        if im is None:
            return False
        self._select(te.page, im)
        menu = QMenu(self.view)
        menu.addAction("Sustituir imagen…", lambda: self.ctx.replace_image(te.page, im["xref"]))
        menu.addAction("Guardar imagen como…", lambda: self.ctx.save_image(im["xref"]))
        menu.addSeparator()
        menu.addAction("Eliminar", self.delete_selected)
        menu.exec(gpos)
        return True

    def on_document_changed(self):
        self.overlay = None
        self.hover_item = None
        self.sel = None
        super().on_document_changed()


# =========================================================================== campos de formulario
class FieldTool(RectTool):
    name = "field"
    SIZES = {"text": (160, 20), "checkbox": (14, 14), "radio": (14, 14), "combo": (140, 20), "list": (140, 60),
             "signature": (180, 50)}

    def __init__(self, ctx, kind: str):
        super().__init__(ctx)
        self.kind = kind
        self.default_size = self.SIZES[kind]
        self.sel = None
        self.overlay = None
        self.drag = None
        self.hint = (f"{F.FIELD_TYPES[kind][1]}: haz clic o arrastra para crear. Clic en un campo para "
                     "moverlo; doble clic para sus propiedades; Supr para eliminarlo.")

    def _select(self, pno, w):
        self.remove_item(self.overlay)
        self.overlay = None
        self.sel = (pno, w.xref) if w is not None else None
        if w is not None:
            self.overlay = self.add_item(pno, SelectionOverlay(None, self.view.pdf_rect_to_local(pno, w.rect)))

    def hover(self, te):
        if te.page < 0:
            return
        if self.overlay is not None and self.sel and self.sel[0] == te.page:
            h = self.overlay.handle_at(te.local)
            if h is not None:
                self.set_cursor(HANDLE_CURSORS[h])
                return
        if F.widget_at(self.page(te.page), te.pdf) is not None:
            self.set_cursor(Qt.PointingHandCursor)
        else:
            self.set_cursor(Qt.CrossCursor)

    def press(self, te):
        if te.button != Qt.LeftButton or te.page < 0:
            return te.button == Qt.LeftButton
        if self.overlay is not None and self.sel and self.sel[0] == te.page:
            h = self.overlay.handle_at(te.local)
            if h is not None:
                self.drag = {"handle": h, "start": QPointF(te.local), "orig": self.overlay.rect(), "moved": False}
                return True
        w = F.widget_at(self.page(te.page), te.pdf)
        if w is not None:
            self._select(te.page, w)
            self.drag = {"handle": "move", "start": QPointF(te.local), "orig": self.overlay.rect(), "moved": False}
            return True
        self._select(None, None)
        return super().press(te)

    def move(self, te):
        if self.drag is not None and self.sel is not None:
            ev = self.view.make_event_for_page(te.qevent, self.sel[0])
            delta = ev.local - self.drag["start"]
            if not self.drag["moved"] and math.hypot(delta.x(), delta.y()) * self.view.zoom < DRAG_THRESHOLD:
                return True
            self.drag["moved"] = True
            self.overlay.set_rect(resize_rect(self.drag["orig"], self.drag["handle"], delta, False))
            return True
        return super().move(te)

    def release(self, te):
        if self.drag is not None:
            drag, self.drag = self.drag, None
            if drag["moved"] and self.sel is not None:
                pno, xref = self.sel
                r = self.view.local_rect_to_pdf(pno, self.overlay.rect())
                with self.edit("Mover campo", pages=[pno]):
                    w = F.update_field(self.page(pno), xref, rect=r)
                if w is not None:
                    self._select(pno, w)
            return True
        return super().release(te)

    def double_click(self, te):
        if te.page < 0:
            return False
        w = F.widget_at(self.page(te.page), te.pdf)
        if w is not None:
            self.ctx.edit_field_props(te.page, w.xref)
            return True
        return False

    def key_press(self, ev):
        if ev.key() in (Qt.Key_Delete, Qt.Key_Backspace) and self.sel is not None:
            pno, xref = self.sel
            self._select(None, None)
            with self.edit("Eliminar campo", pages=[pno]):
                F.delete_field(self.page(pno), xref)
            return True
        return super().key_press(ev)

    def on_rect(self, pno, local, pdf_rect):
        options = None
        group = None
        if self.kind in ("combo", "list"):
            options = self.ctx.ask_options()
            if options is None:
                return
        if self.kind == "radio":
            group = self.ctx.ask_radio_group()
            if group is None:
                return
        with self.edit(F.FIELD_TYPES[self.kind][1], pages=[pno]):
            annot = F.create_field(self.page(pno), self.kind, pdf_rect, options=options, radio_group=group)
        w = F.find_widget(self.page(pno), annot.xref)
        if w is not None:
            self._select(pno, w)

    def on_document_changed(self):
        self.overlay = None
        self.sel = None
        super().on_document_changed()


def clipboard_text(text: str):
    QApplication.clipboard().setText(text)
