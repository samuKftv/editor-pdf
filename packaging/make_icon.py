"""Genera resources/icons/app.ico, app.icns (Mac) y app.png (ejecutar con: python packaging/make_icon.py)."""
import os
import struct
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QPointF, QRectF, Qt
from PySide6.QtGui import QBrush, QColor, QFont, QGuiApplication, QImage, QLinearGradient, QPainter, QPainterPath, QPen

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "..", "resources", "icons")


def render(size: int) -> QImage:
    img = QImage(size, size, QImage.Format_ARGB32)
    img.fill(Qt.transparent)
    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing)
    p.setRenderHint(QPainter.TextAntialiasing)
    s = size / 256.0
    # fondo
    bg = QRectF(8 * s, 8 * s, 240 * s, 240 * s)
    g = QLinearGradient(bg.topLeft(), bg.bottomRight())
    g.setColorAt(0, QColor("#4a41a8"))   # índigo corporativo (#383089) en degradado
    g.setColorAt(1, QColor("#2a2470"))
    p.setPen(Qt.NoPen)
    p.setBrush(QBrush(g))
    p.drawRoundedRect(bg, 52 * s, 52 * s)
    # hoja con esquina doblada
    x0, y0, x1, y1, f = 62 * s, 38 * s, 194 * s, 218 * s, 40 * s
    sheet = QPainterPath()
    sheet.moveTo(x0 + 10 * s, y0)
    sheet.lineTo(x1 - f, y0)
    sheet.lineTo(x1, y0 + f)
    sheet.lineTo(x1, y1 - 10 * s)
    sheet.quadTo(x1, y1, x1 - 10 * s, y1)
    sheet.lineTo(x0 + 10 * s, y1)
    sheet.quadTo(x0, y1, x0, y1 - 10 * s)
    sheet.lineTo(x0, y0 + 10 * s)
    sheet.quadTo(x0, y0, x0 + 10 * s, y0)
    p.setBrush(QColor("#ffffff"))
    p.drawPath(sheet)
    fold = QPainterPath()
    fold.moveTo(x1 - f, y0)
    fold.lineTo(x1 - f, y0 + f - 8 * s)
    fold.quadTo(x1 - f, y0 + f, x1 - f + 8 * s, y0 + f)
    fold.lineTo(x1, y0 + f)
    fold.closeSubpath()
    p.setBrush(QColor("#d8d5ef"))
    p.drawPath(fold)
    # texto PDF
    if size >= 32:
        font = QFont("DejaVu Sans" if sys.platform != "win32" else "Segoe UI", 1)
        font.setBold(True)
        font.setPixelSize(int(50 * s))
        p.setFont(font)
        p.setPen(QColor("#383089"))
        p.drawText(QRectF(x0, 78 * s, x1 - x0, 60 * s), Qt.AlignCenter, "PDF")
    else:
        p.setBrush(QColor("#383089"))
        p.setPen(Qt.NoPen)
        for i, w in enumerate((0.75, 0.55, 0.65)):
            p.drawRoundedRect(QRectF(x0 + 18 * s, (100 + i * 34) * s, (x1 - x0 - 36 * s) * w, 16 * s), 6 * s, 6 * s)
    if size >= 48:
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#59bdb3"))         # turquesa corporativo
        for i, w in enumerate((0.78, 0.62, 0.4)):
            p.drawRoundedRect(QRectF(x0 + 20 * s, (150 + i * 20) * s, (x1 - x0 - 40 * s) * w, 9 * s), 4 * s, 4 * s)
    # lápiz
    if size >= 24:
        p.save()
        p.translate(QPointF(150 * s, 196 * s))
        p.rotate(-45)
        p.setPen(QPen(QColor("#ffffff"), max(1.0, 6 * s)))
        p.setBrush(QColor("#c80e81"))         # magenta corporativo
        body = QRectF(-10 * s, -56 * s, 20 * s, 64 * s)
        p.drawRoundedRect(body, 4 * s, 4 * s)
        tip = QPainterPath()
        tip.moveTo(-10 * s, 8 * s)
        tip.lineTo(10 * s, 8 * s)
        tip.lineTo(0, 28 * s)
        tip.closeSubpath()
        p.setBrush(QColor("#ffd27a"))
        p.drawPath(tip)
        p.restore()
    p.end()
    return img


def png_bytes(img: QImage) -> bytes:
    ba = QByteArray()
    buf = QBuffer(ba)
    buf.open(QIODevice.WriteOnly)
    img.save(buf, "PNG")
    return bytes(ba)


def write_icns(path: str):
    """Icono de macOS (.icns) con imágenes PNG, de 16 a 1024 px."""
    types = [(b"icp4", 16), (b"icp5", 32), (b"icp6", 64), (b"ic07", 128), (b"ic08", 256), (b"ic09", 512),
             (b"ic10", 1024), (b"ic11", 32), (b"ic12", 64), (b"ic13", 256), (b"ic14", 512)]
    cache: dict[int, bytes] = {}
    body = b""
    for ostype, sz in types:
        if sz not in cache:
            # en macOS el dibujo ocupa ~80 % del lienzo (cuadrícula de iconos de Apple)
            img = QImage(sz, sz, QImage.Format_ARGB32)
            img.fill(Qt.transparent)
            inner = max(1, round(sz * 0.86))
            p = QPainter(img)
            p.setRenderHint(QPainter.SmoothPixmapTransform)
            off = (sz - inner) // 2
            p.drawImage(QRectF(off, off, inner, inner), render(max(inner, 64)))
            p.end()
            cache[sz] = png_bytes(img)
        body += ostype + struct.pack(">I", 8 + len(cache[sz])) + cache[sz]
    with open(path, "wb") as fh:
        fh.write(b"icns" + struct.pack(">I", 8 + len(body)) + body)


def main():
    QGuiApplication(sys.argv)
    os.makedirs(OUT, exist_ok=True)
    sizes = [16, 20, 24, 32, 40, 48, 64, 128, 256]
    pngs = [png_bytes(render(sz)) for sz in sizes]
    # ICO con imágenes PNG (admitido desde Windows Vista)
    header = struct.pack("<HHH", 0, 1, len(sizes))
    offset = 6 + 16 * len(sizes)
    entries = b""
    for sz, data in zip(sizes, pngs):
        entries += struct.pack("<BBBBHHII", sz % 256, sz % 256, 0, 0, 1, 32, len(data), offset)
        offset += len(data)
    with open(os.path.join(OUT, "app.ico"), "wb") as fh:
        fh.write(header + entries + b"".join(pngs))
    render(256).save(os.path.join(OUT, "app.png"))
    write_icns(os.path.join(OUT, "app.icns"))
    render(512).save(os.path.join(HERE, "..", "docs", "icono.png")) if os.path.isdir(os.path.join(HERE, "..", "docs")) else None
    print("Iconos generados en", os.path.abspath(OUT))


if __name__ == "__main__":
    main()
