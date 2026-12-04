"""Formularios: crear campos, rellenarlos, restablecerlos y aplanarlos."""
from __future__ import annotations

import pymupdf as fitz

FIELD_TYPES = {
    "text": (fitz.PDF_WIDGET_TYPE_TEXT, "Campo de texto"),
    "checkbox": (fitz.PDF_WIDGET_TYPE_CHECKBOX, "Casilla de verificación"),
    "radio": (fitz.PDF_WIDGET_TYPE_RADIOBUTTON, "Botón de opción"),
    "combo": (fitz.PDF_WIDGET_TYPE_COMBOBOX, "Lista desplegable"),
    "list": (fitz.PDF_WIDGET_TYPE_LISTBOX, "Cuadro de lista"),
    "signature": (fitz.PDF_WIDGET_TYPE_SIGNATURE, "Campo de firma"),
}

TYPE_LABELS = {v[0]: v[1] for v in FIELD_TYPES.values()}
TYPE_LABELS[fitz.PDF_WIDGET_TYPE_BUTTON] = "Botón"


def all_field_names(doc) -> set[str]:
    names = set()
    for page in doc:
        for w in page.widgets() or []:
            if w.field_name:
                names.add(w.field_name)
    return names


def unique_name(doc, prefix: str) -> str:
    names = all_field_names(doc)
    i = 1
    while f"{prefix}{i}" in names:
        i += 1
    return f"{prefix}{i}"


def create_field(page, kind: str, rect: fitz.Rect, name: str | None = None, options: list[str] | None = None,
                 value: str | bool | None = None, fontsize: float = 0, required: bool = False,
                 tooltip: str = "", radio_group: str | None = None, multiline: bool = False):
    doc = page.parent
    wtype, label = FIELD_TYPES[kind]
    w = fitz.Widget()
    w.field_type = wtype
    w.rect = fitz.Rect(rect)
    prefix = {"text": "Texto", "checkbox": "Casilla", "radio": "Opcion", "combo": "Desplegable",
              "list": "Lista", "signature": "Firma"}[kind]
    w.field_name = name or (radio_group if kind == "radio" and radio_group else unique_name(doc, prefix))
    w.text_fontsize = fontsize
    w.text_font = "Helv"
    w.border_color = (0.45, 0.55, 0.75)
    w.border_width = 1
    w.fill_color = (0.93, 0.95, 1.0)
    if tooltip:
        w.field_label = tooltip
    flags = 0
    if required:
        flags |= fitz.PDF_FIELD_IS_REQUIRED
    if kind == "text" and multiline:
        flags |= fitz.PDF_TX_FIELD_IS_MULTILINE
    w.field_flags = flags
    if kind in ("combo", "list"):
        w.choice_values = options or ["Opción 1", "Opción 2", "Opción 3"]
        w.field_value = value if value in (options or []) else (w.choice_values[0] if kind == "combo" else "")
    elif kind == "checkbox":
        w.field_value = bool(value)
    elif kind == "radio":
        n = sum(1 for pg in doc for x in (pg.widgets() or []) if x.field_name == w.field_name)
        w.field_value = f"Opcion{n + 1}"
    elif kind == "text":
        w.field_value = value or ""
    annot = page.add_widget(w)
    if kind == "signature":
        try:
            set_signature_placeholder(page, annot)
        except Exception:  # noqa: BLE001
            pass
    if kind == "radio" and not value:
        created = find_widget(page, annot.xref)
        if created is not None:
            created.field_value = False
            created.update()
    return annot


def set_signature_placeholder(page, annot):
    """Aspecto de un campo de firma vacío: recuadro con línea y el texto «Firmar aquí»."""
    doc = page.parent
    r = annot.rect
    w, h = r.width, r.height
    fs = max(6.0, min(11.0, h * 0.28))
    text = "Firmar aquí"
    tw = fitz.get_text_length(text, "helv", fs)
    tx = max(4.0, (w - tw) / 2)
    line_y = max(4.0, h * 0.30)
    ty = line_y + max(3.0, fs * 0.45)
    enc = text.encode("cp1252")
    lit = "".join(chr(b) if 32 <= b < 127 and chr(b) not in "()\\" else f"\\{b:03o}" for b in enc)
    content = (f"q 0.97 0.98 1 rg 0.45 0.55 0.75 RG 1 w 0.5 0.5 {w - 1:.2f} {h - 1:.2f} re B Q "
               f"q 0.55 0.6 0.7 RG 0.75 w 6 {line_y:.2f} m {w - 6:.2f} {line_y:.2f} l S Q "
               f"BT /Helv {fs:.2f} Tf 0.4 0.45 0.55 rg {tx:.2f} {ty:.2f} Td ({lit}) Tj ET").encode("latin-1")
    xref = doc.get_new_xref()
    doc.update_object(xref, f"<< /Type /XObject /Subtype /Form /BBox [0 0 {w:.2f} {h:.2f}] "
                            "/Resources << /Font << /Helv << /Type /Font /Subtype /Type1 /BaseFont /Helvetica "
                            "/Encoding /WinAnsiEncoding >> >> >> >>")
    doc.update_stream(xref, content)
    doc.xref_set_key(annot.xref, "AP", f"<< /N {xref} 0 R >>")


def widget_at(page, pt: fitz.Point):
    for w in page.widgets() or []:
        if fitz.Rect(w.rect).contains(pt):
            return w
    return None


def find_widget(page, xref: int):
    for w in page.widgets() or []:
        if w.xref == xref:
            return w
    return None


def _field_xref(doc, widget_xref: int) -> int:
    """El valor (/V) vive en el campo: el propio widget o su /Parent si es el que tiene nombre."""
    x = widget_xref
    for _ in range(8):
        if doc.xref_get_key(x, "T")[0] != "null":
            return x
        par = doc.xref_get_key(x, "Parent")
        if par[0] != "xref":
            break
        x = int(par[1].split()[0])
    return widget_xref


def _clear_value(page, w):
    """PyMuPDF no admite asignar un valor vacío: se borra directamente /V y se regenera el aspecto."""
    doc = page.parent
    doc.xref_set_key(_field_xref(doc, w.xref), "V", "()")
    w2 = find_widget(page, w.xref)
    if w2 is not None:
        w2.update()
    return w2


def set_value(page, xref: int, value):
    w = find_widget(page, xref)
    if w is None:
        return None
    if w.field_type in (fitz.PDF_WIDGET_TYPE_TEXT, fitz.PDF_WIDGET_TYPE_COMBOBOX, fitz.PDF_WIDGET_TYPE_LISTBOX) \
            and (value is None or value == "" or value == []):
        return _clear_value(page, w)
    if w.field_type == fitz.PDF_WIDGET_TYPE_CHECKBOX:
        w.field_value = w.on_state() if value else "Off"
    elif w.field_type == fitz.PDF_WIDGET_TYPE_RADIOBUTTON:
        w.field_value = bool(value)  # PyMuPDF desmarca el resto del grupo
    else:
        w.field_value = value
    w.update()
    return w


def update_field(page, xref: int, **props):
    w = find_widget(page, xref)
    if w is None:
        return None
    if "name" in props and props["name"]:
        w.field_name = props["name"]
    if "tooltip" in props:
        w.field_label = props["tooltip"]
    if "fontsize" in props:
        w.text_fontsize = props["fontsize"]
    if "options" in props and w.field_type in (fitz.PDF_WIDGET_TYPE_COMBOBOX, fitz.PDF_WIDGET_TYPE_LISTBOX):
        w.choice_values = props["options"]
        if w.field_value not in props["options"]:
            w.field_value = props["options"][0] if props["options"] else ""
    if "required" in props:
        if props["required"]:
            w.field_flags |= fitz.PDF_FIELD_IS_REQUIRED
        else:
            w.field_flags &= ~fitz.PDF_FIELD_IS_REQUIRED
    if "readonly" in props:
        if props["readonly"]:
            w.field_flags |= fitz.PDF_FIELD_IS_READ_ONLY
        else:
            w.field_flags &= ~fitz.PDF_FIELD_IS_READ_ONLY
    if "rect" in props:
        w.rect = fitz.Rect(props["rect"])
    w.update()
    return w


def delete_field(page, xref: int) -> bool:
    w = find_widget(page, xref)
    if w is None:
        return False
    page.delete_widget(w)
    return True


def reset_form(doc):
    for page in doc:
        for w in page.widgets() or []:
            if w.field_type in (fitz.PDF_WIDGET_TYPE_CHECKBOX, fitz.PDF_WIDGET_TYPE_RADIOBUTTON):
                w.field_value = False
            elif w.field_type == fitz.PDF_WIDGET_TYPE_SIGNATURE:
                continue
            elif w.field_type in (fitz.PDF_WIDGET_TYPE_COMBOBOX,):
                w.field_value = (w.choice_values or [""])[0]
            elif w.field_type in (fitz.PDF_WIDGET_TYPE_TEXT, fitz.PDF_WIDGET_TYPE_LISTBOX):
                _clear_value(page, w)
                continue
            else:
                continue
            w.update()


def list_fields(doc) -> list[dict]:
    out = []
    for pno, page in enumerate(doc):
        for w in page.widgets() or []:
            out.append({
                "page": pno, "xref": w.xref, "name": w.field_name, "type": w.field_type,
                "type_name": TYPE_LABELS.get(w.field_type, w.field_type_string),
                "value": w.field_value, "rect": fitz.Rect(w.rect),
            })
    return out


def has_form(doc) -> bool:
    try:
        return bool(doc.is_form_pdf)
    except Exception:  # noqa: BLE001
        return False


def _keeps_page(fn):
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


for _name in ("create_field", "widget_at", "find_widget", "set_value", "update_field"):
    globals()[_name] = _keeps_page(globals()[_name])
del _name
