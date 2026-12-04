"""Pantalla de inicio: acciones rápidas y archivos recientes."""
from __future__ import annotations

import datetime as _dt
import os

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtWidgets import (QFrame, QGridLayout, QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QMenu,
                               QPushButton, QSizePolicy, QVBoxLayout, QWidget)

from .. import APP_NAME, __version__, icons
from ..settings import resource_path, settings
from ..theme import colors, theme


class ActionTile(QPushButton):
    def __init__(self, icon_name: str, title: str, subtitle: str, tone: str = "indigo"):
        super().__init__()
        self._tone = tone
        self.setObjectName("ActionTile")
        self.setCursor(Qt.PointingHandCursor)
        self.setMinimumWidth(250)
        self.setFixedHeight(80)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(12, 10, 14, 10)
        lay.setSpacing(14)
        self.ic = QLabel()
        self._icon_name = icon_name
        lay.addWidget(self.ic)
        txt = QVBoxLayout()
        txt.setSpacing(0)
        t = QLabel(title)
        t.setStyleSheet("font-weight: 700; font-size: 11pt; background: transparent;")
        s = QLabel(subtitle)
        s.setObjectName("Hint")
        s.setStyleSheet("background: transparent;")
        txt.addWidget(t)
        txt.addWidget(s)
        lay.addLayout(txt, 1)
        self.arrow = QLabel()
        lay.addWidget(self.arrow)
        for w in (self.ic, t, s, self.arrow):
            w.setAttribute(Qt.WA_TransparentForMouseEvents)
        self._update_icon()
        theme().changed.connect(self._update_icon)

    def _update_icon(self):
        self.ic.setPixmap(icons.tile(self._icon_name, self._tone).pixmap(QSize(50, 50)))
        self.arrow.setPixmap(icons.icon("chevron-right", colors().muted).pixmap(QSize(20, 20)))


class WelcomeWidget(QWidget):
    openRequested = Signal()
    openPath = Signal(str)
    actionRequested = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("Welcome")
        self.setAttribute(Qt.WA_StyledBackground, True)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(24, 24, 24, 24)
        outer.addStretch(1)
        card = QFrame()
        card.setObjectName("WelcomeCard")
        card.setMaximumWidth(1120)
        card.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Maximum)
        cl = QHBoxLayout(card)
        cl.setContentsMargins(36, 32, 36, 32)
        cl.setSpacing(36)

        left = QVBoxLayout()
        left.setSpacing(6)
        head = QHBoxLayout()
        self.logo = QLabel()
        head.addWidget(self.logo)
        tl = QVBoxLayout()
        tl.setSpacing(0)
        title = QLabel(APP_NAME)
        title.setObjectName("WelcomeTitle")
        sub = QLabel("Edita, anota, firma y convierte tus PDF. Todo en tu equipo, sin conexión.")
        sub.setObjectName("WelcomeSubtitle")
        sub.setWordWrap(True)
        tl.addWidget(title)
        tl.addWidget(sub)
        head.addLayout(tl, 1)
        left.addLayout(head)
        left.addSpacing(10)
        bar = QFrame()
        bar.setObjectName("WelcomeBar")
        bar.setFixedWidth(120)
        left.addWidget(bar)
        left.addSpacing(14)
        q = QLabel("¿Qué quieres hacer?")
        q.setObjectName("WelcomeQuestion")
        left.addWidget(q)
        left.addSpacing(6)
        grid = QGridLayout()
        grid.setSpacing(12)
        tiles = [
            ("folder-open", "Abrir un PDF", "Ver, comentar o imprimir", "open", "amber"),
            ("text-box-edit", "Editar el texto", "Cambiar lo que pone el PDF", "task_edit", "magenta"),
            ("draw-pen", "Firmar un PDF", "A mano o con certificado", "task_sign", "orange"),
            ("form-select", "Rellenar un formulario", "Escribir en los campos", "task_fill", "purple"),
            ("call-merge", "Unir varios PDF", "Juntarlos en un solo archivo", "merge", "teal"),
            ("image-multiple", "Fotos a PDF", "Crear un PDF con imágenes", "images", "sky"),
            ("microsoft-word", "Word o Excel a PDF", "Documentos de Office", "office", "word"),
            ("text-recognition", "Leer un escaneado", "Reconocer el texto (OCR)", "ocr_file", "green"),
        ]
        for i, (ic, t, s, key, tone) in enumerate(tiles):
            tile = ActionTile(ic, t, s, tone=tone)
            tile.clicked.connect(lambda _=False, k=key: self.openRequested.emit() if k == "open"
                                 else self.actionRequested.emit(k))
            grid.addWidget(tile, i // 2, i % 2)
        left.addLayout(grid)
        left.addSpacing(10)
        hint = QLabel("Consejo: también puedes arrastrar archivos PDF a esta ventana para abrirlos.")
        hint.setObjectName("Hint")
        left.addWidget(hint)
        left.addStretch(1)
        cl.addLayout(left, 3)

        right = QVBoxLayout()
        rh = QHBoxLayout()
        rt = QLabel("Recientes")
        rt.setStyleSheet("font-weight: 600; font-size: 11pt;")
        rh.addWidget(rt)
        rh.addStretch(1)
        clear = QPushButton("Borrar lista")
        clear.setProperty("flat", True)
        clear.clicked.connect(self._clear_recent)
        rh.addWidget(clear)
        right.addLayout(rh)
        self.recent = QListWidget()
        self.recent.setObjectName("RecentList")
        self.recent.setIconSize(QSize(22, 22))
        self.recent.setMinimumWidth(240)
        self.recent.setMaximumWidth(340)
        self.recent.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.recent.setTextElideMode(Qt.ElideMiddle)
        self.recent.itemActivated.connect(self._open_item)
        self.recent.itemClicked.connect(self._open_item)
        self.recent.setContextMenuPolicy(Qt.CustomContextMenu)
        self.recent.customContextMenuRequested.connect(self._recent_menu)
        right.addWidget(self.recent, 1)
        self.no_recent = QLabel("Aún no has abierto ningún documento.")
        self.no_recent.setObjectName("Hint")
        right.addWidget(self.no_recent)
        cl.addLayout(right, 2)

        row = QHBoxLayout()
        row.addStretch(1)
        row.addWidget(card, 40)
        row.addStretch(1)
        outer.addLayout(row)
        outer.addStretch(1)
        ver = QLabel(f"Versión {__version__}")
        ver.setObjectName("Hint")
        ver.setAlignment(Qt.AlignCenter)
        outer.addWidget(ver)
        theme().changed.connect(self._update_logo)
        self._update_logo()
        self.refresh()

    def _update_logo(self):
        from PySide6.QtGui import QIcon
        ico = QIcon(resource_path("icons", "app.png"))
        if ico.isNull():
            ico = icons.icon("file-pdf-box", colors().brand3_fg)
        self.logo.setPixmap(ico.pixmap(QSize(60, 60)))

    def refresh(self):
        self.recent.clear()
        files = settings().recent_files()
        for f in files:
            exists = os.path.isfile(f)
            name = os.path.basename(f)
            folder = os.path.dirname(f)
            when = ""
            if exists:
                try:
                    when = _dt.datetime.fromtimestamp(os.path.getmtime(f)).strftime("%d/%m/%Y")
                except OSError:
                    pass
            it = QListWidgetItem(icons.icon("file-pdf-box", colors().brand3_fg if exists else colors().muted),
                                 f"{name}\n{folder}" + (f"  ·  {when}" if when else ""))
            it.setData(Qt.UserRole, f)
            it.setToolTip(f if exists else f"{f}\n(no se encuentra el archivo)")
            if not exists:
                it.setForeground(Qt.gray)
            self.recent.addItem(it)
        self.no_recent.setVisible(not files)
        self.recent.setVisible(bool(files))

    def _open_item(self, it):
        path = it.data(Qt.UserRole)
        if path:
            self.openPath.emit(path)

    def _clear_recent(self):
        settings().clear_recent()
        self.refresh()

    def _recent_menu(self, pos):
        it = self.recent.itemAt(pos)
        if it is None:
            return
        m = QMenu(self)
        m.addAction("Abrir", lambda: self._open_item(it))
        m.addAction("Quitar de la lista", lambda: (settings().remove_recent(it.data(Qt.UserRole)), self.refresh()))
        m.exec(self.recent.viewport().mapToGlobal(pos))
