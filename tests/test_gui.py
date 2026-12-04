"""Prueba de humo de la interfaz (sin pantalla)."""
import os
import sys

import pymupdf as fitz
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))


@pytest.fixture(scope="module")
def app():
    from PySide6.QtWidgets import QApplication
    a = QApplication.instance() or QApplication([])
    a.setOrganizationName("EditorPDF-pruebas")
    a.setApplicationName("EditorPDF-pruebas")
    return a


def test_main_window_open_edit_undo_save(app, tmp_path):
    from editorpdf.mainwindow import MainWindow
    from editorpdf.ops import annots as A
    from editorpdf.theme import theme
    theme().apply("dark")
    d = fitz.open()
    for i in range(3):
        d.new_page().insert_text((72, 80), f"Hoja {i + 1}", fontsize=14)
    path = str(tmp_path / "prueba.pdf")
    d.save(path)
    w = MainWindow()
    w.show()
    assert w.open_file(path)
    app.processEvents()
    tab = w.current_tab()
    assert tab.model.page_count == 3
    for name in ("highlight", "note", "ink", "rect", "edittext", "addtext", "editimage", "field_text", "select"):
        w.set_tool(name)
        app.processEvents()
    with tab.model.edit("Nota", pages=[0]):
        A.add_note(tab.model.doc.load_page(0), (100, 100), "Prueba")
    assert tab.model.modified and tab.model.can_undo()
    w.page_action("rotate_right", [1])
    assert tab.model.doc[1].rotation == 90
    w.undo()
    assert tab.model.doc[1].rotation == 0
    w.redo()
    assert w.save()
    assert not tab.model.modified
    saved = fitz.open(path)
    assert saved[1].rotation == 90 and len(list(saved[0].annots())) == 1
    theme().apply("light")
    tab.model.set_modified(False)
    w.close()


def _type(app, view, *items):
    """Pulsa teclas como lo haría el usuario: el evento llega al widget con el foco (el visor)."""
    from PySide6.QtCore import QEvent, Qt
    from PySide6.QtGui import QKeyEvent
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication
    for it in items:
        target = QApplication.focusWidget() or view
        if isinstance(it, str):
            for ch in it:
                if ch == " ":
                    QTest.keyClick(target, Qt.Key_Space)
                elif ch.isascii():
                    QTest.keyClick(target, ch)
                else:
                    app.sendEvent(target, QKeyEvent(QEvent.KeyPress, 0, Qt.NoModifier, ch))
        else:
            key, mods = it if isinstance(it, tuple) else (it, Qt.NoModifier)
            QTest.keyClick(target, key, mods)
        app.processEvents()


def _click_pdf(app, view, page, x, y):
    from PySide6.QtCore import QPoint, Qt
    from PySide6.QtTest import QTest
    loc = view.pdf_point_to_local(page, fitz.Point(x, y))
    view.ensure_visible_rect(page, view.pdf_rect_to_local(page, fitz.Rect(x - 5, y - 5, x + 5, y + 5)), 40)
    app.processEvents()
    p = view.local_to_viewport(page, view.pdf_point_to_local(page, fitz.Point(x, y)))
    QTest.mouseClick(view.viewport(), Qt.LeftButton, Qt.NoModifier, QPoint(int(p.x()), int(p.y())))
    app.processEvents()
    assert loc is not None


def test_typing_in_inline_editors(app, tmp_path):
    """Espacios, flechas, Inicio/Fin, retroceso, clic dentro y Ctrl+B en todos los editores incrustados."""
    from PySide6.QtCore import QPoint, Qt
    from PySide6.QtTest import QTest
    from editorpdf.mainwindow import MainWindow
    from editorpdf.ops import forms as F
    d = fitz.open()
    p = d.new_page()
    p.insert_text((72, 100), "Hola mundo", fontsize=14, fontname="helv")
    F.create_field(p, "text", fitz.Rect(72, 300, 300, 325))
    path = str(tmp_path / "escribir.pdf")
    d.save(path)
    w = MainWindow()
    w.resize(1200, 850)
    w.show()
    assert w.open_file(path)
    app.processEvents()
    tab = w.current_tab()
    view = tab.view

    # editar texto existente
    w.set_tool("edittext")
    _click_pdf(app, view, 0, 100, 96)
    tool = view.tool
    assert tool.editor is not None
    _type(app, view, Qt.Key_End, " querido", Qt.Key_Left, Qt.Key_Left, Qt.Key_Backspace, "í",
          Qt.Key_Home, "¡", Qt.Key_End, " !")
    assert tool.editor.toPlainText() == "¡Hola mundo querído !"
    assert view.current_page() == 0
    # un clic dentro del editor mueve el cursor y no lo cierra
    r = tool.proxy.sceneBoundingRect()
    QTest.mouseClick(view.viewport(), Qt.LeftButton, Qt.NoModifier, view.mapFromScene(r.left() + 2, r.center().y()))
    app.processEvents()
    assert tool.editor is not None and tool.editor.textCursor().position() <= 1
    # Ctrl+A y Ctrl+B dentro del editor
    _type(app, view, (Qt.Key_A, Qt.ControlModifier), (Qt.Key_B, Qt.ControlModifier))
    assert tool.editor.currentCharFormat().font().bold()
    _type(app, view, (Qt.Key_Return, Qt.ControlModifier))
    assert tool.editor is None
    page_text = tab.model.doc.load_page(0).get_text(flags=0).replace("\n", " ")
    assert "¡Hola mundo querído !" in page_text

    # añadir texto
    w.set_tool("addtext")
    _click_pdf(app, view, 0, 100, 200)
    ed = view.tool.editor
    _type(app, view, "Uno dos", Qt.Key_Left, Qt.Key_Left, Qt.Key_Left, Qt.Key_Delete, "D")
    assert ed.toPlainText() == "Uno Dos"
    _type(app, view, (Qt.Key_Return, Qt.ControlModifier))
    assert "Uno Dos" in tab.model.doc.load_page(0).get_text()

    # cuadro de texto (comentario)
    w.set_tool("freetext")
    _click_pdf(app, view, 0, 350, 200)
    ed = view.tool.editor
    _type(app, view, "caja de texto")
    assert ed.toPlainText() == "caja de texto"
    _type(app, view, (Qt.Key_Return, Qt.ControlModifier))

    # campo de formulario
    w.set_tool("select")
    _click_pdf(app, view, 0, 150, 312)
    assert view.tool._field_proxy is not None
    _type(app, view, "Ana García", Qt.Key_Return)
    values = {f["name"]: f["value"] for f in F.list_fields(tab.model.doc)}
    assert values["Texto1"] == "Ana García"

    # sin editor abierto, la barra espaciadora sigue sirviendo para desplazar (mano temporal)
    QTest.keyPress(view, Qt.Key_Space)
    assert view._space_down
    QTest.keyRelease(view, Qt.Key_Space)
    assert not view._space_down
    assert QPoint is not None
    tab.model.set_modified(False)
    w.close()


def _drag(app, view, a, b, steps=6, mods=None, check=None):
    """Arrastra con el botón izquierdo entre dos puntos del visor (coordenadas del viewport)."""
    from PySide6.QtCore import QEvent, QPointF, Qt
    from PySide6.QtGui import QMouseEvent
    from PySide6.QtTest import QTest
    mods = Qt.NoModifier if mods is None else mods
    a, b = QPointF(a), QPointF(b)
    QTest.mousePress(view.viewport(), Qt.LeftButton, mods, a.toPoint())
    for i in range(1, steps + 1):
        pt = QPointF(a.x() + (b.x() - a.x()) * i / steps, a.y() + (b.y() - a.y()) * i / steps)
        app.sendEvent(view.viewport(), QMouseEvent(QEvent.MouseMove, pt, QPointF(view.viewport().mapToGlobal(pt.toPoint())),
                                                   Qt.NoButton, Qt.LeftButton, mods))
    if check is not None:
        check()
    QTest.mouseRelease(view.viewport(), Qt.LeftButton, mods, b.toPoint())
    app.processEvents()


def test_edit_paragraph_keeps_size_and_moves(app, tmp_path):
    """Escribir mucho texto no reduce la letra y el párrafo se puede mover y ensanchar."""
    from PySide6.QtCore import QPointF, Qt
    from editorpdf.mainwindow import MainWindow
    d = fitz.open()
    p = d.new_page()
    p.insert_text((72, 100), "Título", fontsize=24, fontname="helv")
    p.insert_textbox(fitz.Rect(72, 140, 400, 220), "Párrafo de prueba con letra de once puntos.",
                     fontsize=11, fontname="helv")
    path = str(tmp_path / "mover.pdf")
    d.save(path)
    w = MainWindow()
    w.resize(1200, 900)
    w.show()
    assert w.open_file(path)
    app.processEvents()
    tab = w.current_tab()
    view = tab.view

    def sizes():
        pg = tab.model.doc.load_page(0)
        return sorted({round(s["size"], 1) for b in pg.get_text("dict")["blocks"]
                       for ln in b["lines"] for s in ln["spans"]})

    def blocks():
        pg = tab.model.doc.load_page(0)
        return [fitz.Rect(b["bbox"]) for b in pg.get_text("dict")["blocks"]]

    w.set_tool("edittext")
    # borrar todo el título y escribir un texto mucho más largo: sigue a 24 pt
    _click_pdf(app, view, 0, 90, 92)
    _type(app, view, (Qt.Key_A, Qt.ControlModifier), Qt.Key_Delete, "Un titulo bastante mas largo que antes")
    _type(app, view, (Qt.Key_Return, Qt.ControlModifier))
    # añadir varias frases al párrafo: sigue a 11 pt aunque ocupe más líneas
    _click_pdf(app, view, 0, 100, 150)
    _type(app, view, (Qt.Key_End, Qt.ControlModifier),
          " Mas texto anadido al final para que ocupe varias lineas." * 4,
          (Qt.Key_Return, Qt.ControlModifier))
    assert sizes() == [11.0, 24.0]
    assert "anadido al final" in tab.model.doc.load_page(0).get_text(flags=0)

    # mover el párrafo arrastrándolo directamente
    para = [b for b in blocks() if b.y0 > 120][0]
    a = view.local_to_viewport(0, view.pdf_point_to_local(0, fitz.Point(para.x0 + 20, para.y0 + 6)))
    _drag(app, view, a, a + QPointF(0, 300))
    moved = [b for b in blocks() if b.y0 > 120][0]
    assert moved.y0 > para.y0 + 100
    assert sizes() == [11.0, 24.0]

    # abrir el título, moverlo con el asa «Mover» y estrecharlo con el borde derecho
    _click_pdf(app, view, 0, 90, 92)
    tool = view.tool
    mv, wd = tool._handles
    c = QPointF(view.mapFromScene(mv.sceneBoundingRect().center()))
    _drag(app, view, c, c + QPointF(0, 120))
    assert tool.editor is not None
    w0 = tool.editor.width()
    c = QPointF(view.mapFromScene(wd.sceneBoundingRect().center()))
    _drag(app, view, c, c - QPointF(100, 0))
    assert tool.editor.width() < w0
    _type(app, view, (Qt.Key_Return, Qt.ControlModifier))
    title = [b for b in blocks() if b.y0 < 300 and b.height > 20]
    assert title and title[0].y0 > 110
    assert sizes() == [11.0, 24.0]
    tab.model.set_modified(False)
    w.close()


def test_move_paragraph_snaps_to_guides(app, tmp_path):
    """Al mover un párrafo, las guías lo alinean con el de encima; con Mayús se mueve en línea recta."""
    from PySide6.QtCore import QPointF, Qt
    from editorpdf.mainwindow import MainWindow
    d = fitz.open()
    p = d.new_page()
    p.insert_text((72, 100), "Primer parrafo alineado a la izquierda", fontsize=12, fontname="helv")
    p.insert_text((150, 300), "Segundo parrafo algo desplazado", fontsize=12, fontname="helv")
    path = str(tmp_path / "guias.pdf")
    d.save(path)
    w = MainWindow()
    w.resize(1200, 900)
    w.show()
    assert w.open_file(path)
    app.processEvents()
    tab = w.current_tab()
    view = tab.view
    w.set_tool("edittext")

    def blocks():
        pg = tab.model.doc.load_page(0)
        return sorted((fitz.Rect(b[:4]) for b in pg.get_text("blocks")), key=lambda r: r.y0)

    first, second = blocks()
    # arrastrar el segundo hacia la izquierda, soltando a unos 3 puntos del borde del primero
    a = view.local_to_viewport(0, view.pdf_point_to_local(0, fitz.Point(second.x0 + 10, second.y0 + 5)))
    dx = (first.x0 + 3 - second.x0) * view.zoom
    seen = {}

    def guides_visible():
        seen["n"] = sum(1 for ln in view.tool._drag["guides"].lines if ln.isVisible())

    _drag(app, view, a, a + QPointF(dx, -40 * view.zoom), check=guides_visible)
    assert seen["n"] >= 1
    assert view.tool._drag is None
    moved = blocks()[1]
    assert abs(moved.x0 - first.x0) < 0.6
    # con Mayús: un arrastre casi vertical no cambia la posición horizontal
    a = view.local_to_viewport(0, view.pdf_point_to_local(0, fitz.Point(moved.x0 + 10, moved.y0 + 5)))
    _drag(app, view, a, a + QPointF(13 * view.zoom, 150 * view.zoom), mods=Qt.ShiftModifier)
    final = blocks()[1]
    assert abs(final.x0 - moved.x0) < 0.6
    assert final.y0 > moved.y0 + 100
    tab.model.set_modified(False)
    w.close()


def test_select_align_nudge_and_delete_paragraphs(app, tmp_path):
    """Selección de varios párrafos: alinear, repartir, mover con flechas, deshacer y borrar."""
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    from editorpdf.mainwindow import MainWindow
    d = fitz.open()
    p = d.new_page()
    p.insert_text((72, 100), "Primero", fontsize=12, fontname="helv")
    p.insert_text((90, 160), "Segundo bloque", fontsize=12, fontname="helv")
    p.insert_text((110, 300), "Tercero", fontsize=12, fontname="helv")
    path = str(tmp_path / "seleccion.pdf")
    d.save(path)
    w = MainWindow()
    w.resize(1200, 900)
    w.show()
    assert w.open_file(path)
    app.processEvents()
    tab = w.current_tab()
    view = tab.view
    w.set_tool("edittext")
    tool = view.tool

    def blocks():
        return sorted((fitz.Rect(b[:4]) for b in tab.model.doc.load_page(0).get_text("blocks")), key=lambda r: r.y0)

    def vp(x, y):
        return view.local_to_viewport(0, view.pdf_point_to_local(0, fitz.Point(x, y))).toPoint()

    QTest.mouseClick(view.viewport(), Qt.LeftButton, Qt.ControlModifier, vp(80, 96))
    QTest.mouseClick(view.viewport(), Qt.LeftButton, Qt.ControlModifier, vp(120, 156))
    app.processEvents()
    assert len(tool._sel) == 2 and tool.align_bar.isVisible()
    tool.align("left")
    b = blocks()
    assert abs(b[0].x0 - b[1].x0) < 0.6
    QTest.keyClick(view, Qt.Key_A, Qt.ControlModifier)
    assert len(tool._sel) == 3
    tool.align("vdist")
    b = blocks()
    assert abs((b[1].y0 - b[0].y1) - (b[2].y0 - b[1].y1)) < 1.0
    before = blocks()
    for _ in range(2):
        QTest.keyClick(view, Qt.Key_Right, Qt.ShiftModifier)
    tool._flush_nudge()
    after = blocks()
    assert all(abs(a.x0 - (o.x0 + 20)) < 0.6 for a, o in zip(after, before))
    w.undo()
    assert all(abs(a.x0 - o.x0) < 0.6 for a, o in zip(blocks(), before))
    QTest.mouseClick(view.viewport(), Qt.LeftButton, Qt.ControlModifier, vp(before[0].x0 + 5, before[0].y0 + 6))
    QTest.keyClick(view, Qt.Key_Delete)
    assert len(blocks()) == 2
    tab.model.set_modified(False)
    w.close()


def test_rulers_grid_and_spell(app, tmp_path):
    """Reglas, cuadrícula y corrector ortográfico."""
    import time
    from editorpdf.mainwindow import MainWindow
    from editorpdf.spell import SPELL
    d = fitz.open()
    d.new_page().insert_text((72, 100), "Hola", fontsize=12)
    path = str(tmp_path / "reglas.pdf")
    d.save(path)
    w = MainWindow()
    w.show()
    assert w.open_file(path)
    view = w.current_tab().view
    w.set_rulers(True)
    w.set_grid(True)
    assert view.rulers_visible and view._hruler.isVisible() and view.grid_visible
    view.viewport().grab()
    w.set_rulers(False)
    w.set_grid(False)
    assert not view._hruler.isVisible()
    SPELL.start()
    for _ in range(100):
        if SPELL.available:
            break
        time.sleep(0.05)
    assert SPELL.available
    assert SPELL.is_correct("prácticas") and SPELL.is_correct("CIFP")
    assert not SPELL.is_correct("pracitcas")
    assert "practicas" in SPELL.suggestions("pracitcas")
    w.current_tab().model.set_modified(False)
    w.close()
