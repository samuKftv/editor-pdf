"""Reglas en centímetros alrededor del visor y cuadrícula opcional sobre las páginas."""
from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import QWidget

from ..theme import BRAND_MAGENTA, colors

PT_PER_CM = 72.0 / 2.54
RULER = 22  # grosor de las reglas en píxeles


class Ruler(QWidget):
    """Regla horizontal o vertical. El cero está en la esquina superior izquierda de la página actual."""

    def __init__(self, view, horizontal: bool):
        super().__init__(view)
        self.view = view
        self.horizontal = horizontal
        self.marker: float | None = None   # posición del ratón (píxeles del área visible)
        self.span: tuple[float, float] | None = None  # zona resaltada (párrafo que se mueve…)
        self.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self.hide()

    def _origin(self) -> float:
        v = self.view
        if not v.pages:
            return 0.0
        item = v.pages[min(v.current_page(), len(v.pages) - 1)]
        p = v.mapFromScene(item.pos())
        return float(p.x() if self.horizontal else p.y())

    def paintEvent(self, ev):
        c = colors()
        p = QPainter(self)
        p.fillRect(self.rect(), QColor(c.panel))
        p.setPen(QPen(QColor(c.border), 1))
        if self.horizontal:
            p.drawLine(0, self.height() - 1, self.width(), self.height() - 1)
        else:
            p.drawLine(self.width() - 1, 0, self.width() - 1, self.height())
        zoom = max(self.view.zoom, 0.01)
        px_mm = zoom * PT_PER_CM / 10.0
        origin = self._origin()
        length = self.width() if self.horizontal else self.height()
        f = QFont(self.font())
        f.setPixelSize(9)
        p.setFont(f)
        tick = QColor(c.muted)
        step_mm = 1 if px_mm >= 4 else (5 if px_mm >= 1 else 10)
        label_every = 10 if px_mm * 10 >= 24 else (50 if px_mm * 50 >= 24 else 100)
        first = int(-origin / px_mm) - 1
        last = int((length - origin) / px_mm) + 1
        mm = first - first % step_mm
        while mm <= last:
            pos = origin + mm * px_mm
            if mm % 10 == 0:
                size = RULER * 0.55
            elif mm % 5 == 0:
                size = RULER * 0.35
            else:
                size = RULER * 0.2
            p.setPen(QPen(tick, 1))
            if self.horizontal:
                p.drawLine(QPointF(pos, RULER - size), QPointF(pos, RULER))
            else:
                p.drawLine(QPointF(RULER - size, pos), QPointF(RULER, pos))
            if mm % label_every == 0:
                p.setPen(QColor(c.text))
                txt = str(mm // 10)
                if self.horizontal:
                    p.drawText(QPointF(pos + 2, 10), txt)
                else:
                    p.save()
                    p.translate(10, pos + 2)
                    p.rotate(-90)
                    p.drawText(QPointF(-p.fontMetrics().horizontalAdvance(txt), 0), txt)
                    p.restore()
            mm += step_mm
        if self.span is not None:
            a, b = self.span
            col = QColor(BRAND_MAGENTA)
            col.setAlpha(60)
            if self.horizontal:
                p.fillRect(QRectF(a, 0, b - a, RULER), col)
            else:
                p.fillRect(QRectF(0, a, RULER, b - a), col)
        if self.marker is not None:
            p.setPen(QPen(QColor(BRAND_MAGENTA), 1))
            if self.horizontal:
                p.drawLine(QPointF(self.marker, 0), QPointF(self.marker, RULER))
            else:
                p.drawLine(QPointF(0, self.marker), QPointF(RULER, self.marker))
        p.end()


class RulerCorner(QWidget):
    def __init__(self, view):
        super().__init__(view)
        self.setToolTip("Reglas en centímetros (Ver → Reglas)")
        self.hide()

    def paintEvent(self, ev):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor(colors().panel))
        p.setPen(QColor(colors().muted))
        f = QFont(self.font())
        f.setPixelSize(8)
        p.setFont(f)
        p.drawText(self.rect(), Qt.AlignCenter, "cm")
        p.end()


def draw_grid(view, painter: QPainter, rect: QRectF):
    """Cuadrícula de 5 mm (líneas más marcadas cada centímetro) sobre las páginas visibles."""
    step = view.grid_step
    if step <= 0:
        return
    zoom = max(view.zoom, 0.01)
    if step * zoom < 4:  # demasiado densa: solo centímetros
        step = PT_PER_CM
    minor = QColor(56, 48, 137, 28)
    major = QColor(56, 48, 137, 60)
    painter.save()
    for item in view.pages:
        pr = QRectF(item.pos(), item.page_rect().size())
        if not pr.intersects(rect):
            continue
        painter.setClipRect(pr)
        vis = pr.intersected(rect)
        for horizontal in (False, True):
            a0 = (vis.top() if horizontal else vis.left()) - (pr.top() if horizontal else pr.left())
            a1 = (vis.bottom() if horizontal else vis.right()) - (pr.top() if horizontal else pr.left())
            i = int(a0 // step)
            while i * step <= a1:
                v = i * step
                is_major = abs((v / PT_PER_CM) - round(v / PT_PER_CM)) < 1e-3
                painter.setPen(QPen(major if is_major else minor, 0))
                if horizontal:
                    y = pr.top() + v
                    painter.drawLine(QPointF(vis.left(), y), QPointF(vis.right(), y))
                else:
                    x = pr.left() + v
                    painter.drawLine(QPointF(x, vis.top()), QPointF(x, vis.bottom()))
                i += 1
    painter.restore()
