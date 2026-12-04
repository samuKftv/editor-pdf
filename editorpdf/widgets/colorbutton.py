"""Botón selector de color con paleta rápida."""
from __future__ import annotations

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtGui import QColor, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import (QColorDialog, QGridLayout, QLabel, QPushButton, QToolButton, QVBoxLayout, QWidget,
                               QWidgetAction, QMenu)

from ..theme import colors
from ..toolstyle import BRAND_SWATCHES, SWATCHES


def swatch_icon(color: str, size: int = 18, none_label: bool = False) -> QIcon:
    pm = QPixmap(size * 2, size * 2)
    pm.setDevicePixelRatio(2)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    r = pm.rect().adjusted(2, 2, -2, -2)
    if color:
        p.setBrush(QColor(color))
        p.setPen(QColor(0, 0, 0, 60))
        p.drawRoundedRect(r.x() / 2, r.y() / 2, r.width() / 2, r.height() / 2, 4, 4)
    else:
        p.setBrush(QColor("#ffffff"))
        p.setPen(QColor(0, 0, 0, 80))
        p.drawRoundedRect(r.x() / 2, r.y() / 2, r.width() / 2, r.height() / 2, 4, 4)
        p.setPen(QColor("#e03131"))
        p.drawLine(r.x() / 2 + 2, r.bottom() / 2 - 2, r.right() / 2 - 2, r.y() / 2 + 2)
    p.end()
    return QIcon(pm)


class ColorButton(QToolButton):
    colorChanged = Signal(str)

    def __init__(self, color: str = "#000000", allow_none: bool = False, parent=None):
        super().__init__(parent)
        self.setObjectName("ColorButton")
        self._color = color
        self.allow_none = allow_none
        self.setPopupMode(QToolButton.InstantPopup)
        self.setIconSize(QSize(18, 18))
        self.setToolButtonStyle(Qt.ToolButtonIconOnly)
        self.setCursor(Qt.PointingHandCursor)
        self._build_menu()
        self._update()

    def color(self) -> str:
        return self._color

    def set_color(self, c: str, emit: bool = False):
        self._color = c or ""
        self._update()
        if emit:
            self.colorChanged.emit(self._color)

    def _update(self):
        self.setIcon(swatch_icon(self._color))
        self.setToolTip(self._color.upper() if self._color else "Sin color")

    def _build_menu(self):
        menu = QMenu(self)
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(6, 6, 6, 6)
        grid = QGridLayout()
        grid.setSpacing(4)
        for i, c in enumerate(SWATCHES):
            grid.addWidget(self._swatch(c, c.upper()), i // 6, i % 6)
        lay.addLayout(grid)
        brand_title = QLabel("Colores corporativos")
        brand_title.setObjectName("PanelSubtitle")
        lay.addWidget(brand_title)
        brand = QGridLayout()
        brand.setSpacing(4)
        for i, (c, name) in enumerate(BRAND_SWATCHES):
            brand.addWidget(self._swatch(c, f"{name} ({c.upper()})"), 0, i)
        lay.addLayout(brand)
        if self.allow_none:
            nb = QPushButton("Sin color")
            nb.setProperty("flat", True)
            nb.clicked.connect(lambda: self._pick(""))
            lay.addWidget(nb)
        more = QPushButton("Más colores…")
        more.setProperty("flat", True)
        more.clicked.connect(self._more)
        lay.addWidget(more)
        act = QWidgetAction(menu)
        act.setDefaultWidget(w)
        menu.addAction(act)
        self.setMenu(menu)

    def _swatch(self, c: str, tip: str) -> QPushButton:
        b = QPushButton()
        b.setFixedSize(22, 22)
        b.setToolTip(tip)
        b.setStyleSheet(f"QPushButton {{ background: {c}; border: 1px solid rgba(0,0,0,0.25); border-radius: 11px;"
                        f" padding: 0; min-height: 0; }} QPushButton:hover {{ border: 2px solid {colors().accent}; }}")
        b.setCursor(Qt.PointingHandCursor)
        b.clicked.connect(lambda _=False, col=c: self._pick(col))
        return b

    def _pick(self, c: str):
        self.menu().hide()
        self.set_color(c, emit=True)

    def _more(self):
        self.menu().hide()
        for i, (c, _name) in enumerate(BRAND_SWATCHES):
            QColorDialog.setCustomColor(i, QColor(c))
        col = QColorDialog.getColor(QColor(self._color or "#ffffff"), self.window(), "Elegir color")
        if col.isValid():
            self.set_color(col.name(), emit=True)
