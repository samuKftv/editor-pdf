"""Diálogos generales: combinar, dividir, numerar, marca de agua, exportar, OCR, propiedades, ajustes…"""
from __future__ import annotations

import os

import pymupdf as fitz
from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QAbstractItemView, QButtonGroup, QCheckBox, QComboBox, QDialog, QDialogButtonBox,
                               QDoubleSpinBox, QFileDialog, QFormLayout, QGridLayout, QGroupBox, QHBoxLayout,
                               QLabel, QLineEdit, QListWidget, QListWidgetItem, QMessageBox, QPlainTextEdit,
                               QPushButton, QRadioButton, QSlider, QSpinBox, QTabWidget, QVBoxLayout, QWidget)

from ..platform import SYSTEM_NAME
from .. import APP_NAME, __version__, icons
from ..document import IMAGE_EXTS
from ..ops import ocr as O
from ..ops import pages as P
from ..settings import settings
from ..theme import colors
from ..widgets.colorbutton import ColorButton


class BaseDialog(QDialog):
    def __init__(self, parent, title: str, ok_text: str = "Aceptar", min_width: int = 460):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setMinimumWidth(min_width)
        self.lay = QVBoxLayout(self)
        self.lay.setContentsMargins(20, 18, 20, 16)
        self.lay.setSpacing(12)
        self.buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        self.ok_button = self.buttons.button(QDialogButtonBox.Ok)
        self.ok_button.setText(ok_text)
        self.ok_button.setDefault(True)
        self.buttons.button(QDialogButtonBox.Cancel).setText("Cancelar")
        self.buttons.accepted.connect(self._try_accept)
        self.buttons.rejected.connect(self.reject)

    def finish_layout(self):
        self.lay.addStretch(1)
        self.lay.addWidget(self.buttons)

    def header(self, text: str):
        lab = QLabel(text)
        lab.setWordWrap(True)
        lab.setObjectName("Hint")
        self.lay.addWidget(lab)

    def validate(self) -> bool:
        return True

    def _try_accept(self):
        if self.validate():
            self.accept()

    def error(self, msg: str):
        QMessageBox.warning(self, self.windowTitle(), msg)


class PageRangeWidget(QWidget):
    """Todas / actual / seleccionadas / rango personalizado."""

    def __init__(self, page_count: int, current: int = 0, selected: list[int] | None = None, parent=None):
        super().__init__(parent)
        self.page_count = page_count
        self.current = current
        self.selected = sorted(set(selected or []))
        lay = QGridLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.group = QButtonGroup(self)
        self.all = QRadioButton(f"Todas ({page_count})")
        self.cur = QRadioButton(f"Página actual ({current + 1})")
        self.sel = QRadioButton(f"Seleccionadas en miniaturas ({P.format_ranges(self.selected)})"
                                if len(self.selected) > 1 else "Seleccionadas en miniaturas")
        self.custom = QRadioButton("Rango:")
        self.edit = QLineEdit()
        self.edit.setPlaceholderText("p. ej. 1-3, 5, 8-")
        self.edit.textEdited.connect(lambda *_: self.custom.setChecked(True))
        for i, b in enumerate((self.all, self.cur, self.sel)):
            self.group.addButton(b)
            lay.addWidget(b, i, 0, 1, 2)
        self.group.addButton(self.custom)
        lay.addWidget(self.custom, 3, 0)
        lay.addWidget(self.edit, 3, 1)
        self.sel.setEnabled(len(self.selected) > 1)
        self.all.setChecked(True)

    def pages(self) -> list[int]:
        if self.all.isChecked():
            return list(range(self.page_count))
        if self.cur.isChecked():
            return [self.current]
        if self.sel.isChecked():
            return list(self.selected)
        return P.parse_ranges(self.edit.text(), self.page_count)


def ask_pages(parent, title: str, page_count: int, current: int, selected=None, ok_text="Aceptar"):
    dlg = BaseDialog(parent, title, ok_text, 380)
    w = PageRangeWidget(page_count, current, selected)
    box = QGroupBox("Páginas")
    QVBoxLayout(box).addWidget(w)
    dlg.lay.addWidget(box)
    dlg.finish_layout()

    def validate():
        try:
            w.pages()
            return True
        except ValueError as exc:
            dlg.error(str(exc))
            return False

    dlg.validate = validate
    if dlg.exec() != QDialog.Accepted:
        return None
    return w.pages()


# ============================================================================ lista de archivos
class FileListWidget(QWidget):
    def __init__(self, exts: set[str], filter_text: str, parent=None):
        super().__init__(parent)
        self.exts = exts
        self.filter_text = filter_text
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.list = QListWidget()
        self.list.setDragDropMode(QAbstractItemView.InternalMove)
        self.list.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.list.setMinimumHeight(220)
        self.list.setAcceptDrops(True)
        self.list.setStyleSheet("QListWidget { border: 1px solid palette(mid); border-radius: 8px; }")
        lay.addWidget(self.list, 1)
        col = QVBoxLayout()
        for text, ic, slot in (("Añadir…", "plus", self.add), ("Quitar", "minus", self.remove),
                               ("Subir", "arrow-up", lambda: self.move(-1)),
                               ("Bajar", "arrow-down", lambda: self.move(1))):
            b = QPushButton(text)
            icons.bind(b, ic)
            b.clicked.connect(slot)
            col.addWidget(b)
        col.addStretch(1)
        lay.addLayout(col)

    def add(self):
        files, _ = QFileDialog.getOpenFileNames(self, "Añadir archivos", settings().last_dir, self.filter_text)
        self.add_paths(files)

    def add_paths(self, files):
        for f in files:
            if os.path.splitext(f)[1].lower() in self.exts:
                it = QListWidgetItem(icons.icon("file-pdf-box" if f.lower().endswith(".pdf") else "image-outline"),
                                     os.path.basename(f))
                it.setData(Qt.UserRole, f)
                it.setToolTip(f)
                self.list.addItem(it)
                settings().last_dir = f

    def remove(self):
        for it in self.list.selectedItems():
            self.list.takeItem(self.list.row(it))

    def move(self, d: int):
        row = self.list.currentRow()
        if row < 0:
            return
        new = row + d
        if 0 <= new < self.list.count():
            it = self.list.takeItem(row)
            self.list.insertItem(new, it)
            self.list.setCurrentRow(new)

    def paths(self) -> list[str]:
        return [self.list.item(i).data(Qt.UserRole) for i in range(self.list.count())]


class MergeDialog(BaseDialog):
    def __init__(self, parent, initial: list[str] | None = None):
        super().__init__(parent, "Combinar archivos", "Combinar", 560)
        self.header("Añade los PDF o imágenes que quieras unir y ordénalos arrastrándolos. "
                    "Se creará un documento nuevo con un marcador por archivo.")
        self.files = FileListWidget({".pdf"} | IMAGE_EXTS, "PDF e imágenes (*.pdf *.png *.jpg *.jpeg *.tif *.tiff *.bmp *.webp)")
        self.files.add_paths(initial or [])
        self.lay.addWidget(self.files)
        self.finish_layout()

    def validate(self):
        if len(self.files.paths()) < 1:
            self.error("Añade al menos un archivo.")
            return False
        return True


class ImagesToPdfDialog(BaseDialog):
    def __init__(self, parent, initial: list[str] | None = None):
        super().__init__(parent, "Imágenes a PDF", "Crear PDF", 560)
        self.header("Cada imagen será una página. Ordénalas arrastrándolas.")
        self.files = FileListWidget(IMAGE_EXTS, "Imágenes (*.png *.jpg *.jpeg *.tif *.tiff *.bmp *.webp *.gif)")
        self.files.add_paths(initial or [])
        self.lay.addWidget(self.files)
        form = QFormLayout()
        self.size = QComboBox()
        self.size.addItem("Tamaño de la imagen", "imagen")
        for k in P.PAGE_SIZES:
            self.size.addItem(k, k)
        self.size.setCurrentIndex(1)
        self.margin = QSpinBox()
        self.margin.setRange(0, 50)
        self.margin.setSuffix(" mm")
        self.margin.setValue(10)
        form.addRow("Tamaño de página:", self.size)
        form.addRow("Margen:", self.margin)
        self.lay.addLayout(form)
        self.finish_layout()

    def validate(self):
        if not self.files.paths():
            self.error("Añade al menos una imagen.")
            return False
        return True

    def options(self):
        return self.files.paths(), self.size.currentData(), self.margin.value() * 72 / 25.4


# ============================================================================ dividir
class SplitDialog(BaseDialog):
    def __init__(self, parent, page_count: int, has_toc: bool):
        super().__init__(parent, "Dividir documento", "Dividir", 480)
        self.page_count = page_count
        self.header("El documento se dividirá en varios archivos PDF dentro de la carpeta que elijas.")
        self.every = QRadioButton("Cada")
        self.every_n = QSpinBox()
        self.every_n.setRange(1, max(1, page_count))
        self.every_n.setValue(1)
        self.ranges = QRadioButton("Por rangos (un archivo por rango):")
        self.ranges_edit = QLineEdit()
        self.ranges_edit.setPlaceholderText("p. ej. 1-3; 4-10; 11-")
        self.ranges_edit.textEdited.connect(lambda *_: self.ranges.setChecked(True))
        self.bookmarks = QRadioButton("Por marcadores de primer nivel")
        self.bookmarks.setEnabled(has_toc)
        self.every.setChecked(True)
        g = QGridLayout()
        g.addWidget(self.every, 0, 0)
        row = QHBoxLayout()
        row.addWidget(self.every_n)
        row.addWidget(QLabel("página(s)"))
        row.addStretch(1)
        g.addLayout(row, 0, 1)
        g.addWidget(self.ranges, 1, 0, 1, 2)
        g.addWidget(self.ranges_edit, 2, 0, 1, 2)
        g.addWidget(self.bookmarks, 3, 0, 1, 2)
        self.lay.addLayout(g)
        self.finish_layout()

    def validate(self):
        if self.ranges.isChecked():
            try:
                self.groups()
            except ValueError as exc:
                self.error(str(exc))
                return False
        return True

    def groups(self):
        if self.every.isChecked():
            return "every", self.every_n.value()
        if self.bookmarks.isChecked():
            return "bookmarks", None
        parts = [p for p in self.ranges_edit.text().split(";") if p.strip()]
        if not parts:
            raise ValueError("Escribe al menos un rango.")
        return "ranges", [P.parse_ranges(p, self.page_count) for p in parts]


# ============================================================================ numeración / marca de agua
class PageNumbersDialog(BaseDialog):
    def __init__(self, parent, page_count, current, selected):
        super().__init__(parent, "Numerar páginas", "Añadir números", 460)
        form = QFormLayout()
        self.fmt = QComboBox()
        self.fmt.setEditable(True)
        for f in ("Página {n} de {total}", "{n}", "- {n} -", "{n} / {total}", "Pág. {n}"):
            self.fmt.addItem(f)
        self.pos = QComboBox()
        for val, text in (("bottom-center", "Abajo, centro"), ("bottom-right", "Abajo, derecha"),
                          ("bottom-left", "Abajo, izquierda"), ("top-center", "Arriba, centro"),
                          ("top-right", "Arriba, derecha"), ("top-left", "Arriba, izquierda")):
            self.pos.addItem(text, val)
        self.size = QDoubleSpinBox()
        self.size.setRange(5, 40)
        self.size.setValue(10)
        self.size.setSuffix(" pt")
        self.start = QSpinBox()
        self.start.setRange(0, 100000)
        self.start.setValue(1)
        self.color = ColorButton("#333333")
        form.addRow("Formato:", self.fmt)
        form.addRow("Posición:", self.pos)
        form.addRow("Tamaño:", self.size)
        form.addRow("Empezar en:", self.start)
        form.addRow("Color:", self.color)
        self.lay.addLayout(form)
        lab = QLabel("{n} = número de página, {total} = total de páginas numeradas.")
        lab.setObjectName("Hint")
        self.lay.addWidget(lab)
        box = QGroupBox("Páginas")
        self.range = PageRangeWidget(page_count, current, selected)
        QVBoxLayout(box).addWidget(self.range)
        self.lay.addWidget(box)
        self.finish_layout()

    def validate(self):
        try:
            self.range.pages()
            return True
        except ValueError as exc:
            self.error(str(exc))
            return False

    def options(self):
        c = QColor(self.color.color())
        return dict(fmt=self.fmt.currentText(), position=self.pos.currentData(), fontsize=self.size.value(),
                    color=(c.redF(), c.greenF(), c.blueF()), start=self.start.value()), self.range.pages()


class WatermarkDialog(BaseDialog):
    def __init__(self, parent, page_count, current, selected):
        super().__init__(parent, "Marca de agua", "Añadir", 480)
        self.tabs = QTabWidget()
        tw = QWidget()
        f1 = QFormLayout(tw)
        self.text = QLineEdit("CONFIDENCIAL")
        self.size = QDoubleSpinBox()
        self.size.setRange(8, 300)
        self.size.setValue(64)
        self.size.setSuffix(" pt")
        self.color = ColorButton("#c92a2a")
        self.angle = QSpinBox()
        self.angle.setRange(-90, 90)
        self.angle.setValue(45)
        self.angle.setSuffix("°")
        f1.addRow("Texto:", self.text)
        f1.addRow("Tamaño:", self.size)
        f1.addRow("Color:", self.color)
        f1.addRow("Ángulo:", self.angle)
        iw = QWidget()
        f2 = QFormLayout(iw)
        row = QHBoxLayout()
        self.image = QLineEdit()
        self.image.setReadOnly(True)
        b = QPushButton("Elegir…")
        b.clicked.connect(self._choose)
        row.addWidget(self.image, 1)
        row.addWidget(b)
        f2.addRow("Imagen:", row)
        self.scale = QSpinBox()
        self.scale.setRange(5, 100)
        self.scale.setValue(50)
        self.scale.setSuffix(" % del ancho")
        f2.addRow("Tamaño:", self.scale)
        self.tabs.addTab(tw, "Texto")
        self.tabs.addTab(iw, "Imagen")
        self.lay.addWidget(self.tabs)
        op = QHBoxLayout()
        op.addWidget(QLabel("Opacidad:"))
        self.opacity = QSlider(Qt.Horizontal)
        self.opacity.setRange(5, 100)
        self.opacity.setValue(20)
        self.op_label = QLabel("20 %")
        self.opacity.valueChanged.connect(lambda v: self.op_label.setText(f"{v} %"))
        op.addWidget(self.opacity, 1)
        op.addWidget(self.op_label)
        self.lay.addLayout(op)
        box = QGroupBox("Páginas")
        self.range = PageRangeWidget(page_count, current, selected)
        QVBoxLayout(box).addWidget(self.range)
        self.lay.addWidget(box)
        self.finish_layout()

    def _choose(self):
        f, _ = QFileDialog.getOpenFileName(self, "Imagen para la marca de agua", settings().last_dir,
                                           "Imágenes (*.png *.jpg *.jpeg *.bmp *.gif *.tif *.tiff)")
        if f:
            self.image.setText(f)

    def validate(self):
        try:
            self.range.pages()
        except ValueError as exc:
            self.error(str(exc))
            return False
        if self.tabs.currentIndex() == 0 and not self.text.text().strip():
            self.error("Escribe el texto de la marca de agua.")
            return False
        if self.tabs.currentIndex() == 1 and not os.path.isfile(self.image.text()):
            self.error("Elige una imagen.")
            return False
        return True

    def options(self):
        c = QColor(self.color.color())
        opts = dict(text=self.text.text().strip(), fontsize=self.size.value(), color=(c.redF(), c.greenF(), c.blueF()),
                    opacity=self.opacity.value() / 100.0, angle=self.angle.value())
        if self.tabs.currentIndex() == 1:
            opts.update(image_path=self.image.text(), scale=self.scale.value() / 100.0)
        return opts, self.range.pages()


# ============================================================================ insertar / recortar
class InsertPagesDialog(BaseDialog):
    def __init__(self, parent, page_count, current, path: str):
        super().__init__(parent, "Insertar páginas", "Insertar", 440)
        self.header(f"Archivo: {os.path.basename(path)}")
        self.src_count = 1
        try:
            d = fitz.open(path)
            self.src_count = d.page_count
            d.close()
        except Exception:  # noqa: BLE001
            pass
        form = QFormLayout()
        self.where = QComboBox()
        self.where.addItem(f"Después de la página actual ({current + 1})", current + 1)
        self.where.addItem(f"Antes de la página actual ({current + 1})", current)
        self.where.addItem("Al principio", 0)
        self.where.addItem("Al final", page_count)
        form.addRow("Posición:", self.where)
        self.src_pages = QLineEdit()
        self.src_pages.setPlaceholderText(f"Todas (1-{self.src_count})")
        form.addRow("Páginas del archivo:", self.src_pages)
        self.lay.addLayout(form)
        self.finish_layout()

    def validate(self):
        if self.src_pages.text().strip():
            try:
                P.parse_ranges(self.src_pages.text(), self.src_count)
            except ValueError as exc:
                self.error(str(exc))
                return False
        return True

    def options(self):
        pages = P.parse_ranges(self.src_pages.text(), self.src_count) if self.src_pages.text().strip() else None
        return self.where.currentData(), pages


class CropDialog(BaseDialog):
    def __init__(self, parent, page_count, current, selected):
        super().__init__(parent, "Recortar páginas", "Recortar", 440)
        self.header("Indica cuánto quitar de cada borde. También puedes usar «Recortar dibujando» en la cinta.")
        g = QGridLayout()
        self.spins = {}
        for i, (k, label) in enumerate((("top", "Arriba"), ("bottom", "Abajo"), ("left", "Izquierda"),
                                        ("right", "Derecha"))):
            sp = QDoubleSpinBox()
            sp.setRange(0, 500)
            sp.setSuffix(" mm")
            g.addWidget(QLabel(label + ":"), i // 2, (i % 2) * 2)
            g.addWidget(sp, i // 2, (i % 2) * 2 + 1)
            self.spins[k] = sp
        self.lay.addLayout(g)
        self.reset = QCheckBox("Quitar el recorte (restaurar tamaño original)")
        self.lay.addWidget(self.reset)
        box = QGroupBox("Páginas")
        self.range = PageRangeWidget(page_count, current, selected)
        QVBoxLayout(box).addWidget(self.range)
        self.lay.addWidget(box)
        self.finish_layout()

    def options(self):
        mm = 72 / 25.4
        return ({k: v.value() * mm for k, v in self.spins.items()}, self.reset.isChecked(), self.range.pages())


# ============================================================================ exportar
class ExportImagesDialog(BaseDialog):
    def __init__(self, parent, page_count, current, selected):
        super().__init__(parent, "Exportar como imágenes", "Exportar", 440)
        form = QFormLayout()
        self.fmt = QComboBox()
        self.fmt.addItem("PNG (sin pérdida)", "png")
        self.fmt.addItem("JPG (más ligero)", "jpg")
        self.dpi = QComboBox()
        for d in (72, 96, 150, 200, 300, 600):
            self.dpi.addItem(f"{d} ppp", d)
        self.dpi.setCurrentIndex(2)
        form.addRow("Formato:", self.fmt)
        form.addRow("Resolución:", self.dpi)
        self.lay.addLayout(form)
        box = QGroupBox("Páginas")
        self.range = PageRangeWidget(page_count, current, selected)
        QVBoxLayout(box).addWidget(self.range)
        self.lay.addWidget(box)
        self.finish_layout()

    def validate(self):
        try:
            self.range.pages()
            return True
        except ValueError as exc:
            self.error(str(exc))
            return False

    def options(self):
        return self.fmt.currentData(), self.dpi.currentData(), self.range.pages()


class OcrDialog(BaseDialog):
    def __init__(self, parent, page_count, current, selected):
        super().__init__(parent, "Reconocer texto (OCR)", "Reconocer", 480)
        self.header("Convierte las páginas escaneadas en texto que se puede buscar, seleccionar y copiar. "
                    "El aspecto del documento no cambia. Funciona sin conexión.")
        form = QFormLayout()
        self.lang = QComboBox()
        for code, label in O.available_languages():
            self.lang.addItem(label, code)
        last = settings().get("ocr/lang", "spa")
        self.lang.setCurrentIndex(max(0, self.lang.findData(last)))
        self.quality = QComboBox()
        self.quality.addItem("Normal (300 ppp)", 300)
        self.quality.addItem("Rápida (200 ppp)", 200)
        self.quality.addItem("Alta (400 ppp)", 400)
        form.addRow("Idioma del documento:", self.lang)
        form.addRow("Calidad:", self.quality)
        self.lay.addLayout(form)
        self.skip = QCheckBox("Omitir páginas que ya tienen texto")
        self.skip.setChecked(True)
        self.lay.addWidget(self.skip)
        box = QGroupBox("Páginas")
        self.range = PageRangeWidget(page_count, current, selected)
        QVBoxLayout(box).addWidget(self.range)
        self.lay.addWidget(box)
        self.finish_layout()

    def validate(self):
        if self.lang.count() == 0:
            self.error("No se encuentran los datos de idioma del OCR.")
            return False
        try:
            self.range.pages()
            return True
        except ValueError as exc:
            self.error(str(exc))
            return False

    def options(self):
        settings().set("ocr/lang", self.lang.currentData())
        return self.lang.currentData(), self.quality.currentData(), self.skip.isChecked(), self.range.pages()


# ============================================================================ propiedades del documento
class MetadataDialog(BaseDialog):
    def __init__(self, parent, model):
        super().__init__(parent, "Propiedades del documento", "Guardar", 520)
        doc = model.doc
        meta = doc.metadata or {}
        tabs = QTabWidget()
        w = QWidget()
        form = QFormLayout(w)
        self.fields = {}
        for key, label in (("title", "Título"), ("author", "Autor"), ("subject", "Asunto"),
                           ("keywords", "Palabras clave"), ("creator", "Aplicación de origen")):
            e = QLineEdit(meta.get(key, "") or "")
            form.addRow(label + ":", e)
            self.fields[key] = e
        tabs.addTab(w, "Descripción")
        info = QWidget()
        f2 = QFormLayout(info)
        size = ""
        if model.path and os.path.isfile(model.path):
            b = os.path.getsize(model.path)
            size = f"{b / 1024 / 1024:.2f} MB" if b > 1024 * 1024 else f"{b / 1024:.1f} KB"
        p0 = doc.load_page(0).rect
        rows = [
            ("Archivo", model.path or "(sin guardar)"),
            ("Tamaño", size or "—"),
            ("Páginas", str(doc.page_count)),
            ("Tamaño de página", f"{p0.width * 25.4 / 72:.0f} × {p0.height * 25.4 / 72:.0f} mm"),
            ("Versión PDF", (meta.get("format") or "").replace("PDF ", "")),
            ("Productor", meta.get("producer", "") or "—"),
            ("Creado", _fmt_date(meta.get("creationDate", ""))),
            ("Modificado", _fmt_date(meta.get("modDate", ""))),
            ("Protegido", "Sí (contraseña)" if model.was_encrypted else "No"),
            ("Formulario", "Sí" if doc.is_form_pdf else "No"),
        ]
        for k, v in rows:
            lab = QLabel(v)
            lab.setTextInteractionFlags(Qt.TextSelectableByMouse)
            lab.setWordWrap(True)
            f2.addRow(k + ":", lab)
        tabs.addTab(info, "Información")
        self.lay.addWidget(tabs)
        self.finish_layout()

    def values(self) -> dict:
        return {k: e.text().strip() for k, e in self.fields.items()}


def _fmt_date(s: str) -> str:
    from ..ops.annots import format_pdf_date
    return format_pdf_date(s) or "—"


# ============================================================================ campos de formulario
class FieldPropsDialog(BaseDialog):
    def __init__(self, parent, widget):
        super().__init__(parent, "Propiedades del campo", "Guardar", 440)
        form = QFormLayout()
        self.name = QLineEdit(widget.field_name or "")
        self.tooltip = QLineEdit(widget.field_label or "")
        self.size = QDoubleSpinBox()
        self.size.setRange(0, 72)
        self.size.setSpecialValueText("Automático")
        self.size.setValue(widget.text_fontsize or 0)
        self.required = QCheckBox("Obligatorio")
        self.required.setChecked(bool(widget.field_flags & fitz.PDF_FIELD_IS_REQUIRED))
        self.readonly = QCheckBox("Solo lectura")
        self.readonly.setChecked(bool(widget.field_flags & fitz.PDF_FIELD_IS_READ_ONLY))
        form.addRow("Nombre:", self.name)
        form.addRow("Descripción (tooltip):", self.tooltip)
        form.addRow("Tamaño de letra:", self.size)
        form.addRow("", self.required)
        form.addRow("", self.readonly)
        self.options_edit = None
        if widget.field_type in (fitz.PDF_WIDGET_TYPE_COMBOBOX, fitz.PDF_WIDGET_TYPE_LISTBOX):
            self.options_edit = QPlainTextEdit("\n".join(
                (o[1] if isinstance(o, (list, tuple)) else str(o)) for o in (widget.choice_values or [])))
            self.options_edit.setFixedHeight(110)
            form.addRow("Opciones (una por línea):", self.options_edit)
        self.lay.addLayout(form)
        self.finish_layout()

    def validate(self):
        if not self.name.text().strip():
            self.error("El campo necesita un nombre.")
            return False
        return True

    def values(self) -> dict:
        v = dict(name=self.name.text().strip(), tooltip=self.tooltip.text().strip(), fontsize=self.size.value(),
                 required=self.required.isChecked(), readonly=self.readonly.isChecked())
        if self.options_edit is not None:
            v["options"] = [x.strip() for x in self.options_edit.toPlainText().splitlines() if x.strip()]
        return v


def ask_options(parent) -> list[str] | None:
    dlg = BaseDialog(parent, "Opciones de la lista", "Crear", 380)
    dlg.header("Escribe una opción por línea:")
    ed = QPlainTextEdit("Opción 1\nOpción 2\nOpción 3")
    ed.setFixedHeight(140)
    dlg.lay.addWidget(ed)
    dlg.finish_layout()
    if dlg.exec() != QDialog.Accepted:
        return None
    opts = [x.strip() for x in ed.toPlainText().splitlines() if x.strip()]
    return opts or ["Opción 1"]


def ask_text(parent, title: str, label: str, text: str = "") -> str | None:
    dlg = BaseDialog(parent, title, "Aceptar", 400)
    dlg.header(label)
    ed = QPlainTextEdit(text)
    ed.setFixedHeight(130)
    dlg.lay.addWidget(ed)
    dlg.finish_layout()
    ed.setFocus()
    if dlg.exec() != QDialog.Accepted:
        return None
    return ed.toPlainText()


# ============================================================================ ajustes / acerca de
class SettingsDialog(BaseDialog):
    def __init__(self, parent):
        super().__init__(parent, "Ajustes", "Guardar", 460)
        s = settings()
        form = QFormLayout()
        self.theme = QComboBox()
        for val, text in (("system", f"Según {SYSTEM_NAME}"), ("light", "Claro"), ("dark", "Oscuro")):
            self.theme.addItem(text, val)
        self.theme.setCurrentIndex(max(0, self.theme.findData(s.theme)))
        self.author = QLineEdit(s.author)
        self.author.setPlaceholderText("Nombre que aparece en tus comentarios")
        self.reopen = QCheckBox("Volver a abrir los documentos de la última sesión")
        self.reopen.setChecked(s.get("ui/reopen", False, bool))
        form.addRow("Tema:", self.theme)
        form.addRow("Autor de los comentarios:", self.author)
        form.addRow("", self.reopen)
        self.lay.addLayout(form)
        self.finish_layout()

    def apply(self):
        s = settings()
        s.theme = self.theme.currentData()
        s.author = self.author.text().strip()
        s.set("ui/reopen", self.reopen.isChecked())


def about(parent):
    box = QMessageBox(parent)
    box.setWindowTitle(f"Acerca de {APP_NAME}")
    box.setIconPixmap(icons.icon("file-pdf-box", colors().danger).pixmap(QSize(64, 64)))
    box.setText(f"<h3>{APP_NAME} {__version__}</h3>"
                "<p>Editor de documentos PDF para escritorio. Funciona completamente sin conexión: "
                "tus documentos nunca salen de tu equipo.</p>"
                "<p>Basado en software libre: Qt (PySide6), MuPDF (PyMuPDF), Tesseract OCR, pyHanko y "
                "pdf2docx.</p>")
    box.exec()
