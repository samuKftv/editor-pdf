"""Barra flotante sobre el documento (formato del texto, alinear párrafos…)."""
from __future__ import annotations

from PySide6.QtCore import QPoint, QRect, QSize, Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QFrame, QGraphicsDropShadowEffect, QHBoxLayout, QLabel, QToolButton, QWidget

from .. import icons
from ..platform import kb


class FloatingBar(QFrame):
    """Pequeña barra con botones que se coloca junto a lo que se está editando.

    Es un widget hijo del área visible del visor: no cambia de tamaño con el zoom.
    """

    def __init__(self, parent: QWidget):
        super().__init__(parent)
        self.setObjectName("FloatBar")
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setFocusPolicy(Qt.NoFocus)
        self._lay = QHBoxLayout(self)
        self._lay.setContentsMargins(6, 4, 6, 4)
        self._lay.setSpacing(2)
        shadow = QGraphicsDropShadowEffect(self)
        shadow.setBlurRadius(18)
        shadow.setOffset(0, 3)
        shadow.setColor(QColor(0, 0, 0, 70))
        self.setGraphicsEffect(shadow)
        self.hide()

    def add_label(self, text: str) -> QLabel:
        lb = QLabel(text)
        lb.setObjectName("FloatBarLabel")
        self._lay.addWidget(lb)
        return lb

    def add_button(self, icon_name: str, tone: str, tip: str, slot=None, checkable: bool = False,
                   text: str = "") -> QToolButton:
        b = QToolButton()
        b.setObjectName("FloatButton")
        b.setToolTip(kb(tip))
        b.setFocusPolicy(Qt.NoFocus)
        b.setCursor(Qt.PointingHandCursor)
        b.setCheckable(checkable)
        b.setIconSize(QSize(26, 26))
        icons.bind_tile(b, icon_name, tone)
        if text:
            b.setText(text)
            b.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        if slot is not None:
            b.clicked.connect(lambda *_: slot())
        self._lay.addWidget(b)
        return b

    def add_widget(self, w: QWidget) -> QWidget:
        w.setFocusPolicy(Qt.NoFocus)
        self._lay.addWidget(w)
        return w

    def add_separator(self):
        sep = QFrame()
        sep.setObjectName("FloatSeparator")
        sep.setFixedSize(1, 24)
        self._lay.addWidget(sep)

    def place_near(self, target: QRect, gap: int = 10):
        """Coloca la barra encima de `target` (coordenadas del área visible) o debajo si no cabe."""
        self.adjustSize()
        par = self.parentWidget()
        if par is None:
            return
        w, h = self.width(), self.height()
        x = target.left()
        y = target.top() - h - gap
        if y < 4:
            y = target.bottom() + gap
        if y + h > par.height() - 4:
            y = max(4, min(target.top() + 4, par.height() - h - 4))
        x = max(4, min(x, par.width() - w - 4))
        self.move(QPoint(int(x), int(y)))
        self.raise_()
        self.show()
