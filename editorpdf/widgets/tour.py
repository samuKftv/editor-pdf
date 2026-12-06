"""Recorrido guiado: oscurece la ventana y señala, paso a paso, las partes principales."""
from __future__ import annotations

from PySide6.QtCore import QEvent, QPoint, QRect, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (QFrame, QGraphicsDropShadowEffect, QHBoxLayout, QLabel, QPushButton, QVBoxLayout,
                               QWidget)

from ..platform import kb
from ..theme import BRAND_TEAL


class TourOverlay(QWidget):
    finished = Signal()

    def __init__(self, win: QWidget, steps: list[tuple]):
        """`steps`: lista de (widget o función que lo devuelve, título, texto)."""
        super().__init__(win)
        self.win = win
        self.steps = steps
        self.i = 0
        self.setObjectName("TourOverlay")
        self.setFocusPolicy(Qt.StrongFocus)
        self.bubble = QFrame(self)
        self.bubble.setObjectName("TourBubble")
        self.bubble.setAttribute(Qt.WA_StyledBackground, True)
        self.bubble.setFixedWidth(360)
        sh = QGraphicsDropShadowEffect(self.bubble)
        sh.setBlurRadius(30)
        sh.setOffset(0, 6)
        sh.setColor(QColor(0, 0, 0, 110))
        self.bubble.setGraphicsEffect(sh)
        bl = QVBoxLayout(self.bubble)
        bl.setContentsMargins(20, 16, 20, 14)
        bl.setSpacing(8)
        self.step_label = QLabel()
        self.step_label.setObjectName("TourStep")
        self.title = QLabel()
        self.title.setObjectName("TourTitle")
        self.title.setWordWrap(True)
        self.text = QLabel()
        self.text.setObjectName("TourText")
        self.text.setWordWrap(True)
        bl.addWidget(self.step_label)
        bl.addWidget(self.title)
        bl.addWidget(self.text)
        row = QHBoxLayout()
        self.skip = QPushButton("Saltar")
        self.skip.setProperty("flat", True)
        self.skip.clicked.connect(self.finish)
        self.prev_btn = QPushButton("Anterior")
        self.prev_btn.clicked.connect(lambda: self.go(self.i - 1))
        self.next_btn = QPushButton("Siguiente")
        self.next_btn.setProperty("primary", True)
        self.next_btn.clicked.connect(lambda: self.go(self.i + 1))
        row.addWidget(self.skip)
        row.addStretch(1)
        row.addWidget(self.prev_btn)
        row.addWidget(self.next_btn)
        bl.addLayout(row)
        win.installEventFilter(self)
        self.setGeometry(win.rect())
        self.show()
        self.raise_()
        self.setFocus()
        self.go(0)

    # ------------------------------------------------------------------ pasos
    def _target(self) -> QRect:
        tgt = self.steps[self.i][0]
        w = tgt() if callable(tgt) else tgt
        if w is None or not w.isVisible():
            return QRect()
        top_left = w.mapTo(self.win, QPoint(0, 0))
        return QRect(top_left, w.size()).adjusted(-6, -6, 6, 6).intersected(self.rect().adjusted(4, 4, -4, -4))

    def go(self, i: int):
        if i >= len(self.steps):
            self.finish()
            return
        self.i = max(0, i)
        _t, title, text = self.steps[self.i]
        self.step_label.setText(f"Paso {self.i + 1} de {len(self.steps)}")
        self.title.setText(title)
        self.text.setText(kb(text))
        self.prev_btn.setVisible(self.i > 0)
        self.next_btn.setText("¡Empezar!" if self.i == len(self.steps) - 1 else "Siguiente")
        self._place()
        self.update()

    def _place(self):
        self.bubble.adjustSize()
        r = self._target()
        bw, bh = self.bubble.width(), self.bubble.height()
        W, H = self.width(), self.height()
        if r.isNull():
            x, y = (W - bw) // 2, (H - bh) // 2
        elif r.right() + 16 + bw < W:          # a la derecha
            x, y = r.right() + 16, r.top() + 10
        elif r.bottom() + 16 + bh < H:         # debajo
            x, y = r.left() + 10, r.bottom() + 16
        elif r.left() - 16 - bw > 0:           # a la izquierda
            x, y = r.left() - 16 - bw, r.top() + 10
        else:                                  # encima
            x, y = r.left() + 10, r.top() - 16 - bh
        x = max(12, min(x, W - bw - 12))
        y = max(12, min(y, H - bh - 12))
        self.bubble.move(x, y)

    def finish(self):
        from ..settings import settings
        settings().set("tour/done", True)
        self.win.removeEventFilter(self)
        self.hide()
        self.finished.emit()
        self.deleteLater()

    # ------------------------------------------------------------------ eventos
    def eventFilter(self, obj, ev):
        if obj is self.win and ev.type() == QEvent.Resize:
            self.setGeometry(self.win.rect())
            self._place()
        return False

    def paintEvent(self, ev):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        path = QPainterPath()
        path.addRect(QRectF(self.rect()))
        r = self._target()
        hole = QPainterPath()
        if not r.isNull():
            hole.addRoundedRect(QRectF(r), 12, 12)
            path = path.subtracted(hole)
        p.fillPath(path, QColor(12, 10, 35, 155))
        if not r.isNull():
            p.setPen(QPen(QColor(BRAND_TEAL), 3))
            p.drawPath(hole)
        p.end()

    def mousePressEvent(self, ev):
        ev.accept()  # el resto de la ventana queda bloqueado mientras dura el recorrido

    def keyPressEvent(self, ev):
        if ev.key() == Qt.Key_Escape:
            self.finish()
        elif ev.key() in (Qt.Key_Right, Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space):
            self.go(self.i + 1)
        elif ev.key() == Qt.Key_Left:
            self.go(self.i - 1)
        else:
            super().keyPressEvent(ev)
