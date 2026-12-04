"""Texto: selección, extracción de párrafos, edición de texto existente e inserción de texto nuevo."""
from __future__ import annotations

import html as _html
from dataclasses import dataclass, field

import pymupdf as fitz

from .fonts import FontChoice, FontResolver, generic_for

# sin TEXT_PRESERVE_LIGATURES: «ﬁ», «ﬂ»… se extraen como «fi», «fl» (al copiar, editar y buscar)
TEXT_FLAGS = fitz.TEXT_PRESERVE_WHITESPACE | fitz.TEXT_MEDIABOX_CLIP
PLAIN_FLAGS = fitz.TEXTFLAGS_TEXT & ~fitz.TEXT_PRESERVE_LIGATURES


# =========================================================================== selección
class PageText:
    """Caracteres de una página con sus rectángulos (coordenadas sin rotar)."""

    def __init__(self, page: fitz.Page):
        self.chars: list[str] = []
        self.rects: list[fitz.Rect] = []
        self.line_of: list[int] = []
        self.lines: list[tuple[fitz.Rect, int]] = []
        self.line_start: list[int] = []
        try:
            rd = page.get_text("rawdict", flags=TEXT_FLAGS)
        except Exception:  # noqa: BLE001
            rd = {"blocks": []}
        for bi, b in enumerate(rd.get("blocks", [])):
            if b.get("type") != 0:
                continue
            for line in b.get("lines", []):
                li = len(self.lines)
                lrect = fitz.Rect(line["bbox"])
                self.lines.append((lrect, bi))
                self.line_start.append(len(self.chars))
                for s in line.get("spans", []):
                    for ch in s.get("chars", []):
                        r = fitz.Rect(ch["bbox"])
                        if r.is_empty:
                            r = fitz.Rect(r.x0, lrect.y0, max(r.x1, r.x0 + 0.5), lrect.y1)
                        self.chars.append(ch["c"])
                        self.rects.append(r)
                        self.line_of.append(li)

    @property
    def empty(self) -> bool:
        return not self.chars

    def _line_at(self, pt: fitz.Point) -> int | None:
        best, best_d = None, float("inf")
        for li, (r, _b) in enumerate(self.lines):
            if r.y0 - 1 <= pt.y <= r.y1 + 1:
                d = 0.0 if r.x0 <= pt.x <= r.x1 else min(abs(pt.x - r.x0), abs(pt.x - r.x1))
            else:
                d = 10000 + min(abs(pt.y - r.y0), abs(pt.y - r.y1))
            if d < best_d:
                best, best_d = li, d
        return best

    def caret_at(self, pt: fitz.Point) -> int | None:
        """Posición entre caracteres más próxima al punto."""
        li = self._line_at(pt)
        if li is None:
            return None
        start = self.line_start[li]
        end = self.line_start[li + 1] if li + 1 < len(self.line_start) else len(self.chars)
        for i in range(start, end):
            r = self.rects[i]
            if pt.x < (r.x0 + r.x1) / 2:
                return i
        return end

    def is_over_text(self, pt: fitz.Point, margin: float = 1.0) -> bool:
        for r, _ in self.lines:
            if r.x0 - margin <= pt.x <= r.x1 + margin and r.y0 - margin <= pt.y <= r.y1 + margin:
                return True
        return False

    def word_range(self, idx: int) -> tuple[int, int]:
        if not self.chars:
            return (0, 0)
        idx = max(0, min(idx, len(self.chars) - 1))
        li = self.line_of[idx]
        a = idx
        while a > 0 and self.line_of[a - 1] == li and not self.chars[a - 1].isspace():
            a -= 1
        b = idx
        while b < len(self.chars) and self.line_of[b] == li and not self.chars[b].isspace():
            b += 1
        return (a, b)

    def line_range(self, idx: int) -> tuple[int, int]:
        idx = max(0, min(idx, len(self.chars) - 1))
        li = self.line_of[idx]
        a = self.line_start[li]
        b = self.line_start[li + 1] if li + 1 < len(self.line_start) else len(self.chars)
        return (a, b)

    def line_rects(self, a: int, b: int) -> list[fitz.Rect]:
        """Un rectángulo por línea para la selección [a, b)."""
        if a > b:
            a, b = b, a
        out: dict[int, fitz.Rect] = {}
        for i in range(max(0, a), min(b, len(self.chars))):
            li = self.line_of[i]
            lr = self.lines[li][0]
            r = fitz.Rect(self.rects[i].x0, lr.y0, self.rects[i].x1, lr.y1)
            if li in out:
                out[li] |= r
            else:
                out[li] = r
        return [out[k] for k in sorted(out)]

    def text(self, a: int, b: int) -> str:
        if a > b:
            a, b = b, a
        parts = []
        last_line = None
        for i in range(max(0, a), min(b, len(self.chars))):
            li = self.line_of[i]
            if last_line is not None and li != last_line:
                parts.append("\n")
            parts.append(self.chars[i])
            last_line = li
        return "".join(parts)


# =========================================================================== bloques editables
@dataclass
class Run:
    text: str
    choice: FontChoice
    size: float
    bold: bool = False
    italic: bool = False
    color: tuple = (0.0, 0.0, 0.0)
    underline: bool = False


@dataclass
class EditBlock:
    page: int
    rect: fitz.Rect                       # rectángulo del bloque (sin rotar)
    paragraphs: list[list[Run]]           # líneas "duras"
    line_rects: list[fitz.Rect]
    align: str = "left"
    line_height: float = 1.2
    baseline: float = 0.0                 # línea base de la primera línea
    origin_x: float = 0.0
    single_line: bool = True
    original_text: str = ""
    extra: dict = field(default_factory=dict)


def _int_to_rgb(c: int) -> tuple:
    return (((c >> 16) & 255) / 255.0, ((c >> 8) & 255) / 255.0, (c & 255) / 255.0)


def _rgb_to_hex(c) -> str:
    r, g, b = (max(0, min(255, int(round(v * 255)))) for v in c[:3])
    return f"#{r:02x}{g:02x}{b:02x}"


def text_blocks(page: fitz.Page) -> list[dict]:
    try:
        d = page.get_text("dict", flags=TEXT_FLAGS)
    except Exception:  # noqa: BLE001
        return []
    return [b for b in d.get("blocks", []) if b.get("type") == 0 and any(
        s.get("text", "").strip() for ln in b.get("lines", []) for s in ln.get("spans", []))]


def block_at(page: fitz.Page, pt: fitz.Point, margin: float = 2.0) -> dict | None:
    best = None
    for b in text_blocks(page):
        r = fitz.Rect(b["bbox"])
        if fitz.Rect(r.x0 - margin, r.y0 - margin, r.x1 + margin, r.y1 + margin).contains(pt):
            if best is None or fitz.Rect(b["bbox"]).get_area() < fitz.Rect(best["bbox"]).get_area():
                best = b
    return best


def _detect_align(lines: list[dict], brect: fitz.Rect) -> str:
    if len(lines) < 2:
        return "left"
    lefts = [ln["bbox"][0] for ln in lines]
    rights = [ln["bbox"][2] for ln in lines]
    centers = [(ln["bbox"][0] + ln["bbox"][2]) / 2 for ln in lines]
    tol = 2.0
    left_eq = max(lefts) - min(lefts) <= tol
    right_eq = max(rights[:-1]) - min(rights[:-1]) <= tol if len(rights) > 2 else abs(rights[0] - rights[1]) <= tol
    center_eq = max(centers) - min(centers) <= tol
    if left_eq and right_eq and len(lines) > 2:
        return "justify"
    if left_eq:
        return "left"
    if center_eq:
        return "center"
    if max(rights) - min(rights) <= tol:
        return "right"
    return "left"


def extract_block(page: fitz.Page, block: dict, resolver: FontResolver, page_index: int) -> EditBlock:
    lines = [ln for ln in block["lines"] if any(s["text"].strip() for s in ln["spans"])]
    if not lines:
        lines = block["lines"]
    brect = fitz.Rect(block["bbox"])
    align = _detect_align(lines, brect)
    full_text = "".join(s["text"] for ln in lines for s in ln["spans"])
    paragraphs: list[list[Run]] = [[]]
    sizes = []
    for li, ln in enumerate(lines):
        for s in ln["spans"]:
            if not s["text"]:
                continue
            flags = s.get("flags", 0)
            choice = resolver.for_span(page, s["font"], flags, full_text)
            bold = bool(flags & 16) or "bold" in s["font"].lower()
            italic = bool(flags & 2) or "italic" in s["font"].lower()
            sizes.append(s["size"])
            run = Run(s["text"], choice, round(s["size"], 2), bold, italic, _int_to_rgb(s.get("color", 0)))
            cur = paragraphs[-1]
            if cur and cur[-1].choice is run.choice and abs(cur[-1].size - run.size) < 0.01 \
                    and cur[-1].color == run.color and cur[-1].bold == run.bold and cur[-1].italic == run.italic:
                cur[-1].text += run.text
            else:
                cur.append(run)
        if li < len(lines) - 1:
            # ¿la línea llena el ancho del bloque? -> salto "blando" (se une con espacio)
            lr = fitz.Rect(ln["bbox"])
            full = lr.x1 >= brect.x1 - max(brect.width * 0.12, 6) and align in ("left", "justify")
            if full:
                last = paragraphs[-1][-1] if paragraphs[-1] else None
                if last is not None:
                    if last.text.endswith("-") and not last.text.endswith(" -"):
                        last.text = last.text[:-1]
                    elif not last.text.endswith(" "):
                        last.text += " "
            else:
                paragraphs.append([])
    for p in paragraphs:
        if p:
            p[-1].text = p[-1].text.rstrip() if len(p) else ""
    # interlineado medio
    lh = 1.2
    if len(lines) > 1 and sizes:
        dists = [lines[i + 1]["spans"][0]["origin"][1] - lines[i]["spans"][0]["origin"][1]
                 for i in range(len(lines) - 1) if lines[i]["spans"] and lines[i + 1]["spans"]]
        dists = [d for d in dists if d > 0]
        if dists:
            avg_size = sum(sizes) / len(sizes)
            lh = max(0.8, min(3.0, (sum(dists) / len(dists)) / max(avg_size, 1)))
    first_span = lines[0]["spans"][0]
    return EditBlock(
        page=page_index,
        rect=brect,
        paragraphs=[p for p in paragraphs] or [[]],
        line_rects=[fitz.Rect(ln["bbox"]) for ln in block["lines"]],
        align=align,
        line_height=lh,
        baseline=first_span["origin"][1],
        origin_x=first_span["origin"][0],
        single_line=len(lines) == 1,
        original_text="\n".join("".join(r.text for r in p) for p in paragraphs),
    )


# =========================================================================== HTML para insert_htmlbox
def _escape_text(t: str) -> str:
    t = _html.escape(t, quote=False)
    # preservar espacios múltiples
    out = []
    prev_space = False
    for ch in t:
        if ch == " ":
            out.append("&#160;" if prev_space else " ")
            prev_space = True
        elif ch == "\t":
            out.append("&#160;&#160;&#160;&#160;")
            prev_space = True
        else:
            out.append(ch)
            prev_space = False
    return "".join(out)


def build_html(paragraphs: list[list[Run]], align: str = "left", line_height: float = 1.2,
               resolver: FontResolver | None = None):
    """Devuelve (html, css, archive)."""
    choices: dict[str, FontChoice] = {}
    body = []
    for para in paragraphs:
        spans = []
        for run in para:
            if not run.text:
                continue
            ch = run.choice
            intrinsic_bold = ch.weight_in_font and "bold" in (ch.label or "").lower()
            intrinsic_italic = ch.weight_in_font and any(k in (ch.label or "").lower() for k in ("italic", "oblique"))
            if ch.data is not None:
                mismatch = (run.bold != intrinsic_bold) or (run.italic != intrinsic_italic)
                if mismatch:
                    # el usuario cambió negrita/cursiva: buscar la variante adecuada de la familia
                    alt = None
                    if resolver is not None and ch.label:
                        fam = ch.label
                        for suffix in (" Bold Italic", " Bold", " Italic", "-BoldItalic", "-Bold", "-Italic",
                                       ",BoldItalic", ",Bold", ",Italic", " Regular", "-Regular"):
                            fam = fam.replace(suffix, "")
                        alt = resolver.for_family(fam, run.bold, run.italic)
                    if alt is not None and alt.data is not None and alt.covers(run.text) and (
                            ("bold" in alt.label.lower()) == run.bold):
                        ch = alt
                    else:
                        ch = FontChoice(ch.generic, ch.generic, label=ch.generic)
                elif not ch.covers(run.text):
                    ch = FontChoice(ch.generic, ch.generic, label=ch.generic)
            if ch.data is not None:
                choices[ch.css_family] = ch
                weight = "normal"
                style = "normal"
            else:
                weight = "bold" if run.bold else "normal"
                style = "italic" if run.italic else "normal"
            deco = "text-decoration: underline;" if run.underline else ""
            spans.append(
                f'<span style="font-family: {ch.css_family}; font-size: {run.size:.2f}px; '
                f'color: {_rgb_to_hex(run.color)}; font-weight: {weight}; font-style: {style}; {deco}">'
                f"{_escape_text(run.text)}</span>"
            )
        body.append(f"<p>{''.join(spans) or '&#160;'}</p>")
    css = "".join(c.font_face_css() for c in choices.values())
    css += (f"body {{margin: 0; padding: 0;}} p {{margin: 0; padding: 0; line-height: {line_height:.3f}; "
            f"text-align: {align};}}")
    archive = None
    if choices:
        archive = fitz.Archive()
        for c in choices.values():
            archive.add(c.data, c.filename)
    return "".join(body), css, archive


def _first_origin(page: fitz.Page, clip: fitz.Rect | None = None):
    d = page.get_text("dict", clip=clip)
    for b in d.get("blocks", []):
        for ln in b.get("lines", []):
            for s in ln.get("spans", []):
                if s["text"].strip():
                    return fitz.Point(s["origin"])
    return None


def measure_paragraphs(paragraphs: list[list[Run]]) -> float:
    w = 0.0
    for para in paragraphs:
        lw = sum(r.choice.measure(r.text, r.size, r.bold, r.italic) for r in para)
        w = max(w, lw)
    return w


def place_html(page: fitz.Page, rect: fitz.Rect, html: str, css: str, archive,
               baseline: float | None = None, origin_x: float | None = None, align: str = "left") -> fitz.Rect:
    """Inserta HTML en ``rect`` ajustando la altura y alineando la línea base. Devuelve el rect final."""
    r = fitz.Rect(rect)
    page_h = page.rect.height
    tmp = None
    for _ in range(40):
        tmp = fitz.open()
        tp = tmp.new_page(width=max(page.rect.width, r.x1 + 10), height=max(page_h, r.y1 + 10) * 2)
        spare, _scale = tp.insert_htmlbox(r, html, css=css, archive=archive, scale_low=1)
        if spare >= 0:
            break
        r.y1 += max(r.height, 20)
    dx = dy = 0.0
    if baseline is not None and tmp is not None:
        o = _first_origin(tmp[0])
        if o is not None:
            dy = baseline - o.y
            if origin_x is not None and align == "left":
                dx = origin_x - o.x
                if abs(dx) > 3:
                    dx = 0.0
    final = fitz.Rect(r.x0 + dx, r.y0 + dy, r.x1 + dx, r.y1 + dy)
    # scale_low=1: el texto conserva siempre su tamaño (si no cabe, la caja crece hacia abajo)
    page.insert_htmlbox(final, html, css=css, archive=archive, scale_low=1)
    return final


def _with_unrotated(page: fitz.Page, func):
    rot = page.rotation
    if rot:
        page.set_rotation(0)
    try:
        return func()
    finally:
        if rot:
            page.set_rotation(rot)


def remove_text_in_lines(page: fitz.Page, line_rects: list[fitz.Rect]):
    """Quita el texto de las líneas indicadas sin tocar imágenes ni gráficos."""
    for lr in line_rects:
        h = lr.height
        band = fitz.Rect(lr.x0 - 0.5, lr.y0 + h * 0.3, lr.x1 + 0.5, lr.y1 - h * 0.3)
        if band.is_empty:
            band = fitz.Rect(lr)
        page.add_redact_annot(band, fill=False, cross_out=False)
    page.apply_redactions(images=fitz.PDF_REDACT_IMAGE_NONE, graphics=fitz.PDF_REDACT_LINE_ART_NONE,
                          text=fitz.PDF_REDACT_TEXT_REMOVE)


def apply_block_edit(page: fitz.Page, block: EditBlock, paragraphs: list[list[Run]],
                     resolver: FontResolver, offset: tuple[float, float] = (0.0, 0.0),
                     width: float | None = None) -> fitz.Rect | None:
    """Sustituye el texto del bloque por ``paragraphs`` conservando posición y estilo.

    ``offset`` desplaza el bloque (coordenadas PDF sin rotar) y ``width`` fija un ancho nuevo
    (el texto se reparte en líneas con ese ancho). El tamaño de letra nunca se reduce.
    """
    def work():
        remove_text_in_lines(page, block.line_rects)
        return _place_block(page, block, paragraphs, resolver, offset, width)

    return _with_unrotated(page, work)


def _place_block(page: fitz.Page, block: EditBlock, paragraphs: list[list[Run]], resolver: FontResolver,
                 offset: tuple[float, float] = (0.0, 0.0), width: float | None = None) -> fitz.Rect | None:
    """Escribe ``paragraphs`` en la posición del bloque desplazada ``offset`` (página sin rotar)."""
    dx, dy = offset
    if not any(r.text.strip() for p in paragraphs for r in p):
        return None
    html, css, archive = build_html(paragraphs, block.align, block.line_height, resolver)
    rect = fitz.Rect(block.rect)
    rect = fitz.Rect(rect.x0 + dx, rect.y0 + dy, rect.x1 + dx, rect.y1 + dy)
    max_x1 = page.rect.width - 4
    if width is not None:
        rect.x1 = min(max_x1, rect.x0 + max(width, 12.0))
    else:
        # margen generoso: la medida aproximada no debe partir una línea que el usuario escribió en una sola
        needed = measure_paragraphs(paragraphs) * 1.08 + 8
        if block.single_line or needed > rect.width:
            if block.align == "center":
                extra = max(0.0, needed - rect.width) / 2
                rect.x0 = max(2, rect.x0 - extra)
                rect.x1 = min(max_x1, rect.x1 + extra)
            elif block.align == "right":
                rect.x0 = max(2, min(rect.x0, rect.x1 - needed))
            elif block.single_line:
                rect.x1 = min(max_x1, max(rect.x1, rect.x0 + needed))
        else:
            rect.x1 = min(max_x1, rect.x1 + 1.5)
    return place_html(page, rect, html, css, archive, baseline=block.baseline + dy,
                      origin_x=block.origin_x + dx, align=block.align)


def move_blocks(page: fitz.Page, moves: list[tuple[EditBlock, tuple[float, float]]],
                resolver: FontResolver) -> list[fitz.Rect | None]:
    """Mueve varios bloques a la vez: primero borra todos y luego los vuelve a escribir.

    Así un bloque que se coloca donde estaba otro de la misma selección no se borra por error.
    """

    def work():
        for block, _off in moves:
            remove_text_in_lines(page, block.line_rects)
        return [_place_block(page, block, block.paragraphs, resolver, off) for block, off in moves]

    return _with_unrotated(page, work)


def _pattern(needle: str, case: bool, whole: bool):
    import re
    body = re.escape(needle)
    if whole:
        body = rf"(?<!\w){body}(?!\w)"
    return re.compile(body, 0 if case else re.IGNORECASE)


def replace_in_block(block: EditBlock, needle: str, repl: str, case: bool = False, whole: bool = False,
                     only_index: int | None = None) -> int:
    """Sustituye ``needle`` por ``repl`` dentro de los fragmentos del bloque conservando su estilo.

    Si una coincidencia abarca varios fragmentos con estilos distintos, el texto nuevo toma el
    estilo del primero. ``only_index`` sustituye solo esa coincidencia (contando desde 0 en el
    bloque). Devuelve el número de sustituciones.
    """
    if not needle:
        return 0
    pat = _pattern(needle, case, whole)
    count = 0
    seen = 0
    for para in block.paragraphs:
        if not para:
            continue
        full = "".join(r.text for r in para)
        matches = list(pat.finditer(full))
        if only_index is not None:
            k = only_index - seen
            seen += len(matches)
            matches = [matches[k]] if 0 <= k < len(matches) else []
        if not matches:
            continue
        # posición de inicio de cada fragmento
        starts = []
        pos = 0
        for r in para:
            starts.append(pos)
            pos += len(r.text)
        for m in reversed(matches):
            a, b = m.span()
            first = max(i for i, st in enumerate(starts) if st <= a)
            for i in range(len(para) - 1, -1, -1):
                st = starts[i]
                en = st + len(para[i].text)
                if en <= a or st >= b:
                    continue
                t = para[i].text
                lo, hi = max(a, st) - st, min(b, en) - st
                para[i].text = t[:lo] + (repl if i == first else "") + t[hi:]
            count += 1
    return count


def count_in_block(block: EditBlock, needle: str, case: bool = False, whole: bool = False) -> int:
    pat = _pattern(needle, case, whole)
    return sum(len(pat.findall("".join(r.text for r in p))) for p in block.paragraphs)


def replace_text(doc: fitz.Document, needle: str, repl: str, resolver: FontResolver, case: bool = False,
                 whole: bool = False, pages: list[int] | None = None,
                 only: tuple[int, fitz.Rect] | None = None) -> tuple[int, list[int]]:
    """Busca y reemplaza en el texto del PDF conservando fuente, tamaño y color.

    ``only`` = (página, rectángulo de la coincidencia) reemplaza solo esa. Devuelve
    (número de sustituciones, páginas modificadas).
    """
    if not needle:
        return 0, []
    total = 0
    changed: list[int] = []
    targets = [only[0]] if only else (pages if pages is not None else range(doc.page_count))
    for pno in targets:
        page = doc.load_page(pno)
        items = []
        for b in text_blocks(page):
            br = fitz.Rect(b["bbox"])
            if only and not br.intersects(only[1]):
                continue
            eb = extract_block(page, b, resolver, pno)
            n_here = count_in_block(eb, needle, case, whole)
            if not n_here:
                continue
            idx = None
            if only:
                # ¿qué coincidencia del bloque es la elegida? las de antes en orden de lectura
                hits = [r for r in page.search_for(needle) if fitz.Rect(r).intersects(br)]
                hits.sort(key=lambda r: (round(r.y0, 1), r.x0))
                target = fitz.Rect(only[1])
                idx = next((i for i, r in enumerate(hits) if (fitz.Rect(r) & target).get_area() > 0), 0)
                idx = min(idx, n_here - 1)
            n = replace_in_block(eb, needle, repl, case, whole, only_index=idx)
            if n:
                items.append(eb)
                total += n
            if only:
                break
        if not items:
            continue

        def work(items=items, page=page):
            for eb in items:
                remove_text_in_lines(page, eb.line_rects)
            for eb in items:
                _place_block(page, eb, eb.paragraphs, resolver)

        _with_unrotated(page, work)
        changed.append(pno)
    return total, changed


def insert_text(page: fitz.Page, rect: fitz.Rect, paragraphs: list[list[Run]], align: str = "left",
                line_height: float = 1.2, resolver: FontResolver | None = None,
                baseline: float | None = None) -> fitz.Rect | None:
    """Inserta texto nuevo como contenido de la página."""

    def work():
        if not any(r.text.strip() for p in paragraphs for r in p):
            return None
        html, css, archive = build_html(paragraphs, align, line_height, resolver)
        r = fitz.Rect(rect)
        needed = measure_paragraphs(paragraphs) * 1.08 + 8
        if r.width < needed:
            r.x1 = min(page.rect.width - 2, r.x0 + needed)
        return place_html(page, r, html, css, archive, baseline=baseline, origin_x=r.x0, align=align)

    return _with_unrotated(page, work)


def plain_run(text: str, size: float = 12, family: str = "sans-serif", color=(0, 0, 0), bold=False,
              italic=False) -> Run:
    return Run(text, FontChoice(family, generic_for(family), label=family), size, bold, italic, color)


def search(doc: fitz.Document, needle: str, case: bool = False, whole: bool = False, max_hits: int = 5000):
    """Busca en todo el documento. Devuelve lista de (página, Rect, contexto)."""
    hits = []
    if not needle:
        return hits
    for pno in range(doc.page_count):
        page = doc.load_page(pno)
        try:
            quads = page.search_for(needle, quads=False)
        except Exception:  # noqa: BLE001
            continue
        if not quads:
            continue
        for r in quads:
            ctx_rect = fitz.Rect(0, r.y0 - 1, page.rect.width, r.y1 + 1)
            try:
                ctx = page.get_textbox(ctx_rect).replace("\n", " ").strip()
            except Exception:  # noqa: BLE001
                ctx = needle
            if case or whole:
                found = page.get_textbox(r).strip()
                if case and needle not in found:
                    continue
                if whole:
                    # comprobar que no hay letras pegadas a izquierda/derecha
                    left = page.get_textbox(fitz.Rect(r.x0 - 4, r.y0 + 1, r.x0 - 0.3, r.y1 - 1)).strip()
                    right = page.get_textbox(fitz.Rect(r.x1 + 0.3, r.y0 + 1, r.x1 + 4, r.y1 - 1)).strip()
                    if (left and left[-1].isalnum()) or (right and right[0].isalnum()):
                        continue
            hits.append((pno, fitz.Rect(r), ctx))
            if len(hits) >= max_hits:
                return hits
    return hits
