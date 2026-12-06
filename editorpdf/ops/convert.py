"""Conversiones: PDF a Word, imágenes, texto y Excel; Office a PDF."""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile

import pymupdf as fitz

_PLAIN = fitz.TEXTFLAGS_TEXT & ~fitz.TEXT_PRESERVE_LIGATURES  # «ﬁ» -> «fi»


class ConvertError(Exception):
    pass


def pdf_to_word(pdf_bytes: bytes, out_path: str, pages: list[int] | None = None, cancelled=None):
    try:
        from pdf2docx import Converter
    except Exception as exc:  # noqa: BLE001
        raise ConvertError("El módulo de conversión a Word no está disponible.") from exc
    import logging
    logging.getLogger("pdf2docx").setLevel(logging.ERROR)
    fd, tmp_pdf = tempfile.mkstemp(suffix=".pdf")
    os.close(fd)
    try:
        with open(tmp_pdf, "wb") as fh:
            fh.write(pdf_bytes)
        cv = Converter(tmp_pdf)
        try:
            cv.convert(out_path, pages=pages if pages else None, multi_processing=False)
        finally:
            cv.close()
    except Exception as exc:  # noqa: BLE001
        raise ConvertError(f"No se pudo convertir a Word:\n{exc}") from exc
    finally:
        try:
            os.remove(tmp_pdf)
        except OSError:
            pass
    return out_path


def pdf_to_images(doc: fitz.Document, pages: list[int], out_dir: str, base: str, fmt: str = "png",
                  dpi: int = 150, progress=None, cancelled=None) -> list[str]:
    paths = []
    width = len(str(max(pages) + 1)) if pages else 1
    for k, pno in enumerate(pages):
        if cancelled is not None and cancelled():
            break
        page = doc.load_page(pno)
        pix = page.get_pixmap(dpi=dpi, alpha=False)
        ext = "jpg" if fmt.lower() in ("jpg", "jpeg") else fmt.lower()
        path = os.path.join(out_dir, f"{base}_pag{str(pno + 1).zfill(width)}.{ext}")
        if ext == "jpg":
            pix.save(path, jpg_quality=92)
        else:
            pix.save(path)
        paths.append(path)
        if progress:
            progress(k + 1, len(pages))
    return paths


def pdf_to_text(doc: fitz.Document, pages: list[int], out_path: str, layout: bool = False):
    parts = []
    for pno in pages:
        page = doc.load_page(pno)
        if layout:
            try:
                txt = page.get_text("text", sort=True, flags=_PLAIN)
            except Exception:  # noqa: BLE001
                txt = page.get_text("text", flags=_PLAIN)
        else:
            txt = page.get_text("text", flags=_PLAIN)
        parts.append(txt)
    with open(out_path, "w", encoding="utf-8") as fh:
        fh.write("\n\f\n".join(parts))
    return out_path


def pdf_to_excel(doc: fitz.Document, pages: list[int], out_path: str, progress=None) -> int:
    try:
        from openpyxl import Workbook
        from openpyxl.styles import Alignment, Font, PatternFill
        from openpyxl.utils import get_column_letter
    except Exception as exc:  # noqa: BLE001
        raise ConvertError("El módulo de Excel no está disponible.") from exc
    wb = Workbook()
    wb.remove(wb.active)
    count = 0
    for k, pno in enumerate(pages):
        page = doc.load_page(pno)
        try:
            tables = page.find_tables()
        except Exception:  # noqa: BLE001
            tables = []
        for ti, table in enumerate(getattr(tables, "tables", tables) or []):
            try:
                data = table.extract()
            except Exception:  # noqa: BLE001
                continue
            if not data:
                continue
            count += 1
            ws = wb.create_sheet(title=f"Pág{pno + 1}_T{ti + 1}"[:31])
            for r, row in enumerate(data, 1):
                for c, val in enumerate(row, 1):
                    v = (val or "").replace("\n", " ").strip()
                    num = _to_number(v)
                    cell = ws.cell(row=r, column=c, value=num if num is not None else v)
                    if r == 1:
                        cell.font = Font(bold=True)
                        cell.fill = PatternFill("solid", fgColor="DDE6F7")
                        cell.alignment = Alignment(wrap_text=True, vertical="center")
            for c in range(1, max(len(r) for r in data) + 1):
                width = max(len(str((row[c - 1] if c - 1 < len(row) else "") or "")) for row in data)
                ws.column_dimensions[get_column_letter(c)].width = max(8, min(60, width + 2))
        if progress:
            progress(k + 1, len(pages))
    if count == 0:
        # sin tablas detectadas: se exporta el texto por líneas
        ws = wb.create_sheet(title="Texto")
        r = 1
        for pno in pages:
            for line in doc.load_page(pno).get_text("text", flags=_PLAIN).splitlines():
                if line.strip():
                    ws.cell(row=r, column=1, value=line.strip())
                    r += 1
    wb.save(out_path)
    return count


def _to_number(v: str):
    s = v.replace("\u00a0", "").replace(" ", "")
    if not s or any(ch.isalpha() for ch in s.replace("e", "").replace("E", "")):
        return None
    s2 = s.replace("€", "").replace("%", "")
    # formato español 1.234,56
    if "," in s2 and s2.count(",") == 1 and ("." not in s2 or s2.rfind(".") < s2.rfind(",")):
        s2 = s2.replace(".", "").replace(",", ".")
    try:
        return float(s2) if ("." in s2) else int(s2)
    except ValueError:
        return None


# --------------------------------------------------------------------------- Office -> PDF
def _find_soffice() -> str | None:
    cands = [shutil.which("soffice"), shutil.which("libreoffice")]
    if sys.platform.startswith("win"):
        for base in (os.environ.get("ProgramFiles", r"C:\Program Files"),
                     os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")):
            cands.append(os.path.join(base, "LibreOffice", "program", "soffice.exe"))
    elif sys.platform == "darwin":
        for base in ("/Applications", os.path.expanduser("~/Applications")):
            cands.append(os.path.join(base, "LibreOffice.app", "Contents", "MacOS", "soffice"))
    for c in cands:
        if c and os.path.isfile(c):
            return c
    return None


def office_available() -> str | None:
    """'word' si hay Microsoft Office (Windows), 'libreoffice' si está instalado, o None."""
    if sys.platform.startswith("win"):
        try:
            import winreg
            winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, r"Word.Application")
            return "word"
        except Exception:  # noqa: BLE001
            pass
    if _find_soffice():
        return "libreoffice"
    return None


_PS_WORD = r"""
$ErrorActionPreference = 'Stop'
$in = $args[0]; $out = $args[1]; $ext = [System.IO.Path]::GetExtension($in).ToLower()
if ($ext -in '.doc','.docx','.rtf','.odt','.txt') {
  $app = New-Object -ComObject Word.Application; $app.Visible = $false; $app.DisplayAlerts = 0
  try { $d = $app.Documents.Open($in, $false, $true); $d.ExportAsFixedFormat($out, 17); $d.Close(0) } finally { $app.Quit() }
} elseif ($ext -in '.xls','.xlsx','.ods','.csv') {
  $app = New-Object -ComObject Excel.Application; $app.Visible = $false; $app.DisplayAlerts = $false
  try { $w = $app.Workbooks.Open($in, 0, $true); $w.ExportAsFixedFormat(0, $out); $w.Close($false) } finally { $app.Quit() }
} elseif ($ext -in '.ppt','.pptx','.odp') {
  $app = New-Object -ComObject PowerPoint.Application
  try { $p = $app.Presentations.Open($in, $true, $false, $false); $p.SaveAs($out, 32); $p.Close() } finally { $app.Quit() }
} else { throw "Formato no soportado" }
"""


def office_to_pdf(path: str, out_path: str):
    engine = office_available()
    if engine is None:
        if sys.platform == "darwin":
            raise ConvertError("Para convertir documentos de Office en Mac necesitas tener instalado LibreOffice "
                               "(gratuito, libreoffice.org) en la carpeta Aplicaciones.")
        raise ConvertError("Para convertir documentos de Office necesitas tener instalado Microsoft Office "
                           "o LibreOffice.")
    flags = 0x08000000 if sys.platform.startswith("win") else 0  # CREATE_NO_WINDOW
    if engine == "word":
        fd, script = tempfile.mkstemp(suffix=".ps1")
        os.close(fd)
        with open(script, "w", encoding="utf-8-sig") as fh:
            fh.write(_PS_WORD)
        try:
            res = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", script,
                                  os.path.abspath(path), os.path.abspath(out_path)],
                                 capture_output=True, text=True, timeout=300, creationflags=flags)
        finally:
            os.remove(script)
        if res.returncode != 0 or not os.path.isfile(out_path):
            raise ConvertError(f"Office no pudo convertir el archivo:\n{res.stderr.strip()[:500]}")
        return out_path
    soffice = _find_soffice()
    outdir = tempfile.mkdtemp()
    try:
        res = subprocess.run([soffice, "--headless", "--convert-to", "pdf", "--outdir", outdir, path],
                             capture_output=True, text=True, timeout=300, creationflags=flags)
        produced = os.path.join(outdir, os.path.splitext(os.path.basename(path))[0] + ".pdf")
        if not os.path.isfile(produced):
            raise ConvertError(f"LibreOffice no pudo convertir el archivo:\n{res.stderr.strip()[:500]}")
        shutil.move(produced, out_path)
        return out_path
    finally:
        shutil.rmtree(outdir, ignore_errors=True)


# --------------------------------------------------------------------------- envoltorios para otro proceso
def excel_from_bytes(pdf_bytes: bytes, pages: list[int], out_path: str, progress=None) -> int:
    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    try:
        return pdf_to_excel(doc, pages, out_path, progress=progress)
    finally:
        doc.close()


def images_from_bytes(pdf_bytes: bytes, pages: list[int], out_dir: str, base: str, fmt: str, dpi: int,
                      progress=None) -> list[str]:
    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    try:
        return pdf_to_images(doc, pages, out_dir, base, fmt, dpi, progress=progress)
    finally:
        doc.close()
