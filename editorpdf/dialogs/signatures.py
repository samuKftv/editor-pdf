"""Firmas manuscritas (dibujar, escribir, imagen), firma digital con certificado y verificación."""
from __future__ import annotations

import os
import time

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont, QFontDatabase, QFontMetricsF, QIcon, QImage, QPainter, QPainterPath, QPen, \
    QPixmap
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFileDialog, QFormLayout, QGroupBox, QHBoxLayout,
                               QLabel, QLineEdit, QListWidget, QListWidgetItem, QMessageBox, QPushButton,
                               QRadioButton, QSlider, QTabWidget, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget)

from .. import icons
from ..ops import sign as S
from ..settings import data_dir, settings, signatures_dir
from ..stamps import image_to_png
from ..widgets.colorbutton import ColorButton
from .basic import BaseDialog

SCRIPT_FONTS = ["Segoe Script", "Lucida Handwriting", "Brush Script MT", "Mistral", "Freestyle Script",
                "Vladimir Script", "Kristen ITC", "Monotype Corsiva", "Ink Free", "Edwardian Script ITC",
                "Comic Sans MS", "URW Chancery L", "Z003", "DejaVu Serif"]


# ============================================================================ almacén
def saved_signatures() -> list[str]:
    d = signatures_dir()
    files = [os.path.join(d, f) for f in os.listdir(d) if f.lower().endswith(".png")]
    return sorted(files, key=os.path.getmtime, reverse=True)


def save_signature(png: bytes) -> str:
    path = os.path.join(signatures_dir(), f"firma_{int(time.time() * 1000)}.png")
    with open(path, "wb") as fh:
        fh.write(png)
    return path


def crop_to_content(img: QImage, margin: int = 6) -> QImage:
    img = img.convertToFormat(QImage.Format_ARGB32)
    w, h = img.width(), img.height()
    x0, y0, x1, y1 = w, h, -1, -1
    # muestreo rápido por filas/columnas
    for y in range(h):
        line = img.constScanLine(y)
        row = bytes(line)[: w * 4]
        alphas = row[3::4]
        if any(alphas):
            y0 = min(y0, y)
            y1 = max(y1, y)
            first = next(i for i, a in enumerate(alphas) if a)
            last = len(alphas) - 1 - next(i for i, a in enumerate(reversed(alphas)) if a)
            x0 = min(x0, first)
            x1 = max(x1, last)
    if x1 < 0:
        return img
    x0, y0 = max(0, x0 - margin), max(0, y0 - margin)
    x1, y1 = min(w - 1, x1 + margin), min(h - 1, y1 + margin)
    return img.copy(x0, y0, x1 - x0 + 1, y1 - y0 + 1)


def remove_white_background(img: QImage, threshold: int = 225) -> QImage:
    img = img.convertToFormat(QImage.Format_ARGB32)
    try:
        import numpy as np
        w, h = img.width(), img.height()
        ptr = img.constBits()
        arr = np.frombuffer(ptr, dtype=np.uint8, count=img.sizeInBytes()).reshape(h, img.bytesPerLine())
        arr = arr[:, : w * 4].reshape(h, w, 4).copy()  # BGRA
        lum = (arr[..., 2].astype(np.int32) * 299 + arr[..., 1].astype(np.int32) * 587
               + arr[..., 0].astype(np.int32) * 114) // 1000
        alpha = np.clip((threshold - lum) * 255 // 60, 0, 255).astype(np.uint8)
        arr[..., 3] = np.minimum(arr[..., 3], alpha)
        out = QImage(arr.data, w, h, w * 4, QImage.Format_ARGB32).copy()
        return out
    except Exception:  # noqa: BLE001 - alternativa sin numpy
        pass
    for y in range(img.height()):
        for x in range(img.width()):
            c = img.pixelColor(x, y)
            lum = (c.red() * 299 + c.green() * 587 + c.blue() * 114) // 1000
            if lum >= threshold:
                img.setPixelColor(x, y, QColor(0, 0, 0, 0))
            elif lum > threshold - 60:
                a = int(255 * (threshold - lum) / 60)
                img.setPixelColor(x, y, QColor(c.red(), c.green(), c.blue(), a))
    return img


# ============================================================================ lienzo para dibujar
class SignaturePad(QWidget):
    changed = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumSize(520, 200)
        self.setCursor(Qt.CrossCursor)
        self.strokes: list[list[QPointF]] = []
        self.color = QColor("#1a237e")
        self.width_px = 3.0
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setStyleSheet("background: white; border: 1px solid #c9ced6; border-radius: 10px;")

    def clear(self):
        self.strokes = []
        self.update()
        self.changed.emit()

    def is_empty(self) -> bool:
        return not any(len(s) > 1 for s in self.strokes)

    def mousePressEvent(self, ev):
        self.strokes.append([ev.position()])
        self.update()

    def mouseMoveEvent(self, ev):
        if ev.buttons() & Qt.LeftButton and self.strokes:
            self.strokes[-1].append(ev.position())
            self.update()

    def mouseReleaseEvent(self, ev):
        self.changed.emit()

    def _path(self, stroke, scale=1.0) -> QPainterPath:
        path = QPainterPath()
        if not stroke:
            return path
        pts = [QPointF(p.x() * scale, p.y() * scale) for p in stroke]
        path.moveTo(pts[0])
        if len(pts) == 1:
            path.lineTo(pts[0] + QPointF(0.1, 0.1))
        for i in range(1, len(pts) - 1):
            mid = (pts[i] + pts[i + 1]) / 2
            path.quadTo(pts[i], mid)
        if len(pts) > 1:
            path.lineTo(pts[-1])
        return path

    def paintEvent(self, ev):
        super().paintEvent(ev)
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(QPen(QColor("#d0d4db"), 1, Qt.DashLine))
        y = self.height() * 0.72
        p.drawLine(QPointF(30, y), QPointF(self.width() - 30, y))
        if self.is_empty():
            p.setPen(QColor("#9aa0a9"))
            p.drawText(self.rect(), Qt.AlignCenter, "Dibuja tu firma aquí con el ratón o el lápiz")
        p.setPen(QPen(self.color, self.width_px, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        for s in self.strokes:
            p.drawPath(self._path(s))
        p.end()

    def to_image(self, scale: float = 3.0) -> QImage:
        img = QImage(int(self.width() * scale), int(self.height() * scale), QImage.Format_ARGB32_Premultiplied)
        img.fill(Qt.transparent)
        p = QPainter(img)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(QPen(self.color, self.width_px * scale, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        for s in self.strokes:
            p.drawPath(self._path(s, scale))
        p.end()
        return crop_to_content(img, int(4 * scale))


# ============================================================================ crear firma
class SignatureCreateDialog(BaseDialog):
    def __init__(self, parent, title: str = "Crear firma"):
        super().__init__(parent, title, "Usar esta firma", 600)
        self.png: bytes | None = None
        self.tabs = QTabWidget()
        # dibujar
        dw = QWidget()
        dl = QVBoxLayout(dw)
        self.pad = SignaturePad()
        dl.addWidget(self.pad)
        row = QHBoxLayout()
        row.addWidget(QLabel("Color:"))
        self.draw_color = ColorButton("#1a237e")
        self.draw_color.colorChanged.connect(lambda c: (setattr(self.pad, "color", QColor(c)), self.pad.update()))
        row.addWidget(self.draw_color)
        row.addSpacing(12)
        row.addWidget(QLabel("Grosor:"))
        self.draw_width = QSlider(Qt.Horizontal)
        self.draw_width.setRange(1, 8)
        self.draw_width.setValue(3)
        self.draw_width.setFixedWidth(120)
        self.draw_width.valueChanged.connect(lambda v: (setattr(self.pad, "width_px", float(v)), self.pad.update()))
        row.addWidget(self.draw_width)
        row.addStretch(1)
        clear = QPushButton("Borrar")
        icons.bind(clear, "eraser")
        clear.clicked.connect(self.pad.clear)
        row.addWidget(clear)
        dl.addLayout(row)
        self.tabs.addTab(dw, "Dibujar")
        # escribir
        tw = QWidget()
        tl = QVBoxLayout(tw)
        form = QFormLayout()
        self.name = QLineEdit(settings().author)
        self.name.setPlaceholderText("Tu nombre")
        self.font = QComboBox()
        fams = set(QFontDatabase.families())
        for f in SCRIPT_FONTS:
            if f in fams:
                self.font.addItem(f, f)
        if self.font.count() == 0:
            self.font.addItem("Serif cursiva", "serif")
        self.type_color = ColorButton("#1a237e")
        form.addRow("Nombre:", self.name)
        form.addRow("Estilo:", self.font)
        form.addRow("Color:", self.type_color)
        tl.addLayout(form)
        self.preview = QLabel()
        self.preview.setMinimumHeight(140)
        self.preview.setAlignment(Qt.AlignCenter)
        self.preview.setStyleSheet("background: white; border: 1px solid #c9ced6; border-radius: 10px;")
        tl.addWidget(self.preview, 1)
        for sig in (self.name.textChanged, self.font.currentIndexChanged, self.type_color.colorChanged):
            sig.connect(self._update_preview)
        self.tabs.addTab(tw, "Escribir")
        # imagen
        iw = QWidget()
        il = QVBoxLayout(iw)
        row2 = QHBoxLayout()
        choose = QPushButton("Elegir imagen…")
        icons.bind(choose, "image-outline")
        choose.clicked.connect(self._choose_image)
        row2.addWidget(choose)
        self.remove_bg = QCheckBox("Quitar el fondo blanco")
        self.remove_bg.setChecked(True)
        self.remove_bg.toggled.connect(self._update_image_preview)
        row2.addWidget(self.remove_bg)
        row2.addStretch(1)
        il.addLayout(row2)
        self.img_preview = QLabel("Elige una foto o escaneo de tu firma (mejor sobre papel blanco).")
        self.img_preview.setAlignment(Qt.AlignCenter)
        self.img_preview.setMinimumHeight(160)
        self.img_preview.setStyleSheet("background: white; border: 1px solid #c9ced6; border-radius: 10px; color: #6a717c;")
        il.addWidget(self.img_preview, 1)
        self.tabs.addTab(iw, "Imagen")
        self.lay.addWidget(self.tabs)
        self.save = QCheckBox("Guardar esta firma para usarla otras veces")
        self.save.setChecked(True)
        self.lay.addWidget(self.save)
        self.finish_layout()
        self._image: QImage | None = None
        self._image_path = None
        self._update_preview()

    def _typed_image(self) -> QImage | None:
        text = self.name.text().strip()
        if not text:
            return None
        fam = self.font.currentData()
        f = QFont(fam) if fam != "serif" else QFont("Serif")
        if fam == "serif":
            f.setItalic(True)
        f.setPointSizeF(64)
        fm = QFontMetricsF(f)
        w = fm.horizontalAdvance(text) + 60
        h = fm.height() + 40
        img = QImage(int(w), int(h), QImage.Format_ARGB32_Premultiplied)
        img.fill(Qt.transparent)
        p = QPainter(img)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.TextAntialiasing)
        p.setFont(f)
        p.setPen(QColor(self.type_color.color()))
        p.drawText(QRectF(0, 0, w, h), Qt.AlignCenter, text)
        p.end()
        return crop_to_content(img, 8)

    def _update_preview(self, *_):
        img = self._typed_image()
        if img is None:
            self.preview.setText("Escribe tu nombre")
            return
        pm = QPixmap.fromImage(img)
        self.preview.setPixmap(pm.scaled(QSize(520, 130), Qt.KeepAspectRatio, Qt.SmoothTransformation))

    def _choose_image(self):
        f, _ = QFileDialog.getOpenFileName(self, "Imagen de la firma", settings().last_dir,
                                           "Imágenes (*.png *.jpg *.jpeg *.bmp *.gif *.tif *.tiff *.webp)")
        if not f:
            return
        img = QImage(f)
        if img.isNull():
            QMessageBox.warning(self, "Firma", "No se pudo abrir la imagen.")
            return
        if img.width() > 1600:
            img = img.scaledToWidth(1600, Qt.SmoothTransformation)
        self._image_path = f
        self._image_src = img
        self._update_image_preview()

    def _update_image_preview(self, *_):
        if getattr(self, "_image_src", None) is None:
            return
        img = self._image_src
        if self.remove_bg.isChecked():
            img = crop_to_content(remove_white_background(img.scaledToWidth(min(img.width(), 900),
                                                                            Qt.SmoothTransformation)))
        self._image = img
        self.img_preview.setPixmap(QPixmap.fromImage(img).scaled(QSize(520, 150), Qt.KeepAspectRatio,
                                                                  Qt.SmoothTransformation))

    def validate(self) -> bool:
        idx = self.tabs.currentIndex()
        if idx == 0:
            if self.pad.is_empty():
                self.error("Dibuja tu firma primero.")
                return False
            img = self.pad.to_image()
        elif idx == 1:
            img = self._typed_image()
            if img is None:
                self.error("Escribe tu nombre.")
                return False
        else:
            img = self._image
            if img is None:
                self.error("Elige una imagen.")
                return False
        self.png = image_to_png(img)
        if self.save.isChecked():
            save_signature(self.png)
        return True


class ManageSignaturesDialog(BaseDialog):
    def __init__(self, parent):
        super().__init__(parent, "Mis firmas", "Cerrar", 480)
        self.buttons.button(QDialogButtonBox.Cancel).hide()
        self.list = QListWidget()
        self.list.setIconSize(QSize(200, 60))
        self.list.setMinimumHeight(260)
        self.lay.addWidget(self.list)
        row = QHBoxLayout()
        add = QPushButton("Nueva firma…")
        icons.bind(add, "plus")
        add.clicked.connect(self._add)
        rem = QPushButton("Eliminar")
        icons.bind(rem, "delete-outline")
        rem.clicked.connect(self._remove)
        row.addWidget(add)
        row.addWidget(rem)
        row.addStretch(1)
        self.lay.addLayout(row)
        self.finish_layout()
        self.refresh()

    def refresh(self):
        self.list.clear()
        for f in saved_signatures():
            it = QListWidgetItem(QIcon(f), "")
            it.setData(Qt.UserRole, f)
            self.list.addItem(it)

    def _add(self):
        d = SignatureCreateDialog(self, "Nueva firma")
        d.save.setChecked(True)
        d.save.setEnabled(False)
        if d.exec() == QDialog.Accepted:
            self.refresh()

    def _remove(self):
        it = self.list.currentItem()
        if it is None:
            return
        try:
            os.remove(it.data(Qt.UserRole))
        except OSError:
            pass
        self.refresh()


# ============================================================================ certificados
class CreateCertificateDialog(BaseDialog):
    def __init__(self, parent):
        super().__init__(parent, "Crear certificado personal", "Crear certificado", 480)
        self.header("Crea un certificado autofirmado para firmar tus documentos. Sirve para garantizar que el "
                    "documento no se modifica después de firmarlo. Para trámites oficiales usa un certificado "
                    "emitido por una autoridad (por ejemplo, FNMT o DNIe) exportado como archivo .pfx.")
        form = QFormLayout()
        self.cn = QLineEdit(settings().author)
        self.email = QLineEdit()
        self.org = QLineEdit()
        self.country = QLineEdit("ES")
        self.country.setMaxLength(2)
        self.pw = QLineEdit()
        self.pw.setEchoMode(QLineEdit.Password)
        self.pw2 = QLineEdit()
        self.pw2.setEchoMode(QLineEdit.Password)
        form.addRow("Nombre y apellidos:", self.cn)
        form.addRow("Correo (opcional):", self.email)
        form.addRow("Organización (opcional):", self.org)
        form.addRow("País (2 letras):", self.country)
        form.addRow("Contraseña:", self.pw)
        form.addRow("Repite la contraseña:", self.pw2)
        self.lay.addLayout(form)
        self.finish_layout()
        self.path = None

    def validate(self):
        if not self.cn.text().strip():
            self.error("Escribe tu nombre.")
            return False
        if len(self.pw.text()) < 4:
            self.error("La contraseña debe tener al menos 4 caracteres.")
            return False
        if self.pw.text() != self.pw2.text():
            self.error("Las contraseñas no coinciden.")
            return False
        default = os.path.join(str(data_dir()), f"certificado_{self.cn.text().strip().replace(' ', '_')}.pfx")
        path, _ = QFileDialog.getSaveFileName(self, "Guardar certificado", default, "Certificado (*.pfx)")
        if not path:
            return False
        if not path.lower().endswith((".pfx", ".p12")):
            path += ".pfx"
        try:
            S.create_self_signed(path, self.pw.text(), self.cn.text().strip(), self.email.text().strip(),
                                 self.org.text().strip(), self.country.text().strip() or "ES")
        except Exception as exc:  # noqa: BLE001
            self.error(f"No se pudo crear el certificado:\n{exc}")
            return False
        self.path = path
        self.password = self.pw.text()
        return True


class DigitalSignDialog(BaseDialog):
    def __init__(self, parent, visible_possible: bool = True):
        super().__init__(parent, "Firmar con certificado digital", "Firmar y guardar…", 540)
        self.header("La firma digital garantiza quién firmó el documento y que no se ha modificado después. "
                    "Al firmar se guardará una copia firmada del documento.")
        cert_box = QGroupBox("Certificado")
        cf = QFormLayout(cert_box)
        row = QHBoxLayout()
        self.cert = QLineEdit(settings().get("sign/cert", ""))
        self.cert.setPlaceholderText("Archivo .pfx o .p12")
        browse = QPushButton("Examinar…")
        browse.clicked.connect(self._browse)
        row.addWidget(self.cert, 1)
        row.addWidget(browse)
        cf.addRow("Archivo:", row)
        self.pw = QLineEdit()
        self.pw.setEchoMode(QLineEdit.Password)
        cf.addRow("Contraseña:", self.pw)
        self.cert_info = QLabel("")
        self.cert_info.setObjectName("Hint")
        self.cert_info.setWordWrap(True)
        cf.addRow("", self.cert_info)
        create = QPushButton("No tengo certificado: crear uno personal…")
        create.setProperty("flat", True)
        create.clicked.connect(self._create)
        cf.addRow("", create)
        self.lay.addWidget(cert_box)
        det = QGroupBox("Detalles")
        df = QFormLayout(det)
        self.reason = QComboBox()
        self.reason.setEditable(True)
        for r in ("Soy el autor del documento", "Apruebo este documento", "He revisado este documento",
                  "Conforme", "Recibí"):
            self.reason.addItem(r)
        self.reason.setCurrentText(settings().get("sign/reason", "Apruebo este documento"))
        self.location = QLineEdit(settings().get("sign/location", ""))
        self.location.setPlaceholderText("Ciudad (opcional)")
        df.addRow("Motivo:", self.reason)
        df.addRow("Lugar:", self.location)
        self.lay.addWidget(det)
        app = QGroupBox("Aspecto")
        al = QVBoxLayout(app)
        self.visible = QRadioButton("Firma visible (dibujarás la zona en la página)")
        self.invisible = QRadioButton("Firma invisible")
        self.visible.setChecked(visible_possible)
        self.invisible.setChecked(not visible_possible)
        self.visible.setEnabled(visible_possible)
        al.addWidget(self.visible)
        al.addWidget(self.invisible)
        row3 = QHBoxLayout()
        self.use_image = QCheckBox("Incluir firma manuscrita:")
        self.sig_combo = QComboBox()
        self.sig_combo.setIconSize(QSize(90, 28))
        for f in saved_signatures():
            self.sig_combo.addItem(QIcon(f), "", f)
        self.use_image.setChecked(self.sig_combo.count() > 0)
        self.use_image.setEnabled(self.sig_combo.count() > 0)
        row3.addWidget(self.use_image)
        row3.addWidget(self.sig_combo, 1)
        al.addLayout(row3)
        self.show_text = QCheckBox("Mostrar nombre, fecha y motivo")
        self.show_text.setChecked(True)
        al.addWidget(self.show_text)
        self.visible.toggled.connect(lambda v: (self.use_image.setEnabled(v and self.sig_combo.count() > 0),
                                                self.sig_combo.setEnabled(v), self.show_text.setEnabled(v)))
        self.lay.addWidget(app)
        self.finish_layout()
        self.pw.editingFinished.connect(self._check_cert)
        self.info = None

    def _browse(self):
        f, _ = QFileDialog.getOpenFileName(self, "Certificado digital", os.path.dirname(self.cert.text()) or
                                           settings().last_dir, "Certificados (*.pfx *.p12)")
        if f:
            self.cert.setText(f)
            self.pw.setFocus()

    def _create(self):
        d = CreateCertificateDialog(self)
        if d.exec() == QDialog.Accepted and d.path:
            self.cert.setText(d.path)
            self.pw.setText(d.password)
            self._check_cert()

    def _check_cert(self):
        if not os.path.isfile(self.cert.text()) or not self.pw.text():
            return False
        try:
            self.info = S.certificate_info(self.cert.text(), self.pw.text())
        except S.SignError as exc:
            self.cert_info.setText(f"⚠ {exc}")
            return False
        i = self.info
        self.cert_info.setText(f"Titular: {i['name']}\nEmisor: {i['issuer']}"
                               f"{' (autofirmado)' if i['self_signed'] else ''}\n"
                               f"Válido hasta: {i['valid_to'].strftime('%d/%m/%Y')}")
        return True

    def validate(self):
        if not os.path.isfile(self.cert.text()):
            self.error("Elige el archivo del certificado (.pfx o .p12).")
            return False
        if not self._check_cert():
            self.error(self.cert_info.text().replace("⚠ ", "") or "Revisa la contraseña del certificado.")
            return False
        import datetime as _dt
        if self.info["valid_to"] < _dt.datetime.now(_dt.timezone.utc):
            self.error("El certificado ha caducado.")
            return False
        s = settings()
        s.set("sign/cert", self.cert.text())
        s.set("sign/reason", self.reason.currentText())
        s.set("sign/location", self.location.text())
        return True

    def options(self) -> dict:
        png = None
        if self.visible.isChecked() and self.use_image.isChecked() and self.sig_combo.currentData():
            with open(self.sig_combo.currentData(), "rb") as fh:
                png = fh.read()
        return dict(pfx=self.cert.text(), password=self.pw.text(), reason=self.reason.currentText().strip(),
                    location=self.location.text().strip(), visible=self.visible.isChecked(), image_png=png,
                    show_text=self.show_text.isChecked())


class VerifyDialog(BaseDialog):
    def __init__(self, parent, results: list[dict]):
        super().__init__(parent, "Firmas digitales", "Cerrar", 620)
        self.buttons.button(QDialogButtonBox.Cancel).hide()
        if not results:
            self.header("Este documento no contiene firmas digitales.")
        tree = QTreeWidget()
        tree.setHeaderLabels(["Firmante", "Fecha", "Estado"])
        tree.setRootIsDecorated(False)
        tree.setWordWrap(True)
        for r in results:
            ok = r.get("intact")
            it = QTreeWidgetItem([r.get("signer") or "(desconocido)", r.get("time", ""), r.get("summary", "")])
            it.setIcon(0, icons.icon("check-decagram" if ok and r.get("trusted") else
                                     ("shield-check-outline" if ok else "alert-circle-outline"),
                                     "#1e9e4a" if ok else "#e03131"))
            tip = f"Campo: {r.get('field')}\nMotivo: {r.get('reason') or '—'}"
            it.setToolTip(0, tip)
            it.setToolTip(2, r.get("summary", ""))
            tree.addTopLevelItem(it)
        tree.resizeColumnToContents(0)
        tree.resizeColumnToContents(1)
        if results:
            self.lay.addWidget(tree)
        self.finish_layout()
