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
