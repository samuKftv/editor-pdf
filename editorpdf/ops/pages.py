"""Operaciones de páginas: insertar, eliminar, rotar, mover, extraer, dividir, combinar, recortar…"""
from __future__ import annotations

import os
import re

import pymupdf as fitz

PAGE_SIZES = {
    "A4": (595.28, 841.89),
    "A3": (841.89, 1190.55),
    "A5": (419.53, 595.28),
    "Carta": (612.0, 792.0),
    "Legal": (612.0, 1008.0),
}


def parse_ranges(text: str, page_count: int) -> list[int]:
    """'1-3, 5, 8-' -> índices base 0. Lanza ValueError si el texto no es válido."""
    text = (text or "").strip()
    if not text:
        raise ValueError("Indica las páginas, por ejemplo: 1-3, 5, 8-10")
    pages: list[int] = []
    for part in re.split(r"[,;]", text):
        part = part.strip()
        if not part:
            continue
        m = re.fullmatch(r"(\d*)\s*-\s*(\d*)", part)
        if m:
            a = int(m.group(1)) if m.group(1) else 1
            b = int(m.group(2)) if m.group(2) else page_count
        elif part.isdigit():
            a = b = int(part)
        else:
            raise ValueError(f"Rango no válido: «{part}»")
        if a < 1 or b > page_count or a > b:
            raise ValueError(f"El rango «{part}» está fuera del documento (1-{page_count}).")
        pages.extend(range(a - 1, b))
    if not pages:
        raise ValueError("No se ha indicado ninguna página.")
    return pages


def format_ranges(indexes: list[int]) -> str:
    idx = sorted(set(indexes))
    out = []
    i = 0
    while i < len(idx):
        j = i
        while j + 1 < len(idx) and idx[j + 1] == idx[j] + 1:
            j += 1
        out.append(f"{idx[i] + 1}" if i == j else f"{idx[i] + 1}-{idx[j] + 1}")
        i = j + 1
    return ", ".join(out)


def rotate_pages(doc, indexes, delta: int):
    for i in indexes:
        page = doc.load_page(i)
        page.set_rotation((page.rotation + delta) % 360)


def delete_pages(doc, indexes):
    if len(set(indexes)) >= doc.page_count:
        raise ValueError("No se pueden eliminar todas las páginas del documento.")
    doc.delete_pages(sorted(set(indexes)))


def insert_blank(doc, at: int, width: float | None = None, height: float | None = None, count: int = 1):
    if width is None or height is None:
        ref = doc.load_page(min(max(at - 1, 0), doc.page_count - 1)) if doc.page_count else None
        width, height = (ref.rect.width, ref.rect.height) if ref else PAGE_SIZES["A4"]
    for k in range(count):
        doc.new_page(pno=at + k, width=width, height=height)


def insert_from_file(doc, path: str, at: int, password: str | None = None, pages: list[int] | None = None) -> int:
    ext = os.path.splitext(path)[1].lower()
    src = fitz.open(path)
    try:
        if src.needs_pass and not src.authenticate(password or ""):
            raise PermissionError("El archivo está protegido con contraseña.")
        if not src.is_pdf:
            pdfbytes = src.convert_to_pdf()
            src.close()
            src = fitz.open("pdf", pdfbytes)
        if ext in (".png", ".jpg", ".jpeg", ".bmp", ".tif", ".tiff", ".gif", ".webp"):
            pass
        n_before = doc.page_count
        if pages:
            tmp = fitz.open()
            for p in pages:
                tmp.insert_pdf(src, from_page=p, to_page=p)
            doc.insert_pdf(tmp, start_at=at)
            tmp.close()
        else:
            doc.insert_pdf(src, start_at=at)
        return doc.page_count - n_before
    finally:
        src.close()


def duplicate_pages(doc, indexes):
    idx = sorted(set(indexes))
    insert_at = idx[-1] + 1
    for k, i in enumerate(idx):
        doc.fullcopy_page(i + 0, insert_at + k) if hasattr(doc, "fullcopy_page") else doc.copy_page(i, insert_at + k)


def move_pages(doc, indexes: list[int], target: int) -> list[int]:
    """Mueve las páginas ``indexes`` para que queden antes de la posición ``target``. Devuelve sus nuevos índices."""
    idx = sorted(set(indexes))
    order = list(range(doc.page_count))
    moving = [order[i] for i in idx]
    rest = [p for p in order if p not in idx]
    insert_pos = target - sum(1 for i in idx if i < target)
    insert_pos = max(0, min(insert_pos, len(rest)))
    new_order = rest[:insert_pos] + moving + rest[insert_pos:]
    if new_order != order:
        doc.select(new_order)
    return list(range(insert_pos, insert_pos + len(moving)))


def extract_pages(doc, indexes) -> bytes:
    out = fitz.open()
    for i in sorted(set(indexes)):
        out.insert_pdf(doc, from_page=i, to_page=i)
    data = out.tobytes(garbage=3, deflate=True)
    out.close()
    return data


def split_document(doc, mode: str, value, out_dir: str, base_name: str) -> list[str]:
    """mode: 'every' (cada N páginas), 'ranges' (lista de listas de índices), 'size' no soportado."""
    groups: list[list[int]] = []
    n = doc.page_count
    if mode == "every":
        step = max(1, int(value))
        groups = [list(range(i, min(i + step, n))) for i in range(0, n, step)]
    elif mode == "ranges":
        groups = value
    elif mode == "bookmarks":
        toc = [t for t in doc.get_toc(simple=True) if t[0] == 1]
        starts = sorted({max(0, t[2] - 1) for t in toc if t[2] > 0})
        if not starts or starts[0] != 0:
            starts = [0] + starts
        for k, s in enumerate(starts):
            e = starts[k + 1] if k + 1 < len(starts) else n
            if e > s:
                groups.append(list(range(s, e)))
    paths = []
    width = len(str(len(groups)))
    for k, g in enumerate(groups, 1):
        if not g:
            continue
        data = extract_pages(doc, g)
        path = os.path.join(out_dir, f"{base_name}_{str(k).zfill(width)}.pdf")
        with open(path, "wb") as fh:
            fh.write(data)
        paths.append(path)
    return paths


def merge_files(paths: list[str], passwords: dict | None = None) -> bytes:
    out = fitz.open()
    toc = []
    for path in paths:
        src = fitz.open(path)
        if src.needs_pass and not src.authenticate((passwords or {}).get(path, "")):
            src.close()
            raise PermissionError(f"«{os.path.basename(path)}» está protegido con contraseña.")
        if not src.is_pdf:
            b = src.convert_to_pdf()
            src.close()
            src = fitz.open("pdf", b)
        start = out.page_count
        toc.append([1, os.path.splitext(os.path.basename(path))[0], start + 1])
        out.insert_pdf(src)
        src.close()
    if len(paths) > 1:
        try:
            out.set_toc(toc)
        except Exception:  # noqa: BLE001
            pass
    data = out.tobytes(garbage=3, deflate=True)
    out.close()
    return data


def images_to_pdf(paths: list[str], page_size: str = "imagen", margin: float = 0.0,
                  landscape_auto: bool = True) -> bytes:
    out = fitz.open()
    for path in paths:
        img = fitz.open(path)
        r = img[0].rect
        img.close()
        if page_size in PAGE_SIZES:
            w, h = PAGE_SIZES[page_size]
            if landscape_auto and r.width > r.height:
                w, h = h, w
        else:
            w, h = r.width + 2 * margin, r.height + 2 * margin
        page = out.new_page(width=w, height=h)
        target = fitz.Rect(margin, margin, w - margin, h - margin)
        page.insert_image(target, filename=path, keep_proportion=True)
    data = out.tobytes(garbage=3, deflate=True)
    out.close()
    return data


def crop_pages(doc, indexes, rect_unrotated: fitz.Rect):
    for i in indexes:
        page = doc.load_page(i)
        mb = page.mediabox
        r = fitz.Rect(rect_unrotated) & page.cropbox
        if r.is_empty or r.width < 10 or r.height < 10:
            continue
        # cropbox en coordenadas de la página (origen arriba-izquierda de la mediabox)
        page.set_cropbox(r if mb.contains(r) else r & mb)


def reset_crop(doc, indexes):
    for i in indexes:
        page = doc.load_page(i)
        page.set_cropbox(page.mediabox)


def add_page_numbers(doc, indexes, fmt: str = "Página {n} de {total}", position: str = "bottom-center",
                     fontsize: float = 10, color=(0.2, 0.2, 0.2), start: int = 1, margin: float = 28):
    total = len(indexes)
    for k, i in enumerate(sorted(indexes)):
        page = doc.load_page(i)
        rot = page.rotation
        if rot:
            page.set_rotation(0)
        w, h = page.rect.width, page.rect.height
        text = fmt.replace("{n}", str(start + k)).replace("{total}", str(start + total - 1))
        tw = fitz.get_text_length(text, fontname="helv", fontsize=fontsize)
        vert, horiz = position.split("-")
        y = margin if vert == "top" else h - margin + fontsize * 0.3
        if vert == "top":
            y = margin + fontsize * 0.7
        if horiz == "left":
            x = margin
        elif horiz == "right":
            x = w - margin - tw
        else:
            x = (w - tw) / 2
        page.insert_text((x, y), text, fontsize=fontsize, fontname="helv", color=color)
        if rot:
            page.set_rotation(rot)


def add_watermark(doc, indexes, text: str, fontsize: float = 60, color=(0.75, 0.1, 0.1),
                  opacity: float = 0.18, angle: float = 45, image_path: str | None = None, scale: float = 0.5):
    for i in indexes:
        page = doc.load_page(i)
        rot = page.rotation
        if rot:
            page.set_rotation(0)
        r = page.rect
        if image_path:
            w = r.width * scale
            img = fitz.open(image_path)
            ir = img[0].rect
            img.close()
            hgt = w * ir.height / max(ir.width, 1)
            target = fitz.Rect((r.width - w) / 2, (r.height - hgt) / 2, (r.width + w) / 2, (r.height + hgt) / 2)
            # opacidad vía pixmap con alfa
            pix = fitz.Pixmap(image_path)
            if pix.alpha == 0:
                pix = fitz.Pixmap(pix, 1)
            pix.set_alpha(bytes([int(255 * opacity)]) * (pix.width * pix.height))
            page.insert_image(target, pixmap=pix, overlay=True)
        else:
            font = fitz.Font("hebo")
            tw = font.text_length(text, fontsize=fontsize)
            center = fitz.Point(r.width / 2, r.height / 2)
            start = fitz.Point(center.x - tw / 2, center.y + fontsize * 0.35)
            writer = fitz.TextWriter(page.rect, opacity=opacity, color=color)
            writer.append(start, text, font=font, fontsize=fontsize)
            writer.write_text(page, morph=(center, fitz.Matrix(angle)) if angle else None)
        if rot:
            page.set_rotation(rot)
