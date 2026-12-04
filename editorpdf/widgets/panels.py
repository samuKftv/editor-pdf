"""Paneles laterales: miniaturas, marcadores, comentarios y búsqueda."""
from __future__ import annotations

import os

import pymupdf as fitz
from PySide6.QtCore import QPoint, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QIcon, QImage, QPainter, QPixmap
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QHBoxLayout, QLabel, QLineEdit, QListView,
                               QListWidget, QListWidgetItem, QMenu, QPushButton, QSizePolicy, QToolButton,
                               QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget, QInputDialog)

from .. import icons
from ..document import IMAGE_EXTS
from ..ops import annots as A
from ..ops import text as T
from ..theme import colors

THUMB_W = 116


def panel_title(text: str) -> QLabel:
    lab = QLabel(text)
    lab.setObjectName("PanelTitle")
    return lab


def small_button(icon_name: str, tip: str, slot) -> QToolButton:
    b = QToolButton()
    b.setAutoRaise(True)
    icons.bind(b, icon_name)
    b.setIconSize(QSize(16, 16))
    b.setToolTip(tip)
    b.clicked.connect(slot)
    return b


# =========================================================================== miniaturas
class ThumbList(QListWidget):
    pagesDropped = Signal(list, int)       # filas movidas, fila destino
    filesDropped = Signal(list, int)       # rutas, fila destino

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setViewMode(QListView.IconMode)
        self.setFlow(QListView.LeftToRight)
        self.setWrapping(True)
        self.setResizeMode(QListView.Adjust)
        self.setMovement(QListView.Snap)
        self.setUniformItemSizes(True)
        self.setSpacing(6)
        self.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.setDragEnabled(True)
        self.setAcceptDrops(True)
        self.setDropIndicatorShown(True)
        self.setDragDropMode(QAbstractItemView.DragDrop)
        self.setDefaultDropAction(Qt.MoveAction)
        self.setIconSize(QSize(THUMB_W, int(THUMB_W * 1.42)))
        self.setGridSize(QSize(THUMB_W + 20, int(THUMB_W * 1.42) + 30))
        self.setTextElideMode(Qt.ElideNone)
        self.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)

    def _target_row(self, pos: QPoint) -> int:
        item = self.itemAt(pos)
        if item is None:
            return self.count()
        r = self.visualItemRect(item)
        row = self.row(item)
        return row + 1 if pos.x() > r.center().x() else row

    def dragEnterEvent(self, ev):
        if ev.mimeData().hasUrls() or ev.source() is self:
            ev.acceptProposedAction()
        else:
            ev.ignore()

    def dragMoveEvent(self, ev):
        if ev.mimeData().hasUrls() or ev.source() is self:
            ev.acceptProposedAction()
        else:
            ev.ignore()

    def dropEvent(self, ev):
        target = self._target_row(ev.position().toPoint())
        if ev.source() is self:
            rows = sorted(self.row(i) for i in self.selectedItems())
            ev.setDropAction(Qt.IgnoreAction)
            ev.accept()
            if rows:
                self.pagesDropped.emit(rows, target)
            return
        if ev.mimeData().hasUrls():
            paths = [u.toLocalFile() for u in ev.mimeData().urls() if u.isLocalFile()]
            paths = [p for p in paths if os.path.splitext(p)[1].lower() in ({".pdf"} | IMAGE_EXTS)]
            ev.acceptProposedAction()
            if paths:
                self.filesDropped.emit(paths, target)
            return
        ev.ignore()


class ThumbnailsPanel(QWidget):
    pageActivated = Signal(int)
    actionRequested = Signal(str, list)     # nombre de acción, índices de página
    movePages = Signal(list, int)
    insertFiles = Signal(list, int)

    def __init__(self, parent=None):
        super().__init__(parent)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        head = QHBoxLayout()
        head.setContentsMargins(0, 0, 6, 0)
        head.addWidget(panel_title("Páginas"))
        head.addStretch(1)
        head.addWidget(small_button("rotate-left", "Girar a la izquierda", lambda: self._act("rotate_left")))
        head.addWidget(small_button("rotate-right", "Girar a la derecha", lambda: self._act("rotate_right")))
        head.addWidget(small_button("file-plus-outline", "Insertar página en blanco", lambda: self._act("insert_blank")))
        head.addWidget(small_button("delete-outline", "Eliminar páginas", lambda: self._act("delete")))
        lay.addLayout(head)
        self.list = ThumbList()
        lay.addWidget(self.list, 1)
        self.list.itemClicked.connect(lambda it: self.pageActivated.emit(self.list.row(it)))
        self.list.setContextMenuPolicy(Qt.CustomContextMenu)
        self.list.customContextMenuRequested.connect(self._menu)
        self.list.pagesDropped.connect(self.movePages)
        self.list.filesDropped.connect(self.insertFiles)
        self.list.verticalScrollBar().valueChanged.connect(lambda *_: self._timer.start())
        self.model = None
        self._rendered: set[int] = set()
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(30)
        self._timer.timeout.connect(self._render_visible)
        self._placeholder = None

    def set_model(self, model):
        if self.model is not None:
            try:
                self.model.pagesChanged.disconnect(self.invalidate)
                self.model.structureChanged.disconnect(self.rebuild)
            except (RuntimeError, TypeError):
                pass
        self.model = model
        if model is not None:
            model.pagesChanged.connect(self.invalidate)
            model.structureChanged.connect(self.rebuild)
        self.list.clear()
        self.rebuild()

    def selected_pages(self) -> list[int]:
        return sorted(self.list.row(i) for i in self.list.selectedItems())

    def _act(self, name: str):
        pages = self.selected_pages()
        if not pages and self.list.currentRow() >= 0:
            pages = [self.list.currentRow()]
        self.actionRequested.emit(name, pages)

    def _ph_icon(self) -> QIcon:
        if self._placeholder is None:
            pm = QPixmap(THUMB_W, int(THUMB_W * 1.41))
            pm.fill(QColor("#ffffff"))
            self._placeholder = QIcon()
            self._placeholder.addPixmap(pm, QIcon.Normal)
            self._placeholder.addPixmap(pm, QIcon.Selected)
        return self._placeholder

    def rebuild(self):
        cur = self.list.currentRow()
        if self.model is not None and self.list.count() == self.model.page_count and self.list.count():
            # mismo número de páginas (giro, recorte, deshacer…): se conserva la selección
            self._rendered.clear()
            self._timer.start()
            return
        self.list.clear()
        self._rendered.clear()
        if self.model is None:
            return
        for i in range(self.model.page_count):
            it = QListWidgetItem(self._ph_icon(), str(i + 1))
            it.setTextAlignment(Qt.AlignHCenter)
            it.setFlags(it.flags() | Qt.ItemIsDragEnabled)
            self.list.addItem(it)
        if 0 <= cur < self.list.count():
            self.list.setCurrentRow(cur)
        self._timer.start()

    def invalidate(self, pages: list[int]):
        for p in pages:
            self._rendered.discard(p)
        self._timer.start()

    def set_current(self, idx: int):
        if 0 <= idx < self.list.count() and self.list.currentRow() != idx:
            self.list.blockSignals(True)
            self.list.setCurrentRow(idx)
            self.list.blockSignals(False)
            self.list.scrollToItem(self.list.item(idx))

    def showEvent(self, ev):
        super().showEvent(ev)
        self._timer.start()

    def resizeEvent(self, ev):
        super().resizeEvent(ev)
        self._timer.start()

    def _render_visible(self):
        if self.model is None or not self.isVisible():
            return
        vp = self.list.viewport().rect()
        todo = []
        for i in range(self.list.count()):
            if i in self._rendered:
                continue
            r = self.list.visualItemRect(self.list.item(i))
            if r.intersects(vp.adjusted(0, -200, 0, 400)):
                todo.append(i)
        if not todo:
            return
        i = todo[0]
        try:
            page = self.model.doc.load_page(i)
            dpr = self.devicePixelRatioF()
            scale = THUMB_W * dpr / max(page.rect.width, page.rect.height * 0.705)
            pix = page.get_pixmap(matrix=fitz.Matrix(scale, scale), alpha=False, annots=True)
            img = QImage(pix.samples, pix.width, pix.height, pix.stride, QImage.Format_RGB888).copy()
            pm = QPixmap.fromImage(img)
            pm.setDevicePixelRatio(dpr)
            # marco sutil
            framed = QPixmap(pm.size())
            framed.setDevicePixelRatio(dpr)
            framed.fill(Qt.transparent)
            p = QPainter(framed)
            p.drawPixmap(0, 0, pm)
            p.setPen(QColor(0, 0, 0, 50))
            p.drawRect(QRectF(0, 0, pm.width() / dpr - 1, pm.height() / dpr - 1))
            p.end()
            ic = QIcon()
            ic.addPixmap(framed, QIcon.Normal)
            ic.addPixmap(framed, QIcon.Selected)
            self.list.item(i).setIcon(ic)
        except Exception:  # noqa: BLE001
            pass
        self._rendered.add(i)
        self._timer.start(0)

    def _menu(self, pos):
        if self.list.itemAt(pos) is None:
            return
        pages = self.selected_pages()
        m = QMenu(self)
        items = [
            ("Girar a la izquierda", "rotate_left", "rotate-left"),
            ("Girar a la derecha", "rotate_right", "rotate-right"),
            None,
            ("Insertar página en blanco después", "insert_blank", "file-plus-outline"),
            ("Insertar desde archivo…", "insert_file", "file-import-outline"),
            ("Duplicar", "duplicate", "content-copy"),
            ("Extraer en un PDF nuevo…", "extract", "file-export-outline"),
            ("Recortar márgenes…", "crop", "crop"),
            None,
            ("Eliminar", "delete", "delete-outline"),
        ]
        for entry in items:
            if entry is None:
                m.addSeparator()
                continue
            label, name, ic = entry
            a = m.addAction(icons.icon(ic), label)
            a.triggered.connect(lambda _=False, n=name: self.actionRequested.emit(n, pages))
        m.exec(self.list.viewport().mapToGlobal(pos))


# =========================================================================== marcadores
class OutlinePanel(QWidget):
    pageActivated = Signal(int, float)
    tocEdited = Signal(list)

    def __init__(self, parent=None):
        super().__init__(parent)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        head = QHBoxLayout()
        head.setContentsMargins(0, 0, 6, 0)
        head.addWidget(panel_title("Marcadores"))
        head.addStretch(1)
        head.addWidget(small_button("bookmark-plus-outline", "Añadir marcador en la página actual", self._add))
        head.addWidget(small_button("delete-outline", "Eliminar marcador", self._delete))
        lay.addLayout(head)
        self.tree = QTreeWidget()
        self.tree.setHeaderHidden(True)
        self.tree.itemClicked.connect(self._clicked)
        self.tree.itemDoubleClicked.connect(self._rename)
        lay.addWidget(self.tree, 1)
        self.empty = QLabel("Este documento no tiene marcadores.\nPulsa + para crear uno en la página actual.")
        self.empty.setObjectName("Hint")
        self.empty.setAlignment(Qt.AlignCenter)
        self.empty.setWordWrap(True)
        lay.addWidget(self.empty)
        self.model = None
        self.current_page = lambda: 0

    def set_model(self, model):
        if self.model is not None:
            try:
                self.model.structureChanged.disconnect(self.refresh)
            except (RuntimeError, TypeError):
                pass
        self.model = model
        if model is not None:
            model.structureChanged.connect(self.refresh)
        self.refresh()

    def refresh(self):
        self.tree.clear()
        if self.model is None:
            return
        try:
            toc = self.model.doc.get_toc(simple=False)
        except Exception:  # noqa: BLE001
            toc = []
        parents = {0: self.tree.invisibleRootItem()}
        for entry in toc:
            lvl, title, page = entry[0], entry[1], entry[2]
            dest = entry[3] if len(entry) > 3 else {}
            parent = parents.get(lvl - 1, self.tree.invisibleRootItem())
            it = QTreeWidgetItem(parent, [title])
            y = None
            if isinstance(dest, dict) and dest.get("to") is not None:
                try:
                    y = float(dest["to"].y)
                except Exception:  # noqa: BLE001
                    y = None
            it.setData(0, Qt.UserRole, (page - 1, y))
            parents[lvl] = it
        self.tree.expandToDepth(0)
        self.empty.setVisible(not toc)
        self.tree.setVisible(bool(toc))

    def _clicked(self, it, _col=0):
        page, y = it.data(0, Qt.UserRole) or (-1, None)
        if page is not None and page >= 0:
            self.pageActivated.emit(page, y if y is not None else -1.0)

    def _current_toc(self) -> list:
        out = []

        def walk(item, lvl):
            for i in range(item.childCount()):
                ch = item.child(i)
                page, _y = ch.data(0, Qt.UserRole)
                out.append([lvl, ch.text(0), page + 1])
                walk(ch, lvl + 1)

        walk(self.tree.invisibleRootItem(), 1)
        return out

    def _add(self):
        if self.model is None:
            return
        page = self.current_page()
        title, ok = QInputDialog.getText(self, "Nuevo marcador", "Título del marcador:", text=f"Página {page + 1}")
        if not ok or not title.strip():
            return
        toc = self._current_toc()
        toc.append([1, title.strip(), page + 1])
        toc.sort(key=lambda e: e[2]) if all(e[0] == 1 for e in toc) else None
        self.tocEdited.emit(toc)

    def _delete(self):
        it = self.tree.currentItem()
        if it is None:
            return
        (it.parent() or self.tree.invisibleRootItem()).removeChild(it)
        self.tocEdited.emit(self._current_toc())

    def _rename(self, it, _col=0):
        title, ok = QInputDialog.getText(self, "Renombrar marcador", "Título:", text=it.text(0))
        if ok and title.strip():
            it.setText(0, title.strip())
            self.tocEdited.emit(self._current_toc())


# =========================================================================== comentarios
class CommentsPanel(QWidget):
    annotActivated = Signal(int, int)       # página, xref
    deleteRequested = Signal(int, int)

    def __init__(self, parent=None):
        super().__init__(parent)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        head = QHBoxLayout()
        head.setContentsMargins(0, 0, 6, 0)
        self.title = panel_title("Comentarios")
        head.addWidget(self.title)
        head.addStretch(1)
        head.addWidget(small_button("delete-outline", "Eliminar comentario seleccionado", self._delete))
        lay.addLayout(head)
        self.filter = QLineEdit()
        self.filter.setPlaceholderText("Filtrar comentarios…")
        self.filter.setClearButtonEnabled(True)
        self.filter.textChanged.connect(self.refresh)
        fl = QHBoxLayout()
        fl.setContentsMargins(10, 0, 10, 6)
        fl.addWidget(self.filter)
        lay.addLayout(fl)
        self.tree = QTreeWidget()
        self.tree.setHeaderHidden(True)
        self.tree.setIndentation(10)
        self.tree.setWordWrap(True)
        self.tree.itemClicked.connect(self._clicked)
        lay.addWidget(self.tree, 1)
        self.empty = QLabel("No hay comentarios.\nUsa la pestaña «Comentar» para añadir resaltados, notas y dibujos.")
        self.empty.setObjectName("Hint")
        self.empty.setAlignment(Qt.AlignCenter)
        self.empty.setWordWrap(True)
        lay.addWidget(self.empty)
        self.model = None
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(250)
        self._timer.timeout.connect(self.refresh)

    def set_model(self, model):
        if self.model is not None:
            try:
                self.model.pagesChanged.disconnect(self._schedule)
                self.model.structureChanged.disconnect(self._schedule)
            except (RuntimeError, TypeError):
                pass
        self.model = model
        if model is not None:
            model.pagesChanged.connect(self._schedule)
            model.structureChanged.connect(self._schedule)
        self.refresh()

    def _schedule(self, *_):
        if self.isVisible():
            self._timer.start()

    def showEvent(self, ev):
        super().showEvent(ev)
        self.refresh()

    def refresh(self):
        self.tree.clear()
        if self.model is None:
            return
        items = A.list_annotations(self.model.doc)
        flt = self.filter.text().strip().lower()
        if flt:
            items = [a for a in items if flt in (a["content"] or "").lower() or flt in a["author"].lower()
                     or flt in a["type_name"].lower()]
        by_page: dict[int, QTreeWidgetItem] = {}
        for a in items:
            parent = by_page.get(a["page"])
            if parent is None:
                parent = QTreeWidgetItem(self.tree, [f"Página {a['page'] + 1}"])
                f = parent.font(0)
                f.setBold(True)
                parent.setFont(0, f)
                parent.setFlags(parent.flags() & ~Qt.ItemIsSelectable)
                by_page[a["page"]] = parent
            meta = " · ".join(x for x in (a["type_name"], a["author"], a["date"]) if x)
            content = (a["content"] or "").strip().replace("\n", " ")
            if len(content) > 140:
                content = content[:140] + "…"
            it = QTreeWidgetItem(parent, [meta + (f"\n{content}" if content else "")])
            col = QColor.fromRgbF(*[max(0.0, min(1.0, c)) for c in a["color"][:3]]) if a["color"] else QColor("gray")
            pm = QPixmap(12, 12)
            pm.fill(col)
            it.setIcon(0, QIcon(pm))
            it.setData(0, Qt.UserRole, (a["page"], a["xref"]))
            it.setToolTip(0, a["content"] or a["type_name"])
        self.tree.expandAll()
        self.title.setText(f"Comentarios ({len(items)})" if items else "Comentarios")
        self.empty.setVisible(not items)
        self.tree.setVisible(bool(items))

    def _clicked(self, it, _col=0):
        data = it.data(0, Qt.UserRole)
        if data:
            self.annotActivated.emit(*data)

    def _delete(self):
        it = self.tree.currentItem()
        if it is None or not it.data(0, Qt.UserRole):
            return
        self.deleteRequested.emit(*it.data(0, Qt.UserRole))


# =========================================================================== búsqueda
class SearchPanel(QWidget):
    resultActivated = Signal(int, object)   # página, Rect
    resultsChanged = Signal(object, object)   # {página: [Rect]}, actual (página, idx)
    replaceRequested = Signal(bool)           # True = reemplazar todo, False = solo la coincidencia actual

    def __init__(self, parent=None):
        super().__init__(parent)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        lay.addWidget(panel_title("Buscar"))
        box = QVBoxLayout()
        box.setContentsMargins(10, 0, 10, 8)
        box.setSpacing(6)
        row = QHBoxLayout()
        self.edit = QLineEdit()
        self.edit.setPlaceholderText("Texto a buscar…")
        self.edit.setClearButtonEnabled(True)
        self.edit.returnPressed.connect(self._enter)
        row.addWidget(self.edit, 1)
        self.prev_btn = small_button("chevron-up", "Anterior (Mayús+F3)", self.prev)
        self.next_btn = small_button("chevron-down", "Siguiente (F3)", self.next)
        row.addWidget(self.prev_btn)
        row.addWidget(self.next_btn)
        box.addLayout(row)
        rrow = QHBoxLayout()
        self.repl = QLineEdit()
        self.repl.setPlaceholderText("Reemplazar por…")
        self.repl.setClearButtonEnabled(True)
        self.repl.returnPressed.connect(lambda: self.replaceRequested.emit(False))
        rrow.addWidget(self.repl, 1)
        box.addLayout(rrow)
        brow = QHBoxLayout()
        self.repl_one = QPushButton("Reemplazar")
        self.repl_one.setToolTip("Reemplazar la coincidencia marcada y pasar a la siguiente")
        icons.bind(self.repl_one, "find-replace", "tone:blue")
        self.repl_one.clicked.connect(lambda: self.replaceRequested.emit(False))
        self.repl_all = QPushButton("Reemplazar todo")
        self.repl_all.setToolTip("Reemplazar todas las coincidencias del documento (se puede deshacer)")
        icons.bind(self.repl_all, "find-replace", "tone:magenta")
        self.repl_all.clicked.connect(lambda: self.replaceRequested.emit(True))
        brow.addWidget(self.repl_one, 1)
        box.addLayout(brow)
        brow2 = QHBoxLayout()
        brow2.addWidget(self.repl_all, 1)
        box.addLayout(brow2)
        opts = QHBoxLayout()
        self.case = QCheckBox("Mayúsculas")
        self.whole = QCheckBox("Palabra completa")
        opts.addWidget(self.case)
        opts.addWidget(self.whole)
        opts.addStretch(1)
        box.addLayout(opts)
        self.info = QLabel("")
        self.info.setObjectName("Hint")
        box.addWidget(self.info)
        lay.addLayout(box)
        self.list = QListWidget()
        self.list.setWordWrap(True)
        self.list.itemClicked.connect(lambda it: self._goto(self.list.row(it)))
        lay.addWidget(self.list, 1)
        self.model = None
        self.hits: list = []
        self.index = -1
        self._last = None

    def set_model(self, model):
        self.model = model
        self.clear()

    def clear(self):
        self.hits = []
        self.index = -1
        self._last = None
        self.list.clear()
        self.info.setText("")
        self.resultsChanged.emit({}, None)

    def focus(self, text: str | None = None):
        if text:
            self.edit.setText(text)
        self.edit.setFocus()
        self.edit.selectAll()
        if text:
            self.run()

    def _enter(self):
        key = (self.edit.text(), self.case.isChecked(), self.whole.isChecked())
        if key == self._last and self.hits:
            self.next()
        else:
            self.run()

    def run(self):
        if self.model is None:
            return
        needle = self.edit.text().strip()
        self.list.clear()
        if not needle:
            self.clear()
            return
        self._last = (self.edit.text(), self.case.isChecked(), self.whole.isChecked())
        self.hits = T.search(self.model.doc, needle, self.case.isChecked(), self.whole.isChecked())
        for pno, _r, ctx in self.hits:
            snippet = ctx if len(ctx) < 120 else ctx[:117] + "…"
            it = QListWidgetItem(f"Pág. {pno + 1}:  {snippet}")
            self.list.addItem(it)
        n = len(self.hits)
        pages = len({h[0] for h in self.hits})
        self.info.setText("Sin resultados." if n == 0 else f"{n} resultado{'s' if n != 1 else ''} en "
                          f"{pages} página{'s' if pages != 1 else ''}.")
        self.index = -1
        if n:
            self._goto(0)
        else:
            self.resultsChanged.emit({}, None)

    def _marks(self) -> dict:
        out: dict[int, list] = {}
        for pno, r, _c in self.hits:
            out.setdefault(pno, []).append(r)
        return out

    def _goto(self, i: int):
        if not self.hits:
            return
        self.index = i % len(self.hits)
        pno, rect, _ = self.hits[self.index]
        idx_in_page = sum(1 for h in self.hits[: self.index] if h[0] == pno)
        self.list.setCurrentRow(self.index)
        self.resultsChanged.emit(self._marks(), (pno, idx_in_page))
        self.resultActivated.emit(pno, rect)

    def next(self):
        if self.hits:
            self._goto(self.index + 1)
        else:
            self.run()

    def prev(self):
        if self.hits:
            self._goto(self.index - 1)

    def current_hit(self):
        if 0 <= self.index < len(self.hits):
            return self.hits[self.index]
        return None

    def rerun(self, keep_index: int = 0):
        """Repite la búsqueda tras reemplazar y se coloca en la coincidencia `keep_index`."""
        self._last = None
        self.run()
        if self.hits:
            self._goto(min(keep_index, len(self.hits) - 1))
