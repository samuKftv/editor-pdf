"""Crear y gestionar sellos con el logo del centro (y, si se quiere, una firma)."""
from __future__ import annotations

import os
import shutil
import time

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (QCheckBox, QComboBox, QFileDialog, QFormLayout, QHBoxLayout, QLabel, QLineEdit,
                               QListWidget, QListWidgetItem, QPlainTextEdit, QPushButton)

from .. import icons
from ..settings import data_dir, settings
from ..stamps import logo_stamps, render_template, save_logo_stamps
from ..widgets.colorbutton import ColorButton
from .basic import BaseDialog
from .signatures import saved_signatures


def _logos_dir() -> str:
    d = os.path.join(str(data_dir()), "logos")
    os.makedirs(d, exist_ok=True)
    return d


class LogoStampDialog(BaseDialog):
    """Diseña un sello: logo, título, líneas (con {fecha}, {hora}, {nombre}), color y firma opcional."""

    def __init__(self, parent, template: dict | None = None):
        super().__init__(parent, "Sello con logo", "Guardar sello", 820)
        t = dict(template or {})
        self._orig_name = t.get("name")
        self.header("Crea un sello con el logo del centro. Se guarda para usarlo siempre desde el botón «Sello». "
                    "En las líneas puedes escribir {fecha}, {hora} o {nombre} y se rellenan al ponerlo.")
        body = QHBoxLayout()
        form = QFormLayout()
        self.name = QLineEdit(t.get("name", ""))
        self.name.setPlaceholderText("Por ejemplo: Sello de Secretaría")
        form.addRow("Nombre del sello:", self.name)
        row = QHBoxLayout()
        self.logo = QLineEdit(t.get("logo", ""))
        self.logo.setReadOnly(True)
        self.logo.setPlaceholderText("Sin logo")
        b = QPushButton("Elegir…")
        b.clicked.connect(self._choose_logo)
        clr = QPushButton("Quitar")
        clr.clicked.connect(lambda: (self.logo.clear(), self._preview()))
        row.addWidget(self.logo, 1)
        row.addWidget(b)
        row.addWidget(clr)
        form.addRow("Logo:", row)
        self.title_edit = QLineEdit(t.get("title", ""))
        self.title_edit.setPlaceholderText("Nombre del centro o departamento")
        form.addRow("Título:", self.title_edit)
        self.lines = QPlainTextEdit("\n".join(t.get("lines", ["Secretaría", "Fecha: {fecha}"])))
        self.lines.setFixedHeight(84)
        form.addRow("Líneas:", self.lines)
        self.color = ColorButton(t.get("color", "#383089"))
        form.addRow("Color:", self.color)
        self.border = QCheckBox("Con marco")
        self.border.setChecked(bool(t.get("border", True)))
        form.addRow("", self.border)
        self.sig = QComboBox()
        self.sig.addItem("Sin firma", "")
        for f in saved_signatures():
            self.sig.addItem(QPixmap(f).scaledToHeight(24, Qt.SmoothTransformation), "", f)
        i = self.sig.findData(t.get("signature", ""))
        self.sig.setCurrentIndex(max(0, i))
        self.sig.setIconSize(self.sig.iconSize() * 3)
        form.addRow("Firma:", self.sig)
        body.addLayout(form, 3)
        self.preview = QLabel()
        self.preview.setFixedSize(300, 170)
        self.preview.setAlignment(Qt.AlignCenter)
        self.preview.setObjectName("StampPreview")
        body.addWidget(self.preview, 2)
        self.lay.addLayout(body)
        self.finish_layout()
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(150)
        self._timer.timeout.connect(self._preview)
        for sig in (self.title_edit.textChanged, self.lines.textChanged, self.color.colorChanged,
                    self.border.toggled, self.sig.currentIndexChanged):
            sig.connect(lambda *_: self._timer.start())
        self._preview()

    def _choose_logo(self):
        f, _ = QFileDialog.getOpenFileName(self, "Logo del centro", settings().last_dir,
                                           "Imágenes (*.png *.jpg *.jpeg *.bmp *.gif *.svg)")
        if f:
            self.logo.setText(f)
            self._preview()

    def template(self) -> dict:
        return {"name": self.name.text().strip(), "logo": self.logo.text().strip(),
                "title": self.title_edit.text().strip(),
                "lines": [ln for ln in self.lines.toPlainText().splitlines()],
                "color": self.color.color(), "border": self.border.isChecked(),
                "signature": self.sig.currentData() or ""}

    def _preview(self):
        png, _w, _h = render_template(self.template(), settings().author, scale=2.0)
        pm = QPixmap()
        pm.loadFromData(png)
        if pm.width() > 290 or pm.height() > 160:
            pm = pm.scaled(290, 160, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        self.preview.setPixmap(pm)

    def validate(self):
        t = self.template()
        if not t["name"]:
            self.error("Ponle un nombre al sello para encontrarlo luego.")
            return False
        if not (t["title"] or any(ln.strip() for ln in t["lines"]) or t["logo"]):
            self.error("Añade al menos un logo, un título o una línea de texto.")
            return False
        return True

    def save(self) -> dict:
        t = self.template()
        # copiamos el logo a la carpeta de datos para que el sello siga funcionando aunque se mueva el original
        if t["logo"] and os.path.isfile(t["logo"]) and os.path.dirname(os.path.abspath(t["logo"])) != _logos_dir():
            ext = os.path.splitext(t["logo"])[1].lower() or ".png"
            dst = os.path.join(_logos_dir(), f"logo_{int(time.time() * 1000)}{ext}")
            shutil.copyfile(t["logo"], dst)
            t["logo"] = dst
        items = [x for x in logo_stamps() if x.get("name") not in (self._orig_name, t["name"])]
        items.insert(0, t)
        save_logo_stamps(items)
        return t


class ManageStampsDialog(BaseDialog):
    def __init__(self, parent):
        super().__init__(parent, "Mis sellos", "Cerrar", 520)
        self.buttons.button(self.buttons.StandardButton.Cancel).hide()
        self.list = QListWidget()
        self.list.setIconSize(self.list.iconSize() * 4)
        self.lay.addWidget(self.list, 1)
        row = QHBoxLayout()
        new = QPushButton("Nuevo…")
        icons.bind(new, "plus", "tone:green")
        new.clicked.connect(self._new)
        edit = QPushButton("Modificar…")
        icons.bind(edit, "pencil", "tone:blue")
        edit.clicked.connect(self._edit)
        delete = QPushButton("Eliminar")
        icons.bind(delete, "delete", "tone:red")
        delete.clicked.connect(self._delete)
        for b in (new, edit, delete):
            row.addWidget(b)
        row.addStretch(1)
        self.lay.addLayout(row)
        self.finish_layout()
        self._fill()

    def _fill(self):
        self.list.clear()
        for t in logo_stamps():
            png, _w, _h = render_template(t, settings().author, scale=1.5)
            pm = QPixmap()
            pm.loadFromData(png)
            it = QListWidgetItem(pm, t["name"])
            it.setData(Qt.UserRole, t["name"])
            self.list.addItem(it)

    def _current(self) -> dict | None:
        it = self.list.currentItem()
        if it is None:
            return None
        name = it.data(Qt.UserRole)
        return next((t for t in logo_stamps() if t["name"] == name), None)

    def _new(self):
        dlg = LogoStampDialog(self)
        if dlg.exec():
            dlg.save()
            self._fill()

    def _edit(self):
        t = self._current()
        if t is None:
            return
        dlg = LogoStampDialog(self, t)
        if dlg.exec():
            dlg.save()
            self._fill()

    def _delete(self):
        t = self._current()
        if t is None:
            return
        save_logo_stamps([x for x in logo_stamps() if x["name"] != t["name"]])
        self._fill()
