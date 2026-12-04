"""Búsqueda de fuentes: incrustadas en el PDF, instaladas en el sistema o genéricas."""
from __future__ import annotations

import os
import re
import sys
import threading
from dataclasses import dataclass, field

import pymupdf as fitz

GENERIC_SANS = "sans-serif"
GENERIC_SERIF = "serif"
GENERIC_MONO = "monospace"

_SERIF_HINTS = ("times", "serif", "roman", "georgia", "garamond", "cambria", "book", "minion", "palatino",
                "baskerville", "bodoni", "century", "caslon", "didot", "constantia", "liberationserif")
_SANS_HINTS = ("sans", "helvetica", "helv", "arial", "verdana", "tahoma", "calibri", "segoe", "roboto",
               "inter", "lato", "opensans", "gothic", "grotesk", "frutiger", "univers", "futura", "candara",
               "trebuchet", "aptos", "carlito", "liberationsans", "dejavusans", "noto sans", "notosans")
_MONO_HINTS = ("courier", "mono", "consol", "lucidaconsole", "menlo", "inconsolata", "code")


def _norm(name: str) -> str:
    name = name.split("+", 1)[-1] if re.match(r"^[A-Z]{6}\+", name or "") else (name or "")
    name = name.lower()
    name = re.sub(r"[\s,\-_]", "", name)
    for suf in ("psmt", "mt", "ps"):
        if name.endswith(suf) and len(name) > len(suf) + 2:
            name = name[: -len(suf)]
            break
    name = name.replace("regular", "").replace("roman", "") if name not in ("timesnewroman",) else name
    return name


def strip_subset(name: str) -> str:
    return name.split("+", 1)[1] if re.match(r"^[A-Z]{6}\+", name or "") else (name or "")


def generic_for(name: str, flags: int = 0) -> str:
    n = (name or "").lower().replace(" ", "")
    if flags & 8 or any(h in n for h in _MONO_HINTS):
        return GENERIC_MONO
    # el nombre manda sobre el indicador «serif» (MuPDF lo marca mal en algunas fuentes, p. ej. NimbusSans)
    if any(h in n for h in _SANS_HINTS):
        return GENERIC_SANS
    if flags & 4 or any(h in n for h in _SERIF_HINTS):
        return GENERIC_SERIF
    return GENERIC_SANS


def base14_for(generic: str, bold: bool, italic: bool) -> str:
    """Nombre de fuente Base-14 de PyMuPDF equivalente (para medir texto)."""
    if generic == GENERIC_SERIF:
        return {(0, 0): "tiro", (1, 0): "tibo", (0, 1): "tiit", (1, 1): "tibi"}[(int(bold), int(italic))]
    if generic == GENERIC_MONO:
        return {(0, 0): "cour", (1, 0): "cobo", (0, 1): "coit", (1, 1): "cobi"}[(int(bold), int(italic))]
    return {(0, 0): "helv", (1, 0): "hebo", (0, 1): "heit", (1, 1): "hebi"}[(int(bold), int(italic))]


# --------------------------------------------------------------------- fuentes del sistema
def system_font_dirs() -> list[str]:
    dirs = []
    if sys.platform.startswith("win"):
        windir = os.environ.get("WINDIR", r"C:\Windows")
        dirs.append(os.path.join(windir, "Fonts"))
        local = os.environ.get("LOCALAPPDATA")
        if local:
            dirs.append(os.path.join(local, "Microsoft", "Windows", "Fonts"))
    elif sys.platform == "darwin":
        dirs += ["/System/Library/Fonts", "/Library/Fonts", os.path.expanduser("~/Library/Fonts")]
    else:
        dirs += ["/usr/share/fonts", "/usr/local/share/fonts", os.path.expanduser("~/.fonts"),
                 os.path.expanduser("~/.local/share/fonts")]
    return [d for d in dirs if os.path.isdir(d)]


@dataclass
class SystemFont:
    path: str
    name: str        # p. ej. "Calibri Bold"
    family: str      # p. ej. "Calibri"
    bold: bool
    italic: bool


class SystemFontIndex:
    """Índice perezoso de fuentes instaladas (se construye en segundo plano)."""

    def __init__(self):
        self._by_key: dict[str, SystemFont] = {}
        self._families: dict[str, dict[tuple[bool, bool], SystemFont]] = {}
        self._ready = threading.Event()
        self._started = False
        self._lock = threading.Lock()

    def start(self):
        with self._lock:
            if self._started:
                return
            self._started = True
        threading.Thread(target=self._build, daemon=True).start()

    def wait(self, timeout: float = 8.0) -> bool:
        self.start()
        return self._ready.wait(timeout)

    def _build(self):
        try:
            for d in system_font_dirs():
                for root, _dirs, files in os.walk(d):
                    for fn in files:
                        if not fn.lower().endswith((".ttf", ".otf")):
                            continue
                        path = os.path.join(root, fn)
                        try:
                            f = fitz.Font(fontfile=path)
                        except Exception:  # noqa: BLE001
                            continue
                        name = f.name or os.path.splitext(fn)[0]
                        bold = bool(f.is_bold) or "bold" in name.lower()
                        italic = bool(f.is_italic) or "italic" in name.lower() or "oblique" in name.lower()
                        family = re.sub(r"\s+(Bold|Italic|Oblique|Regular|Semibold|Light|Black|Medium)\b.*$",
                                        "", name, flags=re.I).strip() or name
                        sf = SystemFont(path, name, family, bold, italic)
                        self._by_key.setdefault(_norm(name), sf)
                        self._by_key.setdefault(_norm(os.path.splitext(fn)[0]), sf)
                        fam = self._families.setdefault(family, {})
                        fam.setdefault((bold, italic), sf)
        finally:
            self._ready.set()

    def find(self, pdf_font_name: str, bold: bool, italic: bool) -> SystemFont | None:
        if not self.wait():
            return None
        key = _norm(pdf_font_name)
        sf = self._by_key.get(key)
        if sf:
            return sf
        # probar familia + variante
        base = re.sub(r"(bold|italic|oblique|semibold|black|light)+$", "", key)
        for fam_name, variants in self._families.items():
            if _norm(fam_name) == base:
                return variants.get((bold, italic)) or variants.get((False, False)) or next(iter(variants.values()))
        return None

    def family_variant(self, family: str, bold: bool, italic: bool) -> SystemFont | None:
        if not self.wait():
            return None
        variants = self._families.get(family)
        if not variants:
            return None
        return variants.get((bold, italic)) or variants.get((False, False))

    def families(self) -> list[str]:
        if not self._ready.is_set():
            return []
        return sorted(f for f, v in self._families.items() if (False, False) in v)


SYSTEM_FONTS = SystemFontIndex()

PREFERRED_FAMILIES = ["Arial", "Calibri", "Cambria", "Times New Roman", "Georgia", "Verdana", "Tahoma",
                      "Segoe UI", "Trebuchet MS", "Garamond", "Book Antiqua", "Century Gothic",
                      "Courier New", "Consolas", "Liberation Sans", "Liberation Serif", "DejaVu Sans",
                      "DejaVu Serif"]


# --------------------------------------------------------------------- elección para insertar
@dataclass
class FontChoice:
    """Cómo escribir un texto: familia CSS + archivo de fuente (si lo hay)."""
    css_family: str                 # nombre usado en CSS
    generic: str = GENERIC_SANS
    data: bytes | None = None       # bytes de la fuente (incrustada o del sistema)
    filename: str | None = None     # nombre del archivo dentro del Archive
    weight_in_font: bool = False    # la propia fuente ya es negrita/cursiva
    label: str = ""                 # nombre legible
    qt_family: str | None = None    # familia registrada en Qt para el editor
    fitz_font: fitz.Font | None = field(default=None, repr=False)

    def font_face_css(self) -> str:
        if self.filename:
            return f"@font-face {{font-family: {self.css_family}; src: url({self.filename});}}\n"
        return ""

    def measure(self, text: str, size: float, bold: bool = False, italic: bool = False) -> float:
        try:
            if self.fitz_font is not None:
                return self.fitz_font.text_length(text, fontsize=size)
            w = fitz.get_text_length(text, fontname=base14_for(self.generic, bold, italic), fontsize=size)
            # sin fuente propia, el HTML usa las fuentes internas de MuPDF: la «serif» (Charis SIL)
            # es algo más ancha que Times
            return w * 1.12 if self.generic == "serif" else w
        except Exception:  # noqa: BLE001
            return len(text) * size * 0.5

    def covers(self, text: str) -> bool:
        if self.fitz_font is None:
            return True
        try:
            return all(c.isspace() or self.fitz_font.has_glyph(ord(c)) for c in text)
        except Exception:  # noqa: BLE001
            return False


class FontResolver:
    """Resuelve fuentes para una sesión de edición de texto en un documento."""

    def __init__(self, doc: fitz.Document):
        self.doc = doc
        self._cache: dict[tuple, FontChoice] = {}
        self._counter = 0
        self._embedded: dict[str, tuple[bytes, str]] | None = None

    def _new_name(self, prefix: str) -> str:
        self._counter += 1
        return f"{prefix}{self._counter}"

    def _embedded_fonts(self, page: fitz.Page) -> dict[str, tuple[bytes, str]]:
        """basefont normalizado -> (bytes, ext) de las fuentes incrustadas en la página."""
        out: dict[str, tuple[bytes, str]] = {}
        try:
            for xref, ext, _typ, basefont, _name, _enc, *_ in page.get_fonts(full=True):
                if ext in ("n/a", "") or not xref:
                    continue
                try:
                    _n, fext, _t, buf = self.doc.extract_font(xref)
                except Exception:  # noqa: BLE001
                    continue
                if buf and fext in ("ttf", "otf", "cff", "pfa", "pfb", "ttc"):
                    out.setdefault(strip_subset(basefont), (buf, fext))
        except Exception:  # noqa: BLE001
            pass
        return out

    def for_span(self, page: fitz.Page, font_name: str, flags: int, sample_text: str = "") -> FontChoice:
        bold = bool(flags & 16) or "bold" in font_name.lower() or "black" in font_name.lower()
        italic = bool(flags & 2) or "italic" in font_name.lower() or "oblique" in font_name.lower()
        key = (strip_subset(font_name), bold, italic)
        if key in self._cache and self._cache[key].covers(sample_text):
            return self._cache[key]
        generic = generic_for(strip_subset(font_name), flags)
        choice = None
        # 1) fuente incrustada (máxima fidelidad) si tiene todos los glifos
        emb = self._embedded_fonts(page).get(strip_subset(font_name))
        if emb:
            try:
                f = fitz.Font(fontbuffer=emb[0])
                cand = FontChoice(self._new_name("E"), generic, emb[0], None, True,
                                  strip_subset(font_name), None, f)
                cand.filename = f"{cand.css_family}.{emb[1]}"
                if cand.covers(sample_text or "abcdefghijklmnopqrstuvwxyzáéíóúñ0123456789"):
                    choice = cand
            except Exception:  # noqa: BLE001
                choice = None
        # 2) fuente del sistema equivalente
        if choice is None:
            sf = SYSTEM_FONTS.find(strip_subset(font_name), bold, italic)
            if sf is not None:
                choice = self.from_system_font(sf)
        # 3) genérica
        if choice is None:
            choice = FontChoice(generic, generic, label=strip_subset(font_name) or generic)
        self._cache[key] = choice
        return choice

    def from_system_font(self, sf: SystemFont) -> FontChoice:
        key = ("sys", sf.path)
        if key in self._cache:
            return self._cache[key]
        try:
            with open(sf.path, "rb") as fh:
                data = fh.read()
            f = fitz.Font(fontbuffer=data)
            ext = os.path.splitext(sf.path)[1].lstrip(".").lower() or "ttf"
            name = self._new_name("S")
            choice = FontChoice(name, generic_for(sf.name), data, f"{name}.{ext}", True, sf.name, None, f)
        except Exception:  # noqa: BLE001
            choice = FontChoice(generic_for(sf.name), generic_for(sf.name), label=sf.name)
        self._cache[key] = choice
        return choice

    def for_family(self, family: str, bold: bool, italic: bool) -> FontChoice:
        """Fuente elegida por el usuario en la lista (familia del sistema o genérica)."""
        if family in (GENERIC_SANS, GENERIC_SERIF, GENERIC_MONO):
            return FontChoice(family, family, label=family)
        sf = SYSTEM_FONTS.family_variant(family, bold, italic)
        if sf is None:
            g = generic_for(family)
            return FontChoice(g, g, label=family)
        return self.from_system_font(sf)

    def fallback(self, choice: FontChoice) -> FontChoice:
        return FontChoice(choice.generic, choice.generic, label=choice.generic)
