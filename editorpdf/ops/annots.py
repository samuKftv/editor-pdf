"""Operaciones con anotaciones (comentarios, formas, dibujo, sellos)."""
from __future__ import annotations

import datetime as _dt

import pymupdf as fitz

A = fitz  # alias corto para constantes

# Tipos que se pueden mover/redimensionar libremente
RECT_TYPES = {fitz.PDF_ANNOT_SQUARE, fitz.PDF_ANNOT_CIRCLE, fitz.PDF_ANNOT_FREE_TEXT,
              fitz.PDF_ANNOT_STAMP, fitz.PDF_ANNOT_TEXT, fitz.PDF_ANNOT_FILE_ATTACHMENT,
              fitz.PDF_ANNOT_CARET}
VERTEX_TYPES = {fitz.PDF_ANNOT_INK, fitz.PDF_ANNOT_LINE, fitz.PDF_ANNOT_POLYGON, fitz.PDF_ANNOT_POLY_LINE}
MARKUP_TYPES = {fitz.PDF_ANNOT_HIGHLIGHT, fitz.PDF_ANNOT_UNDERLINE, fitz.PDF_ANNOT_STRIKE_OUT,
                fitz.PDF_ANNOT_SQUIGGLY}

TYPE_NAMES = {
    fitz.PDF_ANNOT_TEXT: "Nota",
    fitz.PDF_ANNOT_FREE_TEXT: "Cuadro de texto",
    fitz.PDF_ANNOT_LINE: "Línea",
    fitz.PDF_ANNOT_SQUARE: "Rectángulo",
    fitz.PDF_ANNOT_CIRCLE: "Elipse",
    fitz.PDF_ANNOT_POLYGON: "Polígono",
    fitz.PDF_ANNOT_POLY_LINE: "Polilínea",
    fitz.PDF_ANNOT_HIGHLIGHT: "Resaltado",
    fitz.PDF_ANNOT_UNDERLINE: "Subrayado",
    fitz.PDF_ANNOT_SQUIGGLY: "Subrayado ondulado",
    fitz.PDF_ANNOT_STRIKE_OUT: "Tachado",
    fitz.PDF_ANNOT_STAMP: "Sello",
    fitz.PDF_ANNOT_CARET: "Inserción",
    fitz.PDF_ANNOT_INK: "Dibujo",
    fitz.PDF_ANNOT_FILE_ATTACHMENT: "Archivo adjunto",
    fitz.PDF_ANNOT_REDACT: "Redacción",
}


def type_name(annot) -> str:
    return TYPE_NAMES.get(annot.type[0], annot.type[1])


def now_pdf() -> str:
    return fitz.get_pdf_now()


def _finish(annot, author: str | None, content: str | None = None, subject: str | None = None):
    info = {}
    if author:
        info["title"] = author
    if content is not None:
        info["content"] = content
    if subject:
        info["subject"] = subject
    info["modDate"] = now_pdf()
    try:
        annot.set_info(**info)
    except Exception:  # noqa: BLE001
        pass
    annot.update()
    return annot


def find_annot(page: fitz.Page, xref: int):
    for a in page.annots() or []:
        if a.xref == xref:
            return a
    return None


# ---------------------------------------------------------------- creación
def add_markup(page, kind: int, quads, color, opacity: float = 1.0, author: str = ""):
    if kind == fitz.PDF_ANNOT_HIGHLIGHT:
        annot = page.add_highlight_annot(quads=quads)
    elif kind == fitz.PDF_ANNOT_UNDERLINE:
        annot = page.add_underline_annot(quads=quads)
    elif kind == fitz.PDF_ANNOT_STRIKE_OUT:
        annot = page.add_strikeout_annot(quads=quads)
    else:
        annot = page.add_squiggly_annot(quads=quads)
    annot.set_colors(stroke=color)
    annot.set_opacity(opacity)
    return _finish(annot, author)


def add_note(page, point, text: str, color=(1.0, 0.85, 0.2), author: str = "", icon: str = "Comment"):
    annot = page.add_text_annot(point, text, icon=icon)
    annot.set_colors(stroke=color)
    return _finish(annot, author, content=text)


def add_freetext(page, rect, text: str, fontsize: float = 12, fontname: str = "helv",
                 text_color=(0, 0, 0), fill_color=None, border_width: float = 0,
                 opacity: float = 1.0, align: int = 0, author: str = ""):
    annot = page.add_freetext_annot(
        rect, text, fontsize=fontsize, fontname=fontname, text_color=text_color,
        fill_color=fill_color, border_width=border_width, align=align, opacity=opacity,
        rotate=page.rotation,
    )
    return _finish(annot, author, content=text)


def add_shape(page, kind: str, geom, stroke=(1, 0, 0), fill=None, width: float = 2.0,
              opacity: float = 1.0, dashed: bool = False, author: str = ""):
    """kind: rect | ellipse | line | arrow | polygon | polyline"""
    if kind == "rect":
        annot = page.add_rect_annot(geom)
    elif kind == "ellipse":
        annot = page.add_circle_annot(geom)
    elif kind in ("line", "arrow"):
        annot = page.add_line_annot(geom[0], geom[1])
        if kind == "arrow":
            annot.set_line_ends(fitz.PDF_ANNOT_LE_NONE, fitz.PDF_ANNOT_LE_OPEN_ARROW)
    elif kind == "polygon":
        annot = page.add_polygon_annot(geom)
    else:
        annot = page.add_polyline_annot(geom)
    annot.set_border(width=width, dashes=[3, 3] if dashed else None)
    if kind in ("rect", "ellipse", "polygon") and fill is not None:
        annot.set_colors(stroke=stroke, fill=fill)
    else:
        annot.set_colors(stroke=stroke)
    annot.set_opacity(opacity)
    return _finish(annot, author)


def add_ink(page, strokes, color=(0, 0, 1), width: float = 2.0, opacity: float = 1.0, author: str = ""):
    annot = page.add_ink_annot(strokes)
    annot.set_border(width=width)
    annot.set_colors(stroke=color)
    annot.set_opacity(opacity)
    return _finish(annot, author)


def add_image_stamp(page, rect, png_bytes: bytes, author: str = "", content: str = "Sello"):
    annot = page.add_stamp_annot(rect, stamp=png_bytes)
    return _finish(annot, author, content=content)


# ---------------------------------------------------------------- propiedades
def annot_props(annot) -> dict:
    colors = annot.colors or {}
    border = annot.border or {}
    info = annot.info or {}
    t = annot.type[0]
    props = {
        "type": t,
        "type_name": type_name(annot),
        "stroke": tuple(colors.get("stroke") or ()) or None,
        "fill": tuple(colors.get("fill") or ()) or None,
        "width": float(border.get("width") or 0) if border.get("width", -1) not in (None, -1) else 1.0,
        "dashed": bool(border.get("dashes")),
        "opacity": float(annot.opacity) if annot.opacity not in (None, -1) else 1.0,
        "content": info.get("content", ""),
        "author": info.get("title", ""),
        "date": info.get("modDate") or info.get("creationDate") or "",
    }
    if t == fitz.PDF_ANNOT_FREE_TEXT:
        props["fontsize"] = _freetext_fontsize(annot)
        props["text_color"] = _freetext_color(annot)
    return props


def _freetext_fontsize(annot) -> float:
    try:
        doc = annot.get_parent().parent
        typ, da = doc.xref_get_key(annot.xref, "DA")
        if typ == "string":
            parts = da.split()
            for i, tok in enumerate(parts):
                if tok == "Tf" and i >= 1:
                    return float(parts[i - 1])
    except Exception:  # noqa: BLE001
        pass
    return 12.0


def _freetext_color(annot):
    try:
        doc = annot.get_parent().parent
        typ, da = doc.xref_get_key(annot.xref, "DA")
        if typ == "string":
            parts = da.split()
            for i, tok in enumerate(parts):
                if tok == "rg" and i >= 3:
                    return tuple(float(x) for x in parts[i - 3:i])
                if tok == "g" and i >= 1:
                    v = float(parts[i - 1])
                    return (v, v, v)
    except Exception:  # noqa: BLE001
        pass
    return (0.0, 0.0, 0.0)


def _freetext_fontname(annot) -> str:
    try:
        doc = annot.get_parent().parent
        typ, da = doc.xref_get_key(annot.xref, "DA")
        if typ == "string":
            for tok in da.split():
                if tok.startswith("/"):
                    name = tok[1:]
                    low = name.lower()
                    if low.startswith(("ti", "times")):
                        return "tiro"
                    if low.startswith(("co", "cour")):
                        return "cour"
                    return "helv"
    except Exception:  # noqa: BLE001
        pass
    return "helv"


def set_props(page, xref: int, **props):
    """Cambia color, relleno, grosor, opacidad, texto… de una anotación existente."""
    annot = find_annot(page, xref)
    if annot is None:
        return None
    t = annot.type[0]
    if t == fitz.PDF_ANNOT_FREE_TEXT and any(k in props for k in ("fontsize", "text_color", "content", "fill")):
        return _recreate_freetext(page, annot, props)
    if "stroke" in props or "fill" in props:
        cur = annot.colors or {}
        stroke = props.get("stroke", cur.get("stroke"))
        fill = props.get("fill", cur.get("fill"))
        kwargs = {}
        if stroke is not None:
            kwargs["stroke"] = stroke
        if t in (fitz.PDF_ANNOT_SQUARE, fitz.PDF_ANNOT_CIRCLE, fitz.PDF_ANNOT_POLYGON, fitz.PDF_ANNOT_LINE):
            kwargs["fill"] = fill if fill else []
        annot.set_colors(**kwargs)
    if "width" in props or "dashed" in props:
        border = annot.border or {}
        width = props.get("width", border.get("width", 1))
        dashed = props.get("dashed", bool(border.get("dashes")))
        annot.set_border(width=width, dashes=[3, 3] if dashed else [])
    if "opacity" in props:
        annot.set_opacity(props["opacity"])
    if "content" in props:
        annot.set_info(content=props["content"])
    annot.set_info(modDate=now_pdf())
    annot.update()
    return annot


def _recreate_freetext(page, annot, props):
    cur = annot_props(annot)
    rect = annot.rect
    text = props.get("content", cur["content"])
    fontsize = props.get("fontsize", cur.get("fontsize", 12))
    text_color = props.get("text_color", cur.get("text_color", (0, 0, 0)))
    fill = props.get("fill", cur.get("fill"))
    width = props.get("width", cur.get("width", 0))
    opacity = props.get("opacity", cur.get("opacity", 1))
    fontname = props.get("fontname", _freetext_fontname(annot))
    author = cur.get("author", "")
    page.delete_annot(annot)
    return add_freetext(page, rect, text, fontsize=fontsize, fontname=fontname, text_color=text_color,
                        fill_color=fill or None, border_width=width or 0, opacity=opacity, author=author)


# ---------------------------------------------------------------- mover / redimensionar
def can_transform(annot) -> bool:
    return annot.type[0] in RECT_TYPES or annot.type[0] in VERTEX_TYPES


def visual_rect(annot) -> fitz.Rect:
    return fitz.Rect(annot.rect)


def transform_annot(page, xref: int, new_rect: fitz.Rect):
    """Lleva la anotación de su rectángulo visual actual a ``new_rect`` (coordenadas sin rotar)."""
    annot = find_annot(page, xref)
    if annot is None:
        return None
    old = fitz.Rect(annot.rect)
    new_rect = fitz.Rect(new_rect)
    if old.is_empty or new_rect.is_empty:
        return annot
    t = annot.type[0]
    m = fitz.Matrix(new_rect.width / old.width if old.width else 1, new_rect.height / old.height if old.height else 1)
    m = fitz.Matrix(1, 0, 0, 1, -old.x0, -old.y0) * m * fitz.Matrix(1, 0, 0, 1, new_rect.x0, new_rect.y0)
    if t in RECT_TYPES:
        if t in (fitz.PDF_ANNOT_TEXT, fitz.PDF_ANNOT_FILE_ATTACHMENT):
            # los iconos no se escalan: solo se desplazan
            d = new_rect.tl - old.tl
            annot.set_rect(fitz.Rect(old.x0 + d.x, old.y0 + d.y, old.x1 + d.x, old.y1 + d.y))
        else:
            inner = old + annot.rect_delta if annot.rect_delta else fitz.Rect(old)
            inner = fitz.Rect(inner.tl * m, inner.br * m)
            inner.normalize()
            annot.set_rect(inner)
        annot.update()
        return annot
    if t in VERTEX_TYPES:
        return _recreate_vertices(page, annot, m)
    return annot


def _copy_common(src_props: dict, dst, info: dict):
    try:
        if src_props.get("stroke") is not None or src_props.get("fill") is not None:
            kwargs = {}
            if src_props.get("stroke") is not None:
                kwargs["stroke"] = src_props["stroke"]
            if src_props.get("fill") is not None:
                kwargs["fill"] = src_props["fill"]
            dst.set_colors(**kwargs)
        dst.set_border(width=src_props.get("width", 1), dashes=[3, 3] if src_props.get("dashed") else None)
        dst.set_opacity(src_props.get("opacity", 1))
        clean = {k: v for k, v in info.items() if k in ("title", "content", "subject", "creationDate") and v}
        clean["modDate"] = now_pdf()
        dst.set_info(**clean)
    except Exception:  # noqa: BLE001
        pass


def _recreate_vertices(page, annot, m: fitz.Matrix):
    t = annot.type[0]
    props = annot_props(annot)
    info = dict(annot.info or {})
    verts = annot.vertices or []
    line_ends = annot.line_ends
    page.delete_annot(annot)
    if t == fitz.PDF_ANNOT_INK:
        strokes = [[tuple(fitz.Point(p) * m) for p in s] for s in verts]
        new = page.add_ink_annot(strokes)
    elif t == fitz.PDF_ANNOT_LINE:
        p1, p2 = (fitz.Point(verts[0]) * m, fitz.Point(verts[1]) * m)
        new = page.add_line_annot(p1, p2)
        if line_ends:
            new.set_line_ends(*line_ends)
    elif t == fitz.PDF_ANNOT_POLYGON:
        new = page.add_polygon_annot([fitz.Point(p) * m for p in verts])
    else:
        new = page.add_polyline_annot([fitz.Point(p) * m for p in verts])
        if line_ends:
            new.set_line_ends(*line_ends)
    _copy_common(props, new, info)
    new.update()
    return new


def delete_annot(page, xref: int) -> bool:
    annot = find_annot(page, xref)
    if annot is None:
        return False
    page.delete_annot(annot)
    return True


def annot_at(page, pt: fitz.Point, tolerance: float = 3.0):
    """Anotación (no widget) bajo el punto; la de arriba primero."""
    best = None
    for a in page.annots() or []:
        if a.type[0] in (fitz.PDF_ANNOT_POPUP, fitz.PDF_ANNOT_LINK, fitz.PDF_ANNOT_WIDGET):
            continue
        r = fitz.Rect(a.rect)
        r = fitz.Rect(r.x0 - tolerance, r.y0 - tolerance, r.x1 + tolerance, r.y1 + tolerance)
        if r.contains(pt):
            if a.type[0] in MARKUP_TYPES:
                vs = a.vertices or []
                hit = False
                for i in range(0, len(vs) - 3, 4):
                    q = fitz.Quad(vs[i], vs[i + 1], vs[i + 2], vs[i + 3]).rect
                    if fitz.Rect(q.x0 - 1, q.y0 - 1, q.x1 + 1, q.y1 + 1).contains(pt):
                        hit = True
                        break
                if not hit and vs:
                    continue
            best = a  # el último dibujado está encima
    return best


def list_annotations(doc) -> list[dict]:
    """Para el panel de comentarios."""
    out = []
    for pno in range(doc.page_count):
        page = doc.load_page(pno)
        for a in page.annots() or []:
            if a.type[0] in (fitz.PDF_ANNOT_POPUP, fitz.PDF_ANNOT_LINK, fitz.PDF_ANNOT_WIDGET):
                continue
            info = a.info or {}
            text = info.get("content", "") or ""
            if a.type[0] in MARKUP_TYPES and not text:
                try:
                    text = page.get_textbox(a.rect).strip()
                except Exception:  # noqa: BLE001
                    text = ""
            out.append({
                "page": pno,
                "xref": a.xref,
                "type": a.type[0],
                "type_name": type_name(a),
                "author": info.get("title", ""),
                "date": format_pdf_date(info.get("modDate") or info.get("creationDate") or ""),
                "content": text,
                "rect": fitz.Rect(a.rect),
                "color": tuple((a.colors or {}).get("stroke") or (0.5, 0.5, 0.5)),
            })
    return out


def format_pdf_date(s: str) -> str:
    if not s:
        return ""
    s = s.strip()
    if s.startswith("D:"):
        s = s[2:]
    try:
        d = _dt.datetime.strptime(s[:14], "%Y%m%d%H%M%S")
        return d.strftime("%d/%m/%Y %H:%M")
    except ValueError:
        try:
            d = _dt.datetime.strptime(s[:8], "%Y%m%d")
            return d.strftime("%d/%m/%Y")
        except ValueError:
            return s


def flatten(doc, annots: bool = True, widgets: bool = True):
    """Convierte anotaciones y/o campos en contenido fijo de la página."""
    doc.bake(annots=annots, widgets=widgets)


# ---------------------------------------------------------------- referencias
def _keeps_page(fn):
    """PyMuPDF guarda solo una referencia débil a la página desde cada anotación: si la página
    se creó al vuelo (``doc.load_page(i)``) la anotación devuelta quedaría inservible. Esta envoltura
    mantiene viva la página mientras exista el objeto devuelto."""
    import functools

    @functools.wraps(fn)
    def wrapper(page, *args, **kwargs):
        res = fn(page, *args, **kwargs)
        if res is not None and not isinstance(res, (bool, int, float, str, list, dict, tuple)):
            try:
                res._editorpdf_page = page
            except Exception:  # noqa: BLE001
                pass
        return res
    return wrapper


for _name in ("find_annot", "add_markup", "add_note", "add_freetext", "add_shape", "add_ink", "add_image_stamp",
              "set_props", "_recreate_freetext", "transform_annot", "_recreate_vertices", "annot_at"):
    globals()[_name] = _keeps_page(globals()[_name])
del _name
