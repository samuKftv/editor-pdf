"""Visor de páginas con scroll continuo, zoom y renderizado bajo demanda."""
from __future__ import annotations

from dataclasses import dataclass

import pymupdf as fitz
from PySide6.QtCore import QEvent, QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QCursor, QImage, QPainter, QPen, QPixmap, QTransform
from PySide6.QtWidgets import QFrame, QGraphicsItem, QGraphicsProxyWidget, QGraphicsScene, QGraphicsView

from ..document import PdfDocument
from ..theme import colors, theme

PAGE_GAP = 14.0
MARGIN = 18.0
MIN_ZOOM = 0.08
MAX_ZOOM = 16.0
FULL_RENDER_MAX_PIXELS = 18_000_000
ZOOM_STEPS = [0.1, 0.25, 0.33, 0.5, 0.67, 0.75, 0.9, 1.0, 1.1, 1.25, 1.5, 1.75, 2.0, 2.5, 3.0, 4.0, 5.0,
              6.0, 8.0, 10.0, 12.0, 16.0]


@dataclass
class ToolEvent:
    page: int                 # índice de página (-1 si fuera de cualquier página)
    local: QPointF            # coordenadas de pantalla dentro de la página (zoom 1, ya rotadas)
    pdf: fitz.Point | None    # coordenadas PDF sin rotar (las que usa PyMuPDF)
    scene: QPointF
    button: Qt.MouseButton
    buttons: Qt.MouseButtons
    modifiers: Qt.KeyboardModifiers
    qevent: object = None


def _unsigned_sig_rects(page) -> list:
    out = []
    try:
        doc = page.parent
        for w in page.widgets(types=[fitz.PDF_WIDGET_TYPE_SIGNATURE]) or []:
            x = w.xref
            v = doc.xref_get_key(x, "V")[0]
            if v == "null":
                par = doc.xref_get_key(x, "Parent")
                if par[0] == "xref":
                    v = doc.xref_get_key(int(par[1].split()[0]), "V")[0]
            if v == "null":
                out.append(fitz.Rect(w.rect))
    except Exception:  # noqa: BLE001
        pass
    return out


class PageItem(QGraphicsItem):
    """Una página: sombra, fondo blanco, imagen renderizada y marcas (búsqueda/selección)."""

    def __init__(self, index: int, w: float, h: float):
        super().__init__()
        self.index = index
        self.w = w
        self.h = h
        self.pix: QPixmap | None = None
        self.pix_rect = QRectF()
        self.pix_scale = 0.0
        self.marks: list[tuple[QRectF, QColor]] = []
        self.sig_rects: list[QRectF] = []   # campos de firma sin firmar (se dibuja un aviso propio)
        self.setFlag(QGraphicsItem.ItemUsesExtendedStyleOption, False)
        self.setCacheMode(QGraphicsItem.NoCache)

    def boundingRect(self) -> QRectF:
        return QRectF(-6, -6, self.w + 12, self.h + 12)

    def page_rect(self) -> QRectF:
        return QRectF(0, 0, self.w, self.h)

    def paint(self, painter: QPainter, option, widget=None):
        dark = theme().is_dark
        painter.setPen(Qt.NoPen)
        # sombra suave
        for i, alpha in enumerate((28, 18, 10) if not dark else (90, 60, 30)):
            d = (i + 1) * 0.9 / max(painter.transform().m11(), 0.01)
            painter.setBrush(QColor(0, 0, 0, alpha))
            painter.drawRect(QRectF(-d * 0.3, -d * 0.1, self.w + d * 0.6, self.h + d * 1.0))
        painter.setBrush(QColor("#ffffff"))
        painter.drawRect(self.page_rect())
        if self.pix is not None and not self.pix.isNull():
            painter.setRenderHint(QPainter.SmoothPixmapTransform, True)
            painter.drawPixmap(self.pix_rect, self.pix, QRectF(self.pix.rect()))
        for r in self.sig_rects:
            self._paint_sig_placeholder(painter, r)
        for rect, color in self.marks:
            painter.setBrush(color)
            painter.drawRect(rect)

    @staticmethod
    def _paint_sig_placeholder(painter: QPainter, r: QRectF):
        painter.save()
        px = 1.0 / max(painter.transform().m11(), 0.01)
        painter.setPen(QPen(QColor(115, 140, 190), px))
        painter.setBrush(QColor(246, 248, 255))
        painter.drawRect(r)
        line_y = r.bottom() - max(4.0, r.height() * 0.30)
        painter.setPen(QPen(QColor(140, 153, 178), px * 0.9))
        painter.drawLine(QPointF(r.left() + 6, line_y), QPointF(r.right() - 6, line_y))
        f = painter.font()
        f.setPixelSize(max(1, int(max(6.0, min(11.0, r.height() * 0.28)))))
        painter.setFont(f)
        painter.setPen(QColor(100, 115, 140))
        painter.drawText(QRectF(r.left(), r.top(), r.width(), line_y - r.top() - 2),
                         Qt.AlignHCenter | Qt.AlignBottom, "Firmar aquí")
        painter.restore()


class PdfView(QGraphicsView):
    currentPageChanged = Signal(int)
    zoomChanged = Signal(float)
    pageCountChanged = Signal(int)
    toolChanged = Signal(object)
    contextRequested = Signal(object, object)  # (ToolEvent, QPoint global)

    def __init__(self, model: PdfDocument, parent=None):
        super().__init__(parent)
        self.setObjectName("PdfView")
        self.model = model
        self._scene = QGraphicsScene(self)
        self.setScene(self._scene)
        self.setFrameShape(QFrame.NoFrame)
        self.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform | QPainter.TextAntialiasing)
        self.setTransformationAnchor(QGraphicsView.NoAnchor)
        self.setResizeAnchor(QGraphicsView.NoAnchor)
        self.setViewportUpdateMode(QGraphicsView.SmartViewportUpdate)
        self.setOptimizationFlag(QGraphicsView.DontAdjustForAntialiasing, True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.setMouseTracking(True)
        self.setAcceptDrops(False)

        self.pages: list[PageItem] = []
        self.zoom = 1.0
        self.fit_mode: str | None = "width"
        self._current_page = 0
        self._tool = None
        self._panning = False
        self._pan_start = QPointF()
        self._space_down = False
        self._editor_mouse = False  # el ratón está interactuando con un editor incrustado
        self._cursor_on_editor = False
        self._search_marks: dict[int, list[QRectF]] = {}
        self._search_current: tuple[int, int] | None = None
        self._selection_marks: dict[int, list[QRectF]] = {}
        self._first_layout = True
        # reglas y cuadrícula
        from .rulers import PT_PER_CM, Ruler, RulerCorner
        self.grid_visible = False
        self.grid_step = PT_PER_CM / 2.0    # 5 mm
        self.rulers_visible = False
        self._hruler = Ruler(self, True)
        self._vruler = Ruler(self, False)
        self._corner = RulerCorner(self)

        self._render_timer = QTimer(self)
        self._render_timer.setSingleShot(True)
        self._render_timer.setInterval(15)
        self._render_timer.timeout.connect(self._render_step)

        self.verticalScrollBar().valueChanged.connect(self._on_scrolled)
        self.horizontalScrollBar().valueChanged.connect(self._on_scrolled)
        self.verticalScrollBar().valueChanged.connect(self._update_rulers)
        self.horizontalScrollBar().valueChanged.connect(self._update_rulers)
        self.zoomChanged.connect(self._update_rulers)
        self.currentPageChanged.connect(self._update_rulers)

        model.pagesChanged.connect(self.invalidate_pages)
        model.structureChanged.connect(self.rebuild)
        theme().changed.connect(self._apply_theme)
        self._apply_theme()
        self.rebuild()

    # ------------------------------------------------------------------ tema
    def _apply_theme(self):
        self.setBackgroundBrush(QColor(colors().canvas))
        self.viewport().update()

    # ------------------------------------------------------------------ disposición
    def rebuild(self):
        """Recalcula la disposición de páginas (tras abrir, deshacer, reordenar...)."""
        keep_page = self._current_page
        keep_frac = self._page_scroll_fraction()
        for p in self.pages:
            self._scene.removeItem(p)
        self.pages = []
        doc = self.model.doc
        sizes = []
        for i in range(doc.page_count):
            r = doc.load_page(i).rect
            sizes.append((r.width, r.height))
        maxw = max((w for w, _ in sizes), default=595.0)
        y = MARGIN
        for i, (w, h) in enumerate(sizes):
            item = PageItem(i, w, h)
            item.setPos((maxw - w) / 2 + MARGIN, y)
            self._scene.addItem(item)
            self.pages.append(item)
            y += h + PAGE_GAP
        total_h = y - PAGE_GAP + MARGIN
        self._scene.setSceneRect(QRectF(0, 0, maxw + 2 * MARGIN, max(total_h, 100)))
        self._apply_marks()
        self.pageCountChanged.emit(len(self.pages))
        if self._first_layout:
            self._first_layout = False
            QTimer.singleShot(0, self._initial_fit)
        else:
            if self.fit_mode:
                self._apply_fit(keep_anchor=False)
            keep_page = min(keep_page, len(self.pages) - 1)
            if keep_page >= 0:
                self.go_to_page(keep_page, frac=keep_frac)
        self.schedule_render()

    def _initial_fit(self):
        self._apply_fit(keep_anchor=False)
        self.go_to_page(0)
        self.schedule_render()

    def max_page_width(self) -> float:
        return max((p.w for p in self.pages), default=595.0)

    # ------------------------------------------------------------------ reglas y cuadrícula
    def set_rulers_visible(self, on: bool):
        from .rulers import RULER
        self.rulers_visible = bool(on)
        m = RULER if on else 0
        self.setViewportMargins(m, m, 0, 0)
        for w in (self._hruler, self._vruler, self._corner):
            w.setVisible(self.rulers_visible)
        self._layout_rulers()

    def set_grid_visible(self, on: bool):
        self.grid_visible = bool(on)
        self.viewport().update()

    def _layout_rulers(self):
        from .rulers import RULER
        if not self.rulers_visible:
            return
        vp = self.viewport().geometry()
        self._hruler.setGeometry(vp.left(), vp.top() - RULER, vp.width(), RULER)
        self._vruler.setGeometry(vp.left() - RULER, vp.top(), RULER, vp.height())
        self._corner.setGeometry(vp.left() - RULER, vp.top() - RULER, RULER, RULER)
        self._update_rulers()

    def _update_rulers(self, *_):
        if self.rulers_visible:
            self._hruler.update()
            self._vruler.update()

    def set_ruler_span(self, pno: int, local: QRectF | None):
        """Resalta en las reglas la zona que ocupa `local` (párrafo que se mueve o se edita)."""
        if local is None or pno < 0 or pno >= len(self.pages):
            self._hruler.span = self._vruler.span = None
        else:
            a = self.mapFromScene(self.pages[pno].pos() + local.topLeft())
            b = self.mapFromScene(self.pages[pno].pos() + local.bottomRight())
            self._hruler.span = (float(a.x()), float(b.x()))
            self._vruler.span = (float(a.y()), float(b.y()))
        self._update_rulers()

    def drawForeground(self, painter, rect):
        super().drawForeground(painter, rect)
        if self.grid_visible:
            from .rulers import draw_grid
            draw_grid(self, painter, rect)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._layout_rulers()
        if self.fit_mode:
            self._apply_fit(keep_anchor=True)
        self.schedule_render()

    # ------------------------------------------------------------------ zoom
    def set_zoom(self, z: float, anchor_viewport: QPointF | None = None, keep_fit: bool = False):
        z = max(MIN_ZOOM, min(MAX_ZOOM, z))
        if not keep_fit:
            self.fit_mode = None
        if anchor_viewport is None:
            anchor_viewport = QPointF(self.viewport().width() / 2, self.viewport().height() / 2)
        scene_anchor = self.mapToScene(anchor_viewport.toPoint())
        self.zoom = z
        self.setTransform(QTransform.fromScale(z, z))
        new_vp = self.mapFromScene(scene_anchor)
        delta = new_vp - anchor_viewport.toPoint()
        self.horizontalScrollBar().setValue(self.horizontalScrollBar().value() + delta.x())
        self.verticalScrollBar().setValue(self.verticalScrollBar().value() + delta.y())
        self.zoomChanged.emit(z)
        self.schedule_render()
        if self._tool is not None and hasattr(self._tool, "on_view_changed"):
            self._tool.on_view_changed()

    def zoom_in(self):
        for s in ZOOM_STEPS:
            if s > self.zoom + 1e-3:
                self.set_zoom(s)
                return
        self.set_zoom(MAX_ZOOM)

    def zoom_out(self):
        for s in reversed(ZOOM_STEPS):
            if s < self.zoom - 1e-3:
                self.set_zoom(s)
                return
        self.set_zoom(MIN_ZOOM)

    def fit_width(self):
        self.fit_mode = "width"
        self._apply_fit(keep_anchor=True)

    def fit_page(self):
        self.fit_mode = "page"
        self._apply_fit(keep_anchor=False)
        self.go_to_page(self._current_page)

    def _apply_fit(self, keep_anchor: bool):
        if not self.pages:
            return
        vw = max(self.viewport().width() - 2, 50)
        vh = max(self.viewport().height() - 2, 50)
        if self.fit_mode == "width":
            sb = self.verticalScrollBar().sizeHint().width() if not self.verticalScrollBar().isVisible() else 0
            z = (vw - sb - 8) / (self.max_page_width() + 2 * MARGIN)
        elif self.fit_mode == "page":
            p = self.pages[min(self._current_page, len(self.pages) - 1)]
            z = min((vw - 8) / (p.w + 2 * MARGIN), (vh - 8) / (p.h + 2 * PAGE_GAP))
        else:
            return
        mode = self.fit_mode
        page, frac = self._current_page, self._page_scroll_fraction()
        self.set_zoom(z, keep_fit=True)
        self.fit_mode = mode
        if keep_anchor:
            self.go_to_page(page, frac=frac)

    def wheelEvent(self, event):
        if event.modifiers() & Qt.ControlModifier:
            steps = event.angleDelta().y() / 120.0
            if steps:
                factor = 1.15 ** steps
                self.set_zoom(self.zoom * factor, anchor_viewport=event.position())
            event.accept()
            return
        super().wheelEvent(event)

    def viewportEvent(self, event):
        # pellizcar en el trackpad (Mac, y Windows con panel de precisión) para acercar o alejar
        if event.type() == QEvent.NativeGesture and event.gestureType() == Qt.ZoomNativeGesture:
            self.set_zoom(self.zoom * (1.0 + event.value()), anchor_viewport=event.position())
            event.accept()
            return True
        return super().viewportEvent(event)

    # ------------------------------------------------------------------ navegación
    def _page_scroll_fraction(self) -> float:
        if not self.pages or self._current_page >= len(self.pages):
            return 0.0
        item = self.pages[self._current_page]
        top = self.mapToScene(0, 0).y()
        return max(0.0, min(1.0, (top - item.y()) / max(item.h, 1)))

    def go_to_page(self, index: int, frac: float = 0.0, pdf_y: float | None = None):
        if not self.pages:
            return
        index = max(0, min(index, len(self.pages) - 1))
        item = self.pages[index]
        if pdf_y is not None:
            y = item.y() + pdf_y - 20
        else:
            y = item.y() + frac * item.h - (PAGE_GAP / 2 if frac == 0 else 0)
        vp_top_scene = y
        self.verticalScrollBar().setValue(int(round(vp_top_scene * self.zoom)) - 0)
        # centrar horizontalmente si la página es más estrecha que la vista
        self._set_current(index)
        self.schedule_render()

    def ensure_visible_rect(self, index: int, rect: QRectF, margin: int = 60):
        if 0 <= index < len(self.pages):
            item = self.pages[index]
            self.ensureVisible(rect.translated(item.pos()), margin, margin)
            self.schedule_render()

    def next_page(self):
        self.go_to_page(self._current_page + 1)

    def prev_page(self):
        self.go_to_page(self._current_page - 1)

    def current_page(self) -> int:
        return self._current_page

    def _set_current(self, idx: int):
        if idx != self._current_page:
            self._current_page = idx
            self.currentPageChanged.emit(idx)

    def _on_scrolled(self, *_):
        if self.pages:
            vr = self.visible_scene_rect()
            probe = vr.top() + vr.height() * 0.35
            idx = self._page_index_at_y(probe)
            if idx is not None:
                self._set_current(idx)
        self.schedule_render()
        if self._tool is not None and hasattr(self._tool, "on_view_changed"):
            self._tool.on_view_changed()

    def _page_index_at_y(self, y: float) -> int | None:
        if not self.pages:
            return None
        lo, hi = 0, len(self.pages) - 1
        while lo < hi:
            mid = (lo + hi + 1) // 2
            if self.pages[mid].y() - PAGE_GAP / 2 <= y:
                lo = mid
            else:
                hi = mid - 1
        return lo

    def visible_scene_rect(self) -> QRectF:
        return self.mapToScene(self.viewport().rect()).boundingRect()

    def visible_pages(self, extra: int = 0) -> list[int]:
        if not self.pages:
            return []
        vr = self.visible_scene_rect()
        a = self._page_index_at_y(vr.top()) or 0
        b = self._page_index_at_y(vr.bottom()) or 0
        a = max(0, a - extra)
        b = min(len(self.pages) - 1, b + extra)
        return list(range(a, b + 1))

    # ------------------------------------------------------------------ geometría
    def page_at(self, scene_pos: QPointF, tolerance: float = 0.0) -> int:
        idx = self._page_index_at_y(scene_pos.y())
        if idx is None:
            return -1
        item = self.pages[idx]
        local = scene_pos - item.pos()
        if -tolerance <= local.x() <= item.w + tolerance and -tolerance <= local.y() <= item.h + tolerance:
            return idx
        return -1

    def nearest_page(self, scene_pos: QPointF) -> int:
        idx = self._page_index_at_y(scene_pos.y())
        return -1 if idx is None else idx

    def page_matrices(self, index: int) -> tuple[fitz.Matrix, fitz.Matrix]:
        page = self.model.doc.load_page(index)
        return page.rotation_matrix, page.derotation_matrix

    def local_to_pdf(self, index: int, local: QPointF) -> fitz.Point:
        _, derot = self.page_matrices(index)
        return fitz.Point(local.x(), local.y()) * derot

    def pdf_rect_to_local(self, index: int, rect) -> QRectF:
        rot, _ = self.page_matrices(index)
        r = fitz.Rect(rect) * rot
        r.normalize()
        return QRectF(r.x0, r.y0, r.width, r.height)

    def pdf_point_to_local(self, index: int, pt) -> QPointF:
        rot, _ = self.page_matrices(index)
        p = fitz.Point(pt) * rot
        return QPointF(p.x, p.y)

    def local_rect_to_pdf(self, index: int, rect: QRectF) -> fitz.Rect:
        _, derot = self.page_matrices(index)
        r = fitz.Rect(rect.left(), rect.top(), rect.right(), rect.bottom()) * derot
        r.normalize()
        return r

    def local_to_viewport(self, index: int, local: QPointF) -> QPointF:
        item = self.pages[index]
        return QPointF(self.mapFromScene(item.pos() + local))

    def local_rect_to_viewport(self, index: int, rect: QRectF) -> QRectF:
        item = self.pages[index]
        tl = self.mapFromScene(item.pos() + rect.topLeft())
        br = self.mapFromScene(item.pos() + rect.bottomRight())
        return QRectF(QPointF(tl), QPointF(br)).normalized()

    # ------------------------------------------------------------------ renderizado
    def schedule_render(self):
        if not self._render_timer.isActive():
            self._render_timer.start()

    def invalidate_pages(self, indexes: list[int]):
        for i in indexes:
            if 0 <= i < len(self.pages):
                self.pages[i].pix_scale = -1.0  # fuerza nuevo render, se conserva la imagen vieja mientras
        self.schedule_render()

    def invalidate_all(self):
        self.invalidate_pages(list(range(len(self.pages))))

    def _needed_clip(self, item: PageItem, scale: float) -> QRectF | None:
        """None = página completa; si no, zona visible (con margen) en coords locales."""
        if item.w * item.h * scale * scale <= FULL_RENDER_MAX_PIXELS:
            return None
        vr = self.visible_scene_rect().translated(-item.pos())
        mx, my = vr.width() * 0.5, vr.height() * 0.5
        clip = vr.adjusted(-mx, -my, mx, my).intersected(item.page_rect())
        return clip if not clip.isEmpty() else None

    def _needs_render(self, item: PageItem, scale: float) -> bool:
        if item.pix is None or abs(item.pix_scale - scale) > 1e-6:
            return True
        clip = self._needed_clip(item, scale)
        if clip is None:
            return item.pix_rect != item.page_rect()
        return not item.pix_rect.contains(self.visible_scene_rect().translated(-item.pos()).intersected(item.page_rect()))

    def _render_step(self):
        if not self.pages:
            return
        scale = self.zoom * self.devicePixelRatioF()
        visible = self.visible_pages(extra=1)
        if not visible:
            return
        center = self._current_page
        visible.sort(key=lambda i: abs(i - center))
        for idx in visible:
            item = self.pages[idx]
            if self._needs_render(item, scale):
                self._render_page(item, scale)
                self._render_timer.start(0)
                break
        else:
            keep = set(self.visible_pages(extra=4))
            for i, item in enumerate(self.pages):
                if i not in keep and item.pix is not None:
                    item.pix = None
                    item.pix_scale = 0.0

    def _render_page(self, item: PageItem, scale: float):
        try:
            page = self.model.doc.load_page(item.index)
            clip_local = self._needed_clip(item, scale)
            if clip_local is not None and page.rotation != 0:
                clip_local = None
                scale = min(scale, (FULL_RENDER_MAX_PIXELS / max(item.w * item.h, 1)) ** 0.5)
            mat = fitz.Matrix(scale, scale)
            if clip_local is None:
                pix = page.get_pixmap(matrix=mat, alpha=False, annots=True)
                rect = item.page_rect()
            else:
                clip = fitz.Rect(clip_local.left(), clip_local.top(), clip_local.right(), clip_local.bottom())
                pix = page.get_pixmap(matrix=mat, alpha=False, annots=True, clip=clip)
                rect = QRectF(clip_local)
            img = QImage(pix.samples, pix.width, pix.height, pix.stride, QImage.Format_RGB888).copy()
            item.pix = QPixmap.fromImage(img)
            item.pix_rect = rect
            item.sig_rects = [self.pdf_rect_to_local(item.index, r) for r in _unsigned_sig_rects(page)]
            item.pix_scale = self.zoom * self.devicePixelRatioF()
        except Exception:  # noqa: BLE001 - una página corrupta no debe tumbar la app
            item.pix = None
            item.pix_scale = self.zoom * self.devicePixelRatioF()
            item.pix_rect = item.page_rect()
        item.update()

    def render_page_image(self, index: int, scale: float) -> QImage:
        page = self.model.doc.load_page(index)
        pix = page.get_pixmap(matrix=fitz.Matrix(scale, scale), alpha=False, annots=True)
        return QImage(pix.samples, pix.width, pix.height, pix.stride, QImage.Format_RGB888).copy()

    # ------------------------------------------------------------------ marcas
    def set_search_marks(self, marks: dict[int, list[QRectF]], current: tuple[int, int] | None = None):
        self._search_marks = marks
        self._search_current = current
        self._apply_marks()

    def set_selection_marks(self, marks: dict[int, list[QRectF]]):
        self._selection_marks = marks
        self._apply_marks()

    def _apply_marks(self):
        sel = QColor(colors().accent)
        sel.setAlpha(80)
        hit = QColor(255, 210, 0, 110)
        cur = QColor(255, 120, 0, 140)
        for item in self.pages:
            marks = []
            for j, r in enumerate(self._search_marks.get(item.index, [])):
                is_cur = self._search_current == (item.index, j)
                marks.append((r, cur if is_cur else hit))
            for r in self._selection_marks.get(item.index, []):
                marks.append((r, sel))
            if marks or item.marks:
                item.marks = marks
                item.update()

    # ------------------------------------------------------------------ herramientas
    @property
    def tool(self):
        return self._tool

    def set_tool(self, tool):
        if self._tool is not None:
            try:
                self._tool.deactivate()
            except Exception:  # noqa: BLE001
                pass
        self._tool = tool
        if tool is not None:
            tool.activate()
            self.viewport().setCursor(tool.cursor())
        else:
            self.viewport().unsetCursor()
        self.toolChanged.emit(tool)

    def _make_event(self, ev) -> ToolEvent:
        pos = ev.position() if hasattr(ev, "position") else QPointF(ev.pos())
        scene = self.mapToScene(pos.toPoint())
        idx = self.page_at(scene)
        local = QPointF()
        pdf = None
        if idx >= 0:
            local = scene - self.pages[idx].pos()
            pdf = self.local_to_pdf(idx, local)
        btn = ev.button() if hasattr(ev, "button") else Qt.NoButton
        btns = ev.buttons() if hasattr(ev, "buttons") else Qt.NoButton
        return ToolEvent(idx, local, pdf, scene, btn, btns, ev.modifiers(), ev)

    def make_event_for_page(self, ev, index: int) -> ToolEvent:
        """Como _make_event pero forzando la página (útil al arrastrar fuera de ella)."""
        pos = ev.position() if hasattr(ev, "position") else QPointF(ev.pos())
        scene = self.mapToScene(pos.toPoint())
        item = self.pages[index]
        local = scene - item.pos()
        local = QPointF(min(max(local.x(), 0), item.w), min(max(local.y(), 0), item.h))
        pdf = self.local_to_pdf(index, local)
        return ToolEvent(index, local, pdf, scene, ev.button(), ev.buttons(), ev.modifiers(), ev)

    # ------------------------------------------------------------------ editores incrustados
    def editing_proxy(self) -> QGraphicsProxyWidget | None:
        """Editor incrustado en la página (texto, cuadro de texto, campo…) que tiene el foco del teclado."""
        sc = self.scene()
        item = sc.focusItem() if sc is not None else None
        while item is not None:
            if isinstance(item, QGraphicsProxyWidget) and item.isVisible():
                return item
            item = item.parentItem()
        return None

    def proxy_at(self, pos) -> QGraphicsProxyWidget | None:
        """Editor incrustado bajo un punto del área visible (coordenadas del viewport)."""
        pt = pos.toPoint() if hasattr(pos, "toPoint") else pos
        for item in self.items(pt):
            it = item
            while it is not None:
                if isinstance(it, QGraphicsProxyWidget) and it.isVisible():
                    return it
                it = it.parentItem()
        return None

    # ------------------------------------------------------------------ ratón
    def mousePressEvent(self, ev):
        if ev.button() != Qt.MiddleButton and not self._space_down and self.proxy_at(ev.position()) is not None:
            # clic dentro de un editor: lo gestiona el propio editor (cursor, selección, menú…)
            self._editor_mouse = True
            super().mousePressEvent(ev)
            return
        self._editor_mouse = False
        if ev.button() == Qt.MiddleButton or (ev.button() == Qt.LeftButton and self._space_down) or (
                ev.button() == Qt.LeftButton and self._tool is not None and getattr(self._tool, "pans", False)):
            self._panning = True
            self._pan_start = ev.position()
            self.viewport().setCursor(Qt.ClosedHandCursor)
            ev.accept()
            return
        if self._tool is not None and self._tool.press(self._make_event(ev)):
            ev.accept()
            return
        super().mousePressEvent(ev)

    def mouseMoveEvent(self, ev):
        if self.rulers_visible:
            pos = ev.position()
            self._hruler.marker = pos.x()
            self._vruler.marker = pos.y()
            self._update_rulers()
        if self._editor_mouse:
            super().mouseMoveEvent(ev)
            return
        if self._panning:
            d = ev.position() - self._pan_start
            self._pan_start = ev.position()
            self.horizontalScrollBar().setValue(self.horizontalScrollBar().value() - int(d.x()))
            self.verticalScrollBar().setValue(self.verticalScrollBar().value() - int(d.y()))
            ev.accept()
            return
        over_editor = not ev.buttons() and not self._space_down and self.proxy_at(ev.position()) is not None
        if over_editor != self._cursor_on_editor:
            self._cursor_on_editor = over_editor
            if over_editor:
                self.viewport().setCursor(Qt.IBeamCursor)
            elif self._tool is not None:
                self.viewport().setCursor(self._tool.cursor())
        if over_editor:
            super().mouseMoveEvent(ev)
            return
        if self._tool is not None:
            te = self._make_event(ev)
            if ev.buttons() & Qt.LeftButton:
                if self._tool.move(te):
                    self._autoscroll(ev.position())
                    ev.accept()
                    return
            else:
                self._tool.hover(te)
        super().mouseMoveEvent(ev)

    def mouseReleaseEvent(self, ev):
        if self._editor_mouse:
            if not ev.buttons():
                self._editor_mouse = False
            super().mouseReleaseEvent(ev)
            return
        if self._panning and ev.button() in (Qt.MiddleButton, Qt.LeftButton):
            self._panning = False
            if self._space_down or (self._tool is not None and getattr(self._tool, "pans", False)):
                self.viewport().setCursor(Qt.OpenHandCursor)
            elif self._tool is not None:
                self.viewport().setCursor(self._tool.cursor())
            else:
                self.viewport().unsetCursor()
            ev.accept()
            return
        if self._tool is not None and self._tool.release(self._make_event(ev)):
            ev.accept()
            return
        super().mouseReleaseEvent(ev)

    def mouseDoubleClickEvent(self, ev):
        if ev.button() != Qt.MiddleButton and self.proxy_at(ev.position()) is not None:
            self._editor_mouse = True
            super().mouseDoubleClickEvent(ev)
            return
        if self._tool is not None and self._tool.double_click(self._make_event(ev)):
            ev.accept()
            return
        super().mouseDoubleClickEvent(ev)

    def contextMenuEvent(self, ev):
        if self.proxy_at(ev.pos()) is not None:
            # menú contextual propio del editor (deshacer, cortar, copiar, pegar…)
            super().contextMenuEvent(ev)
            return
        scene = self.mapToScene(ev.pos())
        idx = self.page_at(scene)
        local = scene - self.pages[idx].pos() if idx >= 0 else QPointF()
        pdf = self.local_to_pdf(idx, local) if idx >= 0 else None
        te = ToolEvent(idx, local, pdf, scene, Qt.RightButton, Qt.RightButton, ev.modifiers(), ev)
        if self._tool is not None and self._tool.context_menu(te, ev.globalPos()):
            return
        self.contextRequested.emit(te, ev.globalPos())

    def _autoscroll(self, pos: QPointF):
        vp = self.viewport().rect()
        m = 24
        if pos.y() < m:
            self.verticalScrollBar().setValue(self.verticalScrollBar().value() - 18)
        elif pos.y() > vp.height() - m:
            self.verticalScrollBar().setValue(self.verticalScrollBar().value() + 18)

    def keyPressEvent(self, ev):
        if self.editing_proxy() is not None:
            # escribiendo en un editor incrustado: todas las teclas (espacio, flechas, Inicio/Fin,
            # Supr, Intro…) son para el editor, no para navegar ni para la herramienta
            super().keyPressEvent(ev)
            return
        if ev.key() == Qt.Key_Space and not ev.modifiers():
            if not ev.isAutoRepeat() and not self._space_down:
                self._space_down = True
                self.viewport().setCursor(Qt.OpenHandCursor)
            ev.accept()
            return
        if self._tool is not None and self._tool.key_press(ev):
            ev.accept()
            return
        key = ev.key()
        if key == Qt.Key_PageDown or (key == Qt.Key_Right and not ev.modifiers()):
            self.next_page()
        elif key == Qt.Key_PageUp or (key == Qt.Key_Left and not ev.modifiers()):
            self.prev_page()
        elif key == Qt.Key_Home and ev.modifiers() & Qt.ControlModifier:
            self.go_to_page(0)
        elif key == Qt.Key_End and ev.modifiers() & Qt.ControlModifier:
            self.go_to_page(len(self.pages) - 1)
        else:
            super().keyPressEvent(ev)

    def keyReleaseEvent(self, ev):
        if ev.key() == Qt.Key_Space and not ev.isAutoRepeat() and self._space_down:
            self._release_space()
            ev.accept()
            return
        super().keyReleaseEvent(ev)

    def _release_space(self):
        self._space_down = False
        self.viewport().setCursor(self._tool.cursor() if self._tool else QCursor(Qt.ArrowCursor))

    def focusOutEvent(self, ev):
        if self._space_down:
            self._release_space()
        self._editor_mouse = False
        super().focusOutEvent(ev)


def cosmetic_pen(color, width: float = 1.0, style=Qt.SolidLine) -> QPen:
    pen = QPen(QColor(color), width, style)
    pen.setCosmetic(True)
    return pen
