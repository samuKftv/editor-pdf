"""Comparar dos versiones de un PDF y marcar qué ha cambiado."""
from __future__ import annotations

import difflib

import pymupdf as fitz

PLAIN = fitz.TEXT_PRESERVE_WHITESPACE | fitz.TEXT_MEDIABOX_CLIP | fitz.TEXT_DEHYPHENATE

ADDED = (0.18, 0.75, 0.35)     # verde
CHANGED = (1.0, 0.70, 0.10)    # ámbar
REMOVED = (0.86, 0.15, 0.20)   # rojo
AUTHOR = "Comparación"


def _words(page: fitz.Page) -> list:
    try:
        return page.get_text("words", flags=PLAIN, sort=True)
    except Exception:  # noqa: BLE001
        return []


def _short(words: list[str], limit: int = 300) -> str:
    t = " ".join(words)
    return t if len(t) <= limit else t[: limit - 1] + "…"


def _lines(rects: list[fitz.Rect]) -> list[fitz.Rect]:
    """Une los rectángulos de palabras seguidas de la misma línea (un resaltado por línea)."""
    out: list[fitz.Rect] = []
    for r in rects:
        if out and abs(out[-1].y0 - r.y0) < 2 and abs(out[-1].y1 - r.y1) < 2 and r.x0 >= out[-1].x0 - 1:
            out[-1] |= r
        else:
            out.append(fitz.Rect(r))
    return out


def compare_documents(old: fitz.Document, new: fitz.Document, progress=None) -> tuple[fitz.Document, dict]:
    """Devuelve una copia de `new` con los cambios marcados respecto a `old`, y un resumen.

    - Verde: texto añadido.  Ámbar: texto cambiado (la nota dice cómo era antes).
    - Rojo (nota): texto eliminado.
    """
    out = fitz.open()
    out.insert_pdf(new)
    stats = {"added": 0, "changed": 0, "removed": 0, "pages": [], "old_pages": old.page_count,
             "new_pages": new.page_count}
    for i in range(out.page_count):
        if progress is not None:
            progress(i, out.page_count)
        page = out[i]
        nw = _words(page)
        ow = _words(old[i]) if i < old.page_count else []
        changes = 0
        if i >= old.page_count:
            a = page.add_text_annot(fitz.Point(12, 12), "Esta página no existe en la versión anterior.", icon="Note")
            a.set_colors(stroke=ADDED)
            a.set_info(title=AUTHOR)
            a.update()
            stats["added"] += len(nw)
            stats["pages"].append(i)
            continue
        a_txt = [w[4] for w in ow]
        b_txt = [w[4] for w in nw]
        sm = difflib.SequenceMatcher(None, a_txt, b_txt, autojunk=False)
        for tag, i1, i2, j1, j2 in sm.get_opcodes():
            if tag == "equal":
                continue
            changes += 1
            if tag in ("insert", "replace"):
                rects = _lines([fitz.Rect(w[:4]) for w in nw[j1:j2]])
                if not rects:
                    continue
                annot = page.add_highlight_annot(rects)
                if tag == "insert":
                    annot.set_colors(stroke=ADDED)
                    annot.set_info(title=AUTHOR, content=f"Añadido: {_short(b_txt[j1:j2])}")
                    stats["added"] += j2 - j1
                else:
                    annot.set_colors(stroke=CHANGED)
                    annot.set_info(title=AUTHOR, content=f"Antes: {_short(a_txt[i1:i2])}\n"
                                                         f"Ahora: {_short(b_txt[j1:j2])}")
                    stats["changed"] += j2 - j1
                annot.update()
            else:  # delete
                if j1 < len(nw):
                    r = fitz.Rect(nw[j1][:4])
                    pt = fitz.Point(max(0, r.x0 - 14), r.y0)
                elif nw:
                    r = fitz.Rect(nw[-1][:4])
                    pt = fitz.Point(r.x1 + 2, r.y0)
                else:
                    pt = fitz.Point(20, 20)
                annot = page.add_text_annot(pt, f"Eliminado: {_short(a_txt[i1:i2])}", icon="Comment")
                annot.set_colors(stroke=REMOVED)
                annot.set_info(title=AUTHOR)
                annot.update()
                stats["removed"] += i2 - i1
        if changes:
            stats["pages"].append(i)
    if old.page_count > new.page_count and out.page_count:
        page = out[out.page_count - 1]
        missing = old.page_count - new.page_count
        a = page.add_text_annot(fitz.Point(12, 12), f"La versión anterior tenía {missing} página"
                                f"{'s' if missing != 1 else ''} más al final.", icon="Note")
        a.set_colors(stroke=REMOVED)
        a.set_info(title=AUTHOR)
        a.update()
    return out, stats
