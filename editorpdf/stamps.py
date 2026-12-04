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


# ============================================================================ sellos con logo
def render_logo_stamp(title: str, lines: list[str], color: str, logo_path: str | None = None,
                      signature_path: str | None = None, border: bool = True,
                      scale: float = 4.0) -> tuple[bytes, float, float]:
    """Sello del centro: logo a la izquierda, título y líneas a la derecha y, opcional, una firma debajo.

    Devuelve (png, ancho_pt, alto_pt).
    """
    col = QColor(color)
    title_font = QFont("Arial")
    title_font.setBold(True)
    title_font.setPointSizeF(12 * scale)
    line_font = QFont("Arial")
    line_font.setPointSizeF(8 * scale)
    fm = QFontMetricsF(title_font)
    lm = QFontMetricsF(line_font)
    lines = [ln for ln in lines if ln.strip()]
    pad = 8 * scale
    gap = 8 * scale
    text_h = (fm.height() if title else 0) + len(lines) * (lm.height() + 1 * scale)
    text_w = max([fm.horizontalAdvance(title) if title else 0] + [lm.horizontalAdvance(ln) for ln in lines])
    logo = QImage(logo_path) if logo_path else QImage()
    logo_h = max(text_h, 28 * scale)
    logo_w = 0.0
    if not logo.isNull():
        logo_w = logo.width() * logo_h / max(1, logo.height())
        if logo_w > 110 * scale:
            logo_w = 110 * scale
            logo_h = logo.height() * logo_w / max(1, logo.width())
    sig = QImage(signature_path) if signature_path else QImage()
    sig_w = sig_h = 0.0
    content_w = (logo_w + gap if logo_w else 0) + text_w
    if not sig.isNull():
        sig_h = 34 * scale
        sig_w = sig.width() * sig_h / max(1, sig.height())
        if sig_w > max(content_w, 120 * scale):
            sig_w = max(content_w, 120 * scale)
            sig_h = sig.height() * sig_w / max(1, sig.width())
    head_h = max(logo_h if logo_w else 0, text_h)
    w = max(content_w, sig_w) + 2 * pad
    h = head_h + (sig_h + 4 * scale if sig_h else 0) + 2 * pad
    img = QImage(int(w) + 4, int(h) + 4, QImage.Format_ARGB32_Premultiplied)
    img.fill(Qt.transparent)
    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing)
    p.setRenderHint(QPainter.SmoothPixmapTransform)
    p.setRenderHint(QPainter.TextAntialiasing)
    rect = QRectF(2, 2, w, h)
    if border:
        path = QPainterPath()
        path.addRoundedRect(rect, 6 * scale, 6 * scale)
        fill = QColor(col)
        fill.setAlpha(14)
        p.fillPath(path, fill)
        p.setPen(QPen(col, 1.8 * scale))
        p.drawPath(path)
    x = rect.left() + pad
    y = rect.top() + pad
    if logo_w:
        p.drawImage(QRectF(x, y + (head_h - logo_h) / 2, logo_w, logo_h), logo)
        x += logo_w + gap
    ty = y + (head_h - text_h) / 2
    p.setPen(col)
    if title:
        p.setFont(title_font)
        p.drawText(QRectF(x, ty, text_w + 2, fm.height()), Qt.AlignLeft | Qt.AlignVCenter, title)
        ty += fm.height()
    p.setFont(line_font)
    for ln in lines:
        p.drawText(QRectF(x, ty, text_w + 2, lm.height()), Qt.AlignLeft | Qt.AlignVCenter, ln)
        ty += lm.height() + 1 * scale
    if sig_h:
        p.drawImage(QRectF(rect.left() + (w - sig_w) / 2, y + head_h + 4 * scale, sig_w, sig_h), sig)
    p.end()
    return image_to_png(img), img.width() / scale * 0.75, img.height() / scale * 0.75


def expand_fields(text: str, author: str = "") -> str:
    """Sustituye {fecha}, {hora} y {nombre} en las líneas del sello."""
    now = _dt.datetime.now()
    return (text.replace("{fecha}", now.strftime("%d/%m/%Y")).replace("{hora}", now.strftime("%H:%M"))
            .replace("{nombre}", author))


def logo_stamps() -> list[dict]:
    """Plantillas de sello guardadas por el usuario."""
    import json
    from .settings import settings
    try:
        data = json.loads(settings().get("stamps/templates", "[]", str) or "[]")
    except ValueError:
        data = []
    return [d for d in data if isinstance(d, dict) and d.get("name")]


def save_logo_stamps(items: list[dict]):
    import json
    from .settings import settings
    settings().set("stamps/templates", json.dumps(items, ensure_ascii=False))


def render_template(t: dict, author: str = "", scale: float = 4.0):
    import os
    logo = t.get("logo") or None
    if logo and not os.path.isfile(logo):
        logo = None
    sig = t.get("signature") or None
    if sig and not os.path.isfile(sig):
        sig = None
    lines = [expand_fields(ln, author) for ln in t.get("lines", [])]
    return render_logo_stamp(expand_fields(t.get("title", ""), author), lines, t.get("color", "#383089"),
                             logo, sig, bool(t.get("border", True)), scale)
