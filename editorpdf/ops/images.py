"""Imágenes del contenido de la página: localizar, mover, redimensionar, sustituir, eliminar, insertar."""
from __future__ import annotations

import re

import pymupdf as fitz


def page_images(page: fitz.Page) -> list[dict]:
    """Imágenes visibles en la página: [{'xref', 'bbox' (Rect sin rotar), 'count'}]."""
    out = []
    try:
        infos = page.get_image_info(xrefs=True)
    except Exception:  # noqa: BLE001
        return out
    counts: dict[int, int] = {}
    for info in infos:
        counts[info.get("xref", 0)] = counts.get(info.get("xref", 0), 0) + 1
    for info in infos:
        xref = info.get("xref", 0)
        bbox = fitz.Rect(info["bbox"])
        if bbox.is_empty or bbox.is_infinite:
            continue
        out.append({"xref": xref, "bbox": bbox, "count": counts.get(xref, 1),
                    "transform": info.get("transform"), "width": info.get("width", 0),
                    "height": info.get("height", 0)})
    return out


def image_at(page: fitz.Page, pt: fitz.Point) -> dict | None:
    best = None
    for im in page_images(page):
        if im["width"] <= 1 and im["height"] <= 1:
            continue  # marcador transparente de una imagen eliminada
        if im["bbox"].contains(pt) and im["xref"]:
            if best is None or im["bbox"].get_area() <= best["bbox"].get_area():
                best = im
    return best


def _image_bytes(doc: fitz.Document, xref: int) -> tuple[bytes, bytes | None]:
    """Bytes de la imagen y, si existe, de su máscara (transparencia)."""
    info = doc.extract_image(xref)
    data = info.get("image")
    smask = info.get("smask", 0)
    mask_bytes = None
    if smask:
        try:
            mask_bytes = fitz.Pixmap(doc, smask).tobytes("png")
        except Exception:  # noqa: BLE001
            mask_bytes = None
    ext = info.get("ext", "")
    if ext in ("jpx", "jbig2", "jb2", "") or data is None:
        pix = fitz.Pixmap(doc, xref)
        if pix.n - pix.alpha >= 4:
            pix = fitz.Pixmap(fitz.csRGB, pix)
        data = pix.tobytes("png")
    return data, mask_bytes


def _near(a: fitz.Rect, b: fitz.Rect, tol: float = 1.0) -> bool:
    return (abs(a.x0 - b.x0) <= tol and abs(a.y0 - b.y0) <= tol and abs(a.x1 - b.x1) <= tol
            and abs(a.y1 - b.y1) <= tol)


def _remove_occurrence(page: fitz.Page, xref: int, bbox: fitz.Rect | None) -> bool:
    """Quita del contenido de la página la orden ``/ImX Do`` que dibuja la imagen situada en ``bbox``
    (solo esa aparición). Devuelve False si no se encuentra (p. ej. la imagen está dentro de un XObject)."""
    if bbox is None:
        return False
    doc = page.parent
    imgs = page.get_images(full=True)
    own = [it[7] for it in imgs if it[9] == 0 and it[0] == xref]
    others = [it[7] for it in imgs if it[9] == 0 and it[0] != xref]
    if not own and not others:
        return False

    def count_at() -> int:
        page._image_info = None  # PyMuPDF guarda en caché esta información
        return sum(1 for i in page.get_image_info() if _near(fitz.Rect(i["bbox"]), bbox))

    before = count_at()
    if before == 0:
        return False
    for names in (own, others):
        if not names:
            continue
        alt = b"|".join(re.escape(n.encode("latin-1")) for n in sorted(set(names), key=len, reverse=True))
        pat = re.compile(rb"/(?:" + alt + rb")\s+Do\b")
        for cx in page.get_contents():
            data = doc.xref_stream(cx) or b""
            for m in pat.finditer(data):
                doc.update_stream(cx, data[:m.start()] + data[m.end():])
                if count_at() < before:
                    return True
                doc.update_stream(cx, data)
    page._image_info = None
    return False


def delete_image(page: fitz.Page, xref: int, bbox: fitz.Rect | None = None):
    if not _remove_occurrence(page, xref, bbox):
        page.delete_image(xref)


def move_image(page: fitz.Page, xref: int, old_bbox: fitz.Rect, new_bbox: fitz.Rect):
    """Coloca la imagen en ``new_bbox`` y elimina la aparición anterior."""
    doc = page.parent
    data, mask = _image_bytes(doc, xref)
    rot = page.rotation
    if rot:
        page.set_rotation(0)
    try:
        delete_image(page, xref, old_bbox)
        page.insert_image(new_bbox, stream=data, mask=mask, keep_proportion=False)
    finally:
        if rot:
            page.set_rotation(rot)


def replace_image(page: fitz.Page, xref: int, filename: str):
    page.replace_image(xref, filename=filename)


def insert_image(page: fitz.Page, rect: fitz.Rect, filename: str | None = None, stream: bytes | None = None,
                 keep_proportion: bool = True):
    rot = page.rotation
    if rot:
        page.set_rotation(0)
    try:
        page.insert_image(rect, filename=filename, stream=stream, keep_proportion=keep_proportion)
    finally:
        if rot:
            page.set_rotation(rot)


def extract_image_file(doc: fitz.Document, xref: int) -> tuple[bytes, str]:
    info = doc.extract_image(xref)
    ext = info.get("ext", "png")
    data = info.get("image")
    if ext in ("jpx", "jbig2", "jb2") or not data:
        pix = fitz.Pixmap(doc, xref)
        if pix.n - pix.alpha >= 4:
            pix = fitz.Pixmap(fitz.csRGB, pix)
        return pix.tobytes("png"), "png"
    return data, ext


def whiteout(page: fitz.Page, rect: fitz.Rect, color=(1, 1, 1)):
    """'Típex': tapa una zona con un rectángulo del color indicado (contenido de la página)."""
    rot = page.rotation
    if rot:
        page.set_rotation(0)
    try:
        page.draw_rect(rect, color=None, fill=color, overlay=True)
    finally:
        if rot:
            page.set_rotation(rot)
