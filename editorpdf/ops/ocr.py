"""Reconocimiento óptico de caracteres (OCR) sin conexión con Tesseract (integrado en MuPDF)."""
from __future__ import annotations

import os

import pymupdf as fitz

from ..settings import tessdata_dir

LANGUAGES = [
    ("spa", "Español"),
    ("eng", "Inglés"),
    ("spa+eng", "Español + Inglés"),
]


class OcrError(Exception):
    pass


def available_languages() -> list[tuple[str, str]]:
    td = tessdata_dir()
    have = {os.path.splitext(f)[0] for f in os.listdir(td)} if os.path.isdir(td) else set()
    out = []
    for code, label in LANGUAGES:
        if all(c in have for c in code.split("+")):
            out.append((code, label))
    return out


def _check(language: str):
    td = tessdata_dir()
    for code in language.split("+"):
        if not os.path.isfile(os.path.join(td, f"{code}.traineddata")):
            raise OcrError(f"Falta el idioma de OCR «{code}» en {td}.")
    return td


def page_has_text(page: fitz.Page, min_chars: int = 20) -> bool:
    try:
        return len(page.get_text("text").strip()) >= min_chars
    except Exception:  # noqa: BLE001
        return False


def ocr_page_overlay(page: fitz.Page, language: str = "spa", dpi: int = 300):
    """Añade a la página una capa de texto invisible (el aspecto no cambia)."""
    td = _check(language)
    rot = page.rotation
    if rot:
        page.set_rotation(0)
    try:
        pix = page.get_pixmap(dpi=dpi, alpha=False, annots=False)
        try:
            data = pix.pdfocr_tobytes(language=language, tessdata=td)
        except Exception as exc:  # noqa: BLE001
            raise OcrError(f"Error de OCR: {exc}") from exc
        ocr_doc = fitz.open("pdf", data)
        op = ocr_doc[0]
        for img in op.get_images(full=True):
            try:
                op.delete_image(img[0])
            except Exception:  # noqa: BLE001
                pass
        page.show_pdf_page(page.rect, ocr_doc, 0, keep_proportion=False)
        ocr_doc.close()
    finally:
        if rot:
            page.set_rotation(rot)


def ocr_document(pdf_bytes: bytes, pages: list[int], language: str = "spa", dpi: int = 300,
                 skip_with_text: bool = True, progress=None, cancelled=None) -> tuple[bytes, int, int]:
    """OCR de varias páginas sobre una copia. Devuelve (bytes, procesadas, omitidas)."""
    _check(language)
    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    done = skipped = 0
    try:
        for k, pno in enumerate(pages):
            if cancelled is not None and cancelled():
                raise OcrError("Cancelado")
            page = doc.load_page(pno)
            if skip_with_text and page_has_text(page):
                skipped += 1
            else:
                ocr_page_overlay(page, language, dpi)
                done += 1
            if progress is not None:
                progress(k + 1, len(pages))
        return doc.tobytes(garbage=3, deflate=True), done, skipped
    finally:
        doc.close()


def ocr_region(page: fitz.Page, rect: fitz.Rect, language: str = "spa", dpi: int = 300) -> str:
    """Reconoce el texto de una zona (rect sin rotar) y lo devuelve."""
    td = _check(language)
    rot = page.rotation
    if rot:
        page.set_rotation(0)
    try:
        pix = page.get_pixmap(dpi=dpi, clip=rect, alpha=False)
        data = pix.pdfocr_tobytes(language=language, tessdata=td)
        tmp = fitz.open("pdf", data)
        text = tmp[0].get_text("text")
        tmp.close()
        return text.strip()
    finally:
        if rot:
            page.set_rotation(rot)
