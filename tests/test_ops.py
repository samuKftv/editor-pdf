"""Pruebas de las operaciones sobre PDF (sin interfaz)."""
import os
import sys

import pymupdf as fitz
import pytest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from editorpdf.ops import annots as A  # noqa: E402
from editorpdf.ops import forms as F  # noqa: E402
from editorpdf.ops import images as IM  # noqa: E402
from editorpdf.ops import pages as P  # noqa: E402


def make_doc(n=3, text="Página"):
    d = fitz.open()
    for i in range(n):
        p = d.new_page()
        p.insert_text((72, 80), f"{text} {i + 1}", fontsize=14)
    return d


def png_bytes(w=40, h=30):
    pix = fitz.Pixmap(fitz.csRGB, fitz.IRect(0, 0, w, h), 0)
    pix.clear_with(200)
    return pix.tobytes("png")


# ------------------------------------------------------------------ páginas
def test_parse_and_format_ranges():
    assert P.parse_ranges("1-3, 5", 10) == [0, 1, 2, 4]
    assert P.parse_ranges("8-", 10) == [7, 8, 9]
    assert P.format_ranges([0, 1, 2, 4]) == "1-3, 5"
    with pytest.raises(ValueError):
        P.parse_ranges("", 5)


def test_rotate_delete_duplicate_move():
    d = make_doc(4)
    P.rotate_pages(d, [0, 2], 90)
    assert [p.rotation for p in d] == [90, 0, 90, 0]
    P.duplicate_pages(d, [1])
    assert d.page_count == 5
    P.delete_pages(d, [0])
    assert d.page_count == 4
    new = P.move_pages(d, [3], 0)
    assert new == [0]
    assert "Página 4" in d[0].get_text()


def test_extract_split_merge(tmp_path):
    d = make_doc(5)
    data = P.extract_pages(d, [1, 3])
    e = fitz.open(stream=data, filetype="pdf")
    assert e.page_count == 2 and "Página 2" in e[0].get_text()
    paths = P.split_document(d, "every", 2, str(tmp_path), "doc")
    assert len(paths) == 3
    merged = fitz.open(stream=P.merge_files(paths), filetype="pdf")
    assert merged.page_count == 5
    assert len(merged.get_toc()) == 3


def test_images_to_pdf_and_insert(tmp_path):
    img = tmp_path / "a.png"
    img.write_bytes(png_bytes())
    data = P.images_to_pdf([str(img), str(img)], "A4", 20)
    d = fitz.open(stream=data, filetype="pdf")
    assert d.page_count == 2
    base = make_doc(2)
    n = P.insert_from_file(base, str(img), 1)
    assert n == 1 and base.page_count == 3


def test_numbers_watermark_crop():
    d = make_doc(3)
    P.add_page_numbers(d, [0, 1, 2])
    assert "Página 2 de 3" in d[1].get_text()
    P.add_watermark(d, [0], "BORRADOR")
    assert "BORRADOR" in d[0].get_text()
    P.crop_pages(d, [0], fitz.Rect(50, 50, 400, 500))
    assert abs(d[0].cropbox.width - 350) < 1
    P.reset_crop(d, [0])
    assert abs(d[0].cropbox.width - d[0].mediabox.width) < 1


# ------------------------------------------------------------------ comentarios
def test_annotations_lifecycle():
    d = make_doc(1)
    page = d[0]
    quads = page.search_for("Página 1", quads=True)
    hl = A.add_markup(page, fitz.PDF_ANNOT_HIGHLIGHT, quads, (1, 1, 0))
    note = A.add_note(page, (300, 100), "Hola ñ")
    rect = A.add_shape(page, "rect", fitz.Rect(100, 200, 200, 260))
    ink = A.add_ink(page, [[(100, 300), (150, 320), (200, 300)]])
    ft = A.add_freetext(page, fitz.Rect(100, 400, 300, 430), "Texto libre")
    stamp = A.add_image_stamp(page, fitz.Rect(300, 500, 400, 540), png_bytes())
    xrefs = [a.xref for a in (hl, note, rect, ink, ft, stamp)]
    assert len(list(d.load_page(0).annots())) == 6
    # buscar con una página creada al vuelo (la referencia débil no debe romperse)
    found = A.find_annot(d.load_page(0), rect.xref)
    assert found is not None and abs(found.rect.x0 - 100) < 3
    moved = A.transform_annot(d.load_page(0), rect.xref, fitz.Rect(150, 250, 250, 310))
    assert moved is not None and abs(moved.rect.y0 - 250) < 3
    moved_ink = A.transform_annot(d.load_page(0), ink.xref, fitz.Rect(100, 600, 200, 640))
    assert moved_ink is not None and moved_ink.rect.y0 > 580
    A.set_props(d.load_page(0), rect.xref, stroke=(0, 0, 1), width=3)
    assert A.delete_annot(d.load_page(0), note.xref)
    assert len(list(d.load_page(0).annots())) == 5
    lst = A.list_annotations(d)
    assert len(lst) == 5
    A.flatten(d, annots=True, widgets=False)
    assert not list(d.load_page(0).annots())
    assert "Texto libre" in d[0].get_text()
    assert xrefs  # evita aviso de variable sin uso


# ------------------------------------------------------------------ formularios
def test_forms_create_fill_flatten():
    d = fitz.open()
    page = d.new_page()
    t = F.create_field(page, "text", fitz.Rect(100, 100, 300, 125))
    c = F.create_field(page, "checkbox", fitz.Rect(100, 150, 115, 165))
    r1 = F.create_field(page, "radio", fitz.Rect(100, 200, 115, 215), radio_group="G")
    r2 = F.create_field(page, "radio", fitz.Rect(130, 200, 145, 215), radio_group="G")
    F.create_field(page, "combo", fitz.Rect(100, 250, 300, 275), options=["A", "B"])
    F.create_field(page, "signature", fitz.Rect(100, 300, 300, 360))
    assert F.has_form(d)
    F.set_value(d.load_page(0), t.xref, "Hola ñandú")
    F.set_value(d.load_page(0), c.xref, True)
    F.set_value(d.load_page(0), r2.xref, True)
    vals = {f["name"]: f["value"] for f in F.list_fields(d)}
    assert vals["Texto1"] == "Hola ñandú"
    on = [w for w in d.load_page(0).widgets() if w.field_name == "G" and w.field_value not in (False, "Off", "")]
    assert len(on) == 1 and on[0].xref == r2.xref
    assert r1.xref != r2.xref
    F.reset_form(d)
    assert [f["value"] for f in F.list_fields(d) if f["name"] == "Texto1"] == [""]
    A.flatten(d, annots=False, widgets=True)
    assert not list(d.load_page(0).widgets())


# ------------------------------------------------------------------ imágenes
def test_image_move_and_delete():
    d = fitz.open()
    page = d.new_page()
    data = png_bytes(60, 60)
    page.insert_image(fitz.Rect(100, 100, 160, 160), stream=data)
    page.insert_image(fitz.Rect(300, 100, 360, 160), stream=data)
    page = d.load_page(0)
    im = IM.image_at(page, fitz.Point(130, 130))
    assert im is not None
    IM.move_image(page, im["xref"], im["bbox"], fitz.Rect(100, 400, 160, 460))
    boxes = sorted((round(i["bbox"].x0), round(i["bbox"].y0)) for i in IM.page_images(d.load_page(0)))
    assert boxes == [(100, 400), (300, 100)]
    page = d.load_page(0)
    im = IM.image_at(page, fitz.Point(330, 130))
    IM.delete_image(page, im["xref"], im["bbox"])
    boxes = [(round(i["bbox"].x0), round(i["bbox"].y0)) for i in IM.page_images(d.load_page(0))]
    assert boxes == [(100, 400)]


# ------------------------------------------------------------------ texto
def test_edit_existing_text():
    from editorpdf.ops.fonts import FontResolver
    from editorpdf.ops import text as T
    d = fitz.open()
    p = d.new_page()
    p.insert_text((72, 100), "Texto original del documento", fontsize=12, fontname="helv")
    page = d.load_page(0)
    blk = T.block_at(page, fitz.Point(80, 96))
    assert blk is not None
    resolver = FontResolver(d)
    eb = T.extract_block(page, blk, resolver, 0)
    paragraphs = [[T.Run("Texto cambiado con eñe", eb.paragraphs[0][0].choice, eb.paragraphs[0][0].size)]]
    T.apply_block_edit(page, eb, paragraphs, resolver)
    txt = d.load_page(0).get_text()
    assert "Texto cambiado con eñe" in txt
    assert "original" not in txt


def test_search():
    from editorpdf.ops import text as T
    d = make_doc(3, "Buscar aquí")
    hits = T.search(d, "aquí")
    assert len(hits) == 3


# ------------------------------------------------------------------ firma digital
def test_sign_and_verify(tmp_path):
    from editorpdf.ops import sign as S
    pfx = str(tmp_path / "c.pfx")
    S.create_self_signed(pfx, "1234", "Ana Prueba", "ana@example.com", "Pruebas")
    info = S.certificate_info(pfx, "1234")
    assert info["name"] == "Ana Prueba"
    with pytest.raises(S.SignError):
        S.certificate_info(pfx, "mal")
    data = make_doc(1).tobytes()
    out = str(tmp_path / "firmado.pdf")
    S.sign_pdf(data, out, pfx, "1234", rect=fitz.Rect(300, 600, 520, 680), reason="Conforme", location="Madrid")
    res = S.verify_signatures(open(out, "rb").read())
    assert len(res) == 1 and res[0]["intact"]
    # una modificación posterior invalida la firma
    d = fitz.open(out)
    d[0].insert_text((72, 300), "cambio")
    tampered = d.tobytes(incremental=False)
    res2 = S.verify_signatures(tampered)
    assert not res2 or not res2[0]["intact"] or not res2[0]["covers_all"]


# ------------------------------------------------------------------ conversión
def test_convert_text_excel_word(tmp_path):
    from editorpdf.ops import convert as C
    d = fitz.open()
    p = d.new_page()
    y = 100
    for r in range(3):
        for c in range(3):
            p.draw_rect(fitz.Rect(72 + c * 100, y + r * 20, 172 + c * 100, y + 20 + r * 20), color=(0, 0, 0))
            p.insert_text((76 + c * 100, y + 14 + r * 20), f"C{r}{c}" if r else f"Cab{c}", fontsize=10)
    C.pdf_to_text(d, [0], str(tmp_path / "a.txt"))
    assert "Cab0" in (tmp_path / "a.txt").read_text(encoding="utf-8")
    n = C.excel_from_bytes(d.tobytes(), [0], str(tmp_path / "a.xlsx"))
    assert n >= 1
    C.pdf_to_word(d.tobytes(), str(tmp_path / "a.docx"))
    assert (tmp_path / "a.docx").stat().st_size > 1000
    imgs = C.images_from_bytes(d.tobytes(), [0], str(tmp_path), "pag", "png", 72)
    assert len(imgs) == 1 and os.path.isfile(imgs[0])


# ------------------------------------------------------------------ OCR
def test_ocr():
    from editorpdf.ops import ocr as O
    from editorpdf.settings import tessdata_dir
    if not os.path.isfile(os.path.join(tessdata_dir(), "spa.traineddata")):
        pytest.skip("Faltan los datos de OCR (python packaging/get_tessdata.py)")
    d = fitz.open()
    p = d.new_page()
    p.insert_text((72, 120), "Reconocimiento correcto", fontsize=26)
    pix = p.get_pixmap(dpi=150)
    scan = fitz.open()
    sp = scan.new_page(width=p.rect.width, height=p.rect.height)
    sp.insert_image(sp.rect, stream=pix.tobytes("png"))
    out, done, skipped = O.ocr_document(scan.tobytes(), [0], "spa", 200, True)
    assert done == 1 and skipped == 0
    assert "Reconocimiento" in fitz.open(stream=out, filetype="pdf")[0].get_text()
    txt = O.ocr_region(sp, fitz.Rect(60, 80, 500, 140), "spa", 200)
    assert "correcto" in txt


def test_replace_text_keeps_style():
    from editorpdf.ops import text as T
    from editorpdf.ops.fonts import FontResolver
    d = fitz.open()
    p = d.new_page()
    p.insert_text((72, 100), "Tutor: Juan. Juan revisa.", fontsize=12, fontname="helv")
    p.insert_textbox(fitz.Rect(72, 130, 400, 200), "Juan Pérez completó las prácticas.", fontsize=10, fontname="tiro")
    r = FontResolver(d)
    hits = T.search(d, "Juan")
    assert len(hits) == 3
    n, pages = T.replace_text(d, "Juan", "Ana", r, only=(hits[0][0], hits[0][1]))
    assert n == 1 and pages == [0]
    n, _ = T.replace_text(d, "Juan", "María", r)
    assert n == 2
    text = d[0].get_text(flags=0)
    assert "Juan" not in text and "María Pérez completó las prácticas." in text.replace("\n", " ")
    sizes = sorted({round(s["size"], 1) for b in d[0].get_text("dict")["blocks"] for ln in b["lines"]
                    for s in ln["spans"]})
    assert sizes == [10.0, 12.0]


def test_compare_documents():
    from editorpdf.ops.compare import compare_documents
    old = fitz.open()
    old.new_page().insert_text((72, 100), "La empresa Alfa acoge al alumno.", fontsize=11)
    new = fitz.open()
    new.new_page().insert_text((72, 100), "La empresa Beta acoge al alumno Juan.", fontsize=11)
    new.new_page().insert_text((72, 100), "Anexo", fontsize=11)
    out, st = compare_documents(old, new)
    assert st["pages"] == [0, 1] and st["changed"] >= 1 and st["added"] >= 1
    contents = [a.info["content"] for a in out[0].annots()]
    assert any("Antes: Alfa" in c for c in contents)
    assert len(list(out[1].annots())) == 1


def test_logo_stamp_render(tmp_path):
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from editorpdf.settings import resource_path
    from editorpdf.stamps import render_template
    png, w, h = render_template({"name": "x", "logo": resource_path("icons", "app.png"), "title": "Centro",
                                 "lines": ["Secretaría", "{fecha}"], "color": "#383089"}, "Ana")
    assert png[:4] == b"\x89PNG" and w > h > 10
