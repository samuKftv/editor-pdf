"""Autocomprobación del ejecutable empaquetado (``EditorPDF.exe --self-test=resultado.txt``).

Verifica que todos los módulos y recursos se han incluido y que las funciones principales responden.
Se usa en la compilación automática; no muestra ninguna ventana."""
from __future__ import annotations

import os
import tempfile
import traceback


def run(out_path: str) -> int:
    lines: list[str] = []
    ok = True

    def check(name, fn):
        nonlocal ok
        try:
            res = fn()
            lines.append(f"OK    {name}{': ' + str(res) if res is not None else ''}")
        except Exception:  # noqa: BLE001
            ok = False
            lines.append(f"FALLO {name}\n{traceback.format_exc()}")

    tmp = tempfile.mkdtemp()
    import pymupdf as fitz

    def make_pdf():
        d = fitz.open()
        p = d.new_page()
        p.insert_text((72, 100), "Prueba de autocomprobación ÁÉÍÓÚ ñ", fontsize=14)
        path = os.path.join(tmp, "a.pdf")
        d.save(path)
        return path

    pdf = make_pdf()
    data = open(pdf, "rb").read()

    def gui():
        from PySide6.QtWidgets import QApplication
        from .mainwindow import MainWindow
        app = QApplication.instance()
        w = MainWindow()
        w.open_file(pdf)
        app.processEvents()
        n = w.tabs.count()
        w.current_tab().model.set_modified(False)
        w.close()
        return f"pestañas={n}"

    def ocr():
        from .ops import ocr as O
        from .settings import tessdata_dir
        d = fitz.open()
        p = d.new_page()
        p.insert_text((72, 100), "Hola mundo", fontsize=28)
        pix = p.get_pixmap(dpi=150)
        img = fitz.open()
        ip = img.new_page(width=p.rect.width, height=p.rect.height)
        ip.insert_image(ip.rect, stream=pix.tobytes("png"))
        out, done, skipped = O.ocr_document(img.tobytes(), [0], "spa", 150, False)
        txt = fitz.open(stream=out, filetype="pdf")[0].get_text().strip()
        assert "Hola" in txt, txt
        return f"{tessdata_dir()} -> {txt!r}"

    def word():
        from .ops.convert import pdf_to_word
        out = os.path.join(tmp, "a.docx")
        pdf_to_word(data, out)
        return os.path.getsize(out)

    def excel():
        from .ops.convert import excel_from_bytes
        out = os.path.join(tmp, "a.xlsx")
        excel_from_bytes(data, [0], out)
        return os.path.getsize(out)

    def sign():
        from .ops import sign as S
        pfx = os.path.join(tmp, "c.pfx")
        S.create_self_signed(pfx, "1234", "Prueba", "prueba@example.com", "Prueba")
        out = os.path.join(tmp, "firmado.pdf")
        S.sign_pdf(data, out, pfx, "1234", rect=fitz.Rect(72, 200, 272, 260), reason="Prueba")
        res = S.verify_signatures(open(out, "rb").read())
        assert res and res[0].get("intact"), res
        return f"{len(res)} firma(s)"

    def worker():
        from .workers import _child
        import multiprocessing as mp
        ctx = mp.get_context("spawn")
        q = ctx.Queue()
        p = ctx.Process(target=_child, args=("editorpdf.ops.convert.excel_from_bytes",
                                             (data, [0], os.path.join(tmp, "b.xlsx")), {}, q), daemon=True)
        p.start()
        msg = q.get(timeout=120)
        p.join(10)
        assert msg[0] == "done", msg
        return "proceso auxiliar correcto"

    check("interfaz", gui)
    check("ocr", ocr)
    check("word", word)
    check("excel", excel)
    check("firma digital", sign)
    check("proceso auxiliar", worker)
    lines.append("RESULTADO: " + ("CORRECTO" if ok else "CON ERRORES"))
    with open(out_path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")
    return 0 if ok else 1
