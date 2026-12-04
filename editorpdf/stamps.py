"""Sellos predefinidos y personalizados, dibujados como imágenes PNG transparentes."""
from __future__ import annotations

import datetime as _dt

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QImage, QPainter, QPainterPath, QPen

STAMPS = [
    ("APROBADO", "#1e9e4a"),
    ("RECHAZADO", "#e03131"),
    ("REVISADO", "#2f6bed"),
    ("BORRADOR", "#7a7f87"),
    ("CONFIDENCIAL", "#e03131"),
    ("URGENTE", "#f76707"),
    ("RECIBIDO", "#2f6bed"),
    ("PAGADO", "#1e9e4a"),
    ("COPIA", "#7a7f87"),
    ("ORIGINAL", "#1a3a8f"),
    ("FIRMADO", "#1a3a8f"),
    ("NO VÁLIDO", "#e03131"),
]


def image_to_png(img: QImage) -> bytes:
    ba = QByteArray()
    buf = QBuffer(ba)
    buf.open(QIODevice.WriteOnly)
    img.save(buf, "PNG")
    buf.close()
    return bytes(ba)


def render_stamp(text: str, color: str, subtitle: str | None = None, scale: float = 4.0) -> tuple[bytes, float, float]:
    """Devuelve (png, ancho_pt, alto_pt) de un sello con borde redondeado."""
    col = QColor(color)
    title_font = QFont("Arial")
    title_font.setBold(True)
    title_font.setPointSizeF(18 * scale)
    title_font.setLetterSpacing(QFont.PercentageSpacing, 104)
    sub_font = QFont("Arial")
    sub_font.setPointSizeF(7.5 * scale)
    fm = QFontMetricsF(title_font)
    sm = QFontMetricsF(sub_font)
    if subtitle is None:
        subtitle = _dt.datetime.now().strftime("%d/%m/%Y %H:%M")
    pad_x, pad_y = 12 * scale, 6 * scale
    w = max(fm.horizontalAdvance(text), sm.horizontalAdvance(subtitle) if subtitle else 0) + 2 * pad_x
    h = fm.height() + (sm.height() + 2 * scale if subtitle else 0) + 2 * pad_y
    img = QImage(int(w) + 4, int(h) + 4, QImage.Format_ARGB32_Premultiplied)
    img.fill(Qt.transparent)
    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing)
    p.setRenderHint(QPainter.TextAntialiasing)
    rect = QRectF(2, 2, w, h)
    fill = QColor(col)
    fill.setAlpha(22)
    path = QPainterPath()
    path.addRoundedRect(rect, 7 * scale, 7 * scale)
    p.fillPath(path, fill)
    p.setPen(QPen(col, 2.4 * scale))
    p.drawPath(path)
    p.setPen(col)
    p.setFont(title_font)
    title_rect = QRectF(rect.left(), rect.top() + pad_y, rect.width(), fm.height())
    p.drawText(title_rect, Qt.AlignHCenter | Qt.AlignVCenter, text)
    if subtitle:
        p.setFont(sub_font)
        sub_rect = QRectF(rect.left(), title_rect.bottom() + 1 * scale, rect.width(), sm.height())
        p.drawText(sub_rect, Qt.AlignHCenter | Qt.AlignVCenter, subtitle)
    p.end()
    return image_to_png(img), img.width() / scale * 0.75, img.height() / scale * 0.75
