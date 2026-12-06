"""Ventana principal."""
from __future__ import annotations

import datetime as _dt
import os

import pymupdf as fitz
from PySide6.QtCore import QByteArray, QSize, Qt, QTimer, QUrl
from PySide6.QtGui import QAction, QActionGroup, QDesktopServices, QIcon, QImage, QKeySequence, QPainter
from PySide6.QtWidgets import (QApplication, QComboBox, QDialog, QFileDialog, QHBoxLayout,
                               QInputDialog, QLabel, QLineEdit, QMainWindow, QMenu, QMessageBox, QSplitter,
                               QStackedWidget, QTabWidget, QToolButton, QVBoxLayout, QWidget)

from . import APP_NAME, icons
from .platform import IS_MAC, SYSTEM_NAME, kb
from .dialogs import basic as D
from .dialogs import signatures as SD
from .doctab import DocumentTab
from .iconmap import ACTIONS as ICON_STYLE
from .iconmap import SECTIONS as SECTION_STYLE
from .document import IMAGE_EXTS, OPENABLE_EXTS, DocumentError, PasswordRequired, PdfDocument
from .ops import annots as A
from .ops import forms as F
from .ops import images as IM
from .ops import pages as P
from .ops import sign as S
from .ops import text as T
from .ops.fonts import SYSTEM_FONTS
from .settings import resource_path, settings
from .stamps import STAMPS, render_stamp
from .theme import theme
from .view import tools as TL
from .view.pdfview import ZOOM_STEPS
from .widgets.panels import CommentsPanel, OutlinePanel, SearchPanel, ThumbnailsPanel
from .widgets.properties import PropertiesPanel
from .widgets.taskbar import AppHeader, NavRail, TaskArea
from .widgets.welcome import WelcomeWidget
from .workers import MainThreadProgress, TaskCancelled, TaskError, run_in_process

PDF_FILTER = "Documentos PDF (*.pdf)"
OPEN_FILTER = ("Documentos compatibles (*.pdf *.xps *.oxps *.epub *.cbz *.png *.jpg *.jpeg *.tif *.tiff *.bmp "
               "*.gif *.webp);;Documentos PDF (*.pdf);;Imágenes (*.png *.jpg *.jpeg *.tif *.tiff *.bmp *.gif *.webp);;"
               "Todos los archivos (*.*)")

PROPS_KEY = {"highlight": "highlight", "underline": "underline", "strike": "strike", "squiggly": "squiggly",
             "note": "note", "ink": "ink", "rect": "shape", "ellipse": "shape", "line": "shape", "arrow": "shape",
             "freetext": "freetext", "addtext": "addtext", "whiteout": "whiteout"}


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(APP_NAME)
        self.setAcceptDrops(True)
        self.resize(1360, 860)
        self.current_tool = "select"
        self.a: dict[str, QAction] = {}
        self._doc_actions: list[QAction] = []
        self._build_actions()
        self._build_ui()
        self._build_tasks()
        if IS_MAC:
            self._build_mac_menubar()
        self._build_statusbar()
        self._restore_state()
        theme().changed.connect(self._on_theme)
        self._update_state()
        SYSTEM_FONTS.start()
        from .spell import SPELL
        SPELL.start()

    # =================================================================== acciones
    def act(self, key, text, icon=None, slot=None, shortcut=None, checkable=False, tip=None, doc=True):
        a = QAction(text, self)
        style = ICON_STYLE.get(key)
        if style:
            icon = style[0]
            a.setProperty("icon_tone", style[1])
        if icon:
            icons.bind(a, icon, f"tone:{style[1]}" if style else None)
            a.setProperty("icon_name", icon)
        if shortcut:
            if isinstance(shortcut, (list, tuple)):
                a.setShortcuts([QKeySequence(s) for s in shortcut])
            else:
                a.setShortcut(QKeySequence(shortcut))
        a.setCheckable(checkable)
        a.setToolTip(kb(tip or text.replace("…", "")))
        a.setStatusTip(kb(tip or ""))
        if slot is not None:
            a.triggered.connect(lambda checked=False, f=slot: f())
        self.addAction(a)
        self.a[key] = a
        if doc:
            self._doc_actions.append(a)
        return a

    def _build_actions(self):
        act = self.act
        # archivo
        act("new", "Nuevo", "file-plus-outline", self.new_blank, "Ctrl+N", tip="Nuevo PDF en blanco", doc=False)
        act("open", "Abrir", "folder-open-outline", self.open_dialog, "Ctrl+O", tip="Abrir un documento", doc=False)
        act("save", "Guardar", "content-save-outline", self.save, "Ctrl+S")
        act("save_as", "Guardar como…", "content-save-edit-outline", self.save_as, "Ctrl+Shift+S")
        act("print", "Imprimir…", "printer-outline", self.print_doc, "Ctrl+P")
        act("props", "Propiedades", "information-outline", self.doc_properties, "Ctrl+D",
            tip="Propiedades del documento")
        act("close", "Cerrar documento", "close", self.close_current, "Ctrl+W")
        act("settings", "Ajustes…", "cog-outline", self.open_settings, doc=False)
        act("about", f"Acerca de {APP_NAME}", "information-outline", lambda: D.about(self), doc=False)
        act("quit", "Salir", "exit-to-app", self.close, "Ctrl+Q", doc=False)
        act("undo", "Deshacer", "undo", self.undo, "Ctrl+Z")
        act("redo", "Rehacer", "redo", self.redo, ["Ctrl+Y", "Ctrl+Shift+Z"])
        act("theme_toggle", "Cambiar tema", "theme-light-dark", self.toggle_theme, doc=False,
            tip="Alternar tema claro / oscuro")
        # herramientas
        self.tool_group = QActionGroup(self)
        self.tool_group.setExclusionPolicy(QActionGroup.ExclusionPolicy.ExclusiveOptional)
        tools = [
            ("select", "Seleccionar", "cursor-default-outline", "Seleccionar texto, comentarios y rellenar campos"),
            ("hand", "Mano", "hand-back-right-outline", "Desplazarse arrastrando (o mantén pulsada la barra espaciadora)"),
            ("highlight", "Resaltar", "marker", "Resaltar texto"),
            ("underline", "Subrayar", "format-underline", "Subrayar texto"),
            ("strike", "Tachar", "format-strikethrough-variant", "Tachar texto"),
            ("squiggly", "Ondulado", "wave", "Subrayado ondulado"),
            ("note", "Nota", "comment-text-outline", "Añadir una nota adhesiva"),
            ("freetext", "Cuadro de texto", "form-textbox", "Añadir un cuadro de texto (comentario)"),
            ("ink", "Lápiz", "draw", "Dibujo a mano alzada"),
            ("rect", "Rectángulo", "square-outline", "Dibujar un rectángulo"),
            ("ellipse", "Elipse", "circle-outline", "Dibujar una elipse"),
            ("line", "Línea", "vector-line", "Dibujar una línea"),
            ("arrow", "Flecha", "arrow-top-right", "Dibujar una flecha"),
            ("edittext", "Editar texto", "text-box-edit-outline", "Modificar el texto existente del PDF"),
            ("addtext", "Añadir texto", "format-text", "Escribir texto nuevo en la página"),
            ("editimage", "Editar imágenes", "image-edit-outline", "Mover, redimensionar, sustituir o eliminar imágenes"),
            ("whiteout", "Tapar", "eraser", "Tapar una zona con un rectángulo de color (típex)"),
            ("field_text", "Campo de texto", "form-textbox", "Crear campo de texto"),
            ("field_checkbox", "Casilla", "checkbox-marked-outline", "Crear casilla de verificación"),
            ("field_radio", "Opción", "radiobox-marked", "Crear botón de opción"),
            ("field_combo", "Desplegable", "form-dropdown", "Crear lista desplegable"),
            ("field_list", "Lista", "form-select", "Crear cuadro de lista"),
            ("field_signature", "Campo de firma", "signature-freehand", "Crear campo para firma digital"),
        ]
        for key, text, ic, tip in tools:
            a = act(f"tool_{key}", text, ic, lambda k=key: self.set_tool(k), checkable=True, tip=tip)
            self.tool_group.addAction(a)
        self.a["tool_select"].setShortcut(QKeySequence("Ctrl+1"))
        self.a["tool_hand"].setShortcut(QKeySequence("Ctrl+2"))
        self.a["tool_select"].setChecked(True)
        # vista
        act("zoom_in", "Acercar", "magnify-plus-outline", lambda: self._view_call("zoom_in"), ["Ctrl++", "Ctrl+="])
        act("zoom_out", "Alejar", "magnify-minus-outline", lambda: self._view_call("zoom_out"), "Ctrl+-")
        act("fit_width", "Ajustar al ancho", "arrow-expand-horizontal", lambda: self._view_call("fit_width"), "Ctrl+0")
        act("fit_page", "Página completa", "fit-to-page-outline", lambda: self._view_call("fit_page"), "Ctrl+9")
        act("actual_size", "Tamaño real", "magnify", lambda: self._view_call("set_zoom", 1.0), "Ctrl+8")
        act("find", "Buscar", "magnify", lambda: self.open_search(None), "Ctrl+F")
        act("replace", "Reemplazar", "find-replace", self.open_replace, "Ctrl+H",
            tip="Buscar y reemplazar texto en todo el PDF conservando la fuente y el tamaño")
        act("find_next", "Buscar siguiente", None, lambda: self.search_panel.next(), "F3")
        act("find_prev", "Buscar anterior", None, lambda: self.search_panel.prev(), "Shift+F3")
        act("fullscreen", "Pantalla completa", "fullscreen", self.toggle_fullscreen,
            ["F11", "Ctrl+Meta+F"] if IS_MAC else "F11", doc=False)
        act("copy", "Copiar", "content-copy", self.copy_selection, None)
        act("delete_sel", "Eliminar selección", "delete-outline", self.delete_selection, None)
        # comentar
        act("stamp", "Sello", "stamper", self.stamp_default, tip="Poner un sello (Aprobado, Revisado…)")
        act("flatten_annots", "Aplanar comentarios", "layers-outline", self.flatten_annots,
            tip="Convertir los comentarios en contenido fijo de la página")
        act("comments_panel", "Lista de comentarios", "comment-multiple-outline", lambda: self.show_side("comments"),
            tip="Ver todos los comentarios")
        # editar
        act("add_image", "Añadir imagen", "image-plus", self.add_image, tip="Insertar una imagen en la página")
        act("watermark", "Marca de agua", "water-outline", self.watermark)
        act("page_numbers", "Numerar páginas", "numeric", self.page_numbers)
        # páginas
        act("insert_blank", "Página en blanco", "file-plus-outline", lambda: self.page_action("insert_blank"))
        act("insert_file", "Desde archivo", "file-import-outline", lambda: self.page_action("insert_file"),
            tip="Insertar páginas de otro PDF o de imágenes")
        act("rotate_left", "Girar izquierda", "rotate-left", lambda: self.page_action("rotate_left"), "Ctrl+Shift+-")
        act("rotate_right", "Girar derecha", "rotate-right", lambda: self.page_action("rotate_right"), "Ctrl+Shift++")
        act("duplicate", "Duplicar", "content-copy", lambda: self.page_action("duplicate"))
        act("delete_pages", "Eliminar", "delete-outline", lambda: self.page_action("delete"),
            tip="Eliminar las páginas seleccionadas")
        act("extract", "Extraer", "file-export-outline", lambda: self.page_action("extract"),
            tip="Guardar páginas en un PDF nuevo")
        act("split", "Dividir", "call-split", self.split_doc, tip="Dividir en varios archivos")
        act("merge", "Combinar", "call-merge", self.merge_files, tip="Unir varios PDF e imágenes", doc=False)
        act("crop_draw", "Recortar dibujando", "crop", self.crop_draw, tip="Dibuja el área visible de la página")
        act("crop_margins", "Recortar márgenes…", "crop", lambda: self.page_action("crop"))
        # formularios
        act("reset_form", "Restablecer", "form-textbox-password", self.reset_form, tip="Vaciar todos los campos")
        act("flatten_form", "Aplanar formulario", "layers-outline", self.flatten_form,
            tip="Convertir los campos rellenados en contenido fijo")
        # firmar
        act("sign_hand", "Firmar", "signature-freehand", self.sign_default, tip="Colocar tu firma manuscrita")
        act("my_signatures", "Mis firmas", "signature-image", lambda: SD.ManageSignaturesDialog(self).exec(), doc=False)
        act("logo_stamp", "Sello del centro", "seal", self.logo_stamp_default,
            tip="Poner el sello con el logo del centro (créalo la primera vez)")
        act("insert_date", "Fecha", "calendar-today", self.insert_date, tip="Insertar la fecha de hoy")
        act("sign_digital", "Firma digital", "certificate-outline", lambda: self.digital_sign(),
            tip="Firmar con un certificado digital (.pfx)")
        act("verify_sigs", "Verificar firmas", "shield-check-outline", self.verify_signatures)
        act("create_cert", "Crear certificado…", "key-outline", lambda: SD.CreateCertificateDialog(self).exec(),
            doc=False)
        # convertir
        act("to_word", "Word", "file-word-outline", self.export_word, tip="Convertir a documento de Word (.docx)")
        act("to_excel", "Excel", "file-excel-outline", self.export_excel, tip="Exportar las tablas a Excel (.xlsx)")
        act("to_images", "Imágenes", "file-image-outline", self.export_images, tip="Exportar páginas como PNG o JPG")
        act("to_text", "Texto", "file-document-outline", self.export_text, tip="Exportar el texto (.txt)")
        act("from_images", "Desde imágenes", "image-multiple-outline", self.images_to_pdf, doc=False,
            tip="Crear un PDF a partir de imágenes")
        act("from_office", "Desde Office", "file-word-box", self.office_to_pdf, doc=False,
            tip="Convertir Word, Excel o PowerPoint a PDF (requiere Office o LibreOffice)")
        # OCR
        act("ocr", "Reconocer texto", "text-recognition", self.ocr_document,
            tip="OCR: hacer buscable y seleccionable un documento escaneado")
        act("ocr_region", "Copiar texto de zona", "selection-drag", self.ocr_region,
            tip="Reconocer el texto de una zona y copiarlo")
        # paneles
        self.side_group = QActionGroup(self)
        self.side_group.setExclusionPolicy(QActionGroup.ExclusionPolicy.ExclusiveOptional)
        for key, text, ic in (("thumbs", "Miniaturas", "view-grid-outline"), ("outline", "Marcadores",
                                                                               "bookmark-outline"),
                              ("comments", "Comentarios", "comment-text-multiple-outline"),
                              ("search", "Buscar", "magnify")):
            a = act(f"side_{key}", text, ic, lambda k=key: self.toggle_side(k), checkable=True, doc=False)
            self.side_group.addAction(a)
        act("props_panel", "Panel de propiedades", "tune-variant", lambda: self.show_properties_panel(None),
            checkable=True, doc=False, tip="Mostrar u ocultar el panel derecho (formato y opciones)")
        act("side_toggle", "Panel lateral", "dock-left", self.toggle_side_panel, checkable=True, doc=False,
            tip="Mostrar u ocultar el panel izquierdo (páginas, marcadores, comentarios y búsqueda)")
        act("tour", "Recorrido guiado", "map-marker-path", self.start_tour, doc=False,
            tip="Ver de nuevo la visita rápida por la aplicación")
        act("compare", "Comparar", "file-compare", self.compare_dialog, doc=False,
            tip="Comparar con otra versión del PDF y marcar qué ha cambiado")
        act("help_keys", "Atajos de teclado", "keyboard-outline", self.show_shortcuts, doc=False)
        act("spell", "Corrector ortográfico", "spellcheck", lambda: self.set_spell(self.a["spell"].isChecked()),
            checkable=True, doc=False, tip="Subrayar en rojo las palabras mal escritas (clic derecho para corregir)")
        act("rulers", "Reglas", "ruler", lambda: self.set_rulers(self.a["rulers"].isChecked()), checkable=True,
            doc=False, tip="Mostrar reglas en centímetros alrededor de la página")
        act("grid", "Cuadrícula", "grid", lambda: self.set_grid(self.a["grid"].isChecked()), checkable=True,
            doc=False, tip="Mostrar una cuadrícula de 5 mm; al mover párrafos se ajustan a ella")
        for key, text, ic in (("light", "Claro", "white-balance-sunny"), ("dark", "Oscuro", "weather-night"),
                              ("system", f"Según {SYSTEM_NAME}", "monitor")):
            act(f"theme_{key}", text, ic, lambda k=key: self.set_theme(k), doc=False)
        if IS_MAC:
            self._mac_actions()

    def _mac_actions(self):
        """Atajos y papeles de las acciones según las convenciones de macOS."""
        a = self.a
        for act_ in a.values():
            act_.setMenuRole(QAction.NoRole)
        a["about"].setMenuRole(QAction.AboutRole)
        a["settings"].setMenuRole(QAction.PreferencesRole)
        a["settings"].setShortcut(QKeySequence("Ctrl+,"))
        a["quit"].setMenuRole(QAction.QuitRole)
        a["replace"].setShortcut(QKeySequence("Ctrl+Alt+F"))     # ⌘H es «Ocultar» en Mac
        a["find_next"].setShortcuts([QKeySequence("Ctrl+G"), QKeySequence("F3")])
        a["find_prev"].setShortcuts([QKeySequence("Ctrl+Shift+G"), QKeySequence("Shift+F3")])
        self.act("minimize", "Minimizar", None, self.showMinimized, "Ctrl+M", doc=False)
        self.act("zoom_window", "Zoom", None, lambda: self.showNormal() if self.isMaximized() else self.showMaximized(),
                 doc=False)
        self.act("open_location", "Mostrar en Finder", None, self.reveal_in_finder,
                 tip="Mostrar el archivo en una ventana del Finder")

    def reveal_in_finder(self):
        tab = self.current_tab()
        if tab is not None and tab.model.path and os.path.exists(tab.model.path):
            import subprocess
            subprocess.Popen(["open", "-R", tab.model.path])

    def _build_mac_menubar(self):
        """Barra de menús de la parte superior de la pantalla (macOS)."""
        a = self.a
        mb = self.menuBar()

        def menu(title, items, parent=None):
            m = (parent or mb).addMenu(title)
            for it in items:
                if it is None:
                    m.addSeparator()
                elif isinstance(it, tuple):
                    menu(it[0], it[1], m)
                elif isinstance(it, QMenu):
                    m.addMenu(it)
                else:
                    m.addAction(a[it])
            return m

        recent = QMenu("Abrir reciente", self)
        recent.aboutToShow.connect(lambda m=recent: self._fill_recent(m))
        menu("Archivo", ["new", "open", recent, None, "close", "save", "save_as", None,
                         ("Exportar como", ["to_word", "to_excel", "to_images", "to_text"]),
                         ("Crear PDF", ["from_images", "from_office", "merge"]),
                         "compare", None, "open_location", "props", None, "print", "settings", "about", "quit"])
        menu("Edición", ["undo", "redo", None, "copy", "delete_sel", None, "find", "find_next", "find_prev",
                         "replace", None, "spell"])
        menu("Visualización", ["zoom_in", "zoom_out", "actual_size", "fit_width", "fit_page", None,
                               "side_toggle", "side_thumbs", "side_outline", "side_comments", "side_search",
                               "props_panel", None, "rulers", "grid", None,
                               ("Tema", ["theme_light", "theme_dark", "theme_system"]), None, "fullscreen"])
        menu("Herramientas", ["tool_select", "tool_hand", None,
                              ("Comentar", ["tool_highlight", "tool_underline", "tool_strike", "tool_squiggly",
                                            None, "tool_note", "tool_freetext", "stamp", None, "flatten_annots"]),
                              ("Dibujar", ["tool_ink", "tool_rect", "tool_ellipse", "tool_line", "tool_arrow"]),
                              None, "tool_edittext", "tool_addtext", "tool_editimage", "tool_whiteout",
                              "add_image", "watermark", "page_numbers", None,
                              ("Formularios", ["tool_field_text", "tool_field_checkbox", "tool_field_radio",
                                               "tool_field_combo", "tool_field_list", "tool_field_signature",
                                               None, "reset_form", "flatten_form"]),
                              None, "ocr", "ocr_region"])
        menu("Páginas", ["insert_blank", "insert_file", None, "rotate_left", "rotate_right", None, "duplicate",
                         "delete_pages", "extract", "split", None, "crop_draw", "crop_margins"])
        menu("Firmar", ["sign_hand", "my_signatures", None, "logo_stamp", "insert_date", None, "sign_digital",
                        "verify_sigs", "create_cert"])
        menu("Ventana", ["minimize", "zoom_window", None, "fullscreen"])
        menu("Ayuda", ["tour", "help_keys"])

        # menú del icono del Dock
        dock = QMenu(self)
        dock.addAction(a["new"])
        dock.addAction(a["open"])
        dock_recent = dock.addMenu("Abrir reciente")
        dock_recent.aboutToShow.connect(lambda m=dock_recent: self._fill_recent(m))
        if hasattr(dock, "setAsDockMenu"):
            dock.setAsDockMenu()
        self._dock_menu = dock

    def _build_ui(self):
        central = QWidget()
        self.setCentralWidget(central)
        root = QVBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        self.header = AppHeader(APP_NAME, QIcon(resource_path("icons", "app.png")))
        root.addWidget(self.header)
        body = QHBoxLayout()
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(0)
        root.addLayout(body, 1)
        self.rail = NavRail()
        body.addWidget(self.rail)
        right = QVBoxLayout()
        right.setContentsMargins(0, 0, 0, 0)
        right.setSpacing(0)
        body.addLayout(right, 1)
        self.task_area = TaskArea()
        right.addWidget(self.task_area)
        self.stack = QStackedWidget()
        right.addWidget(self.stack, 1)
        self.welcome = WelcomeWidget()
        self.welcome.openRequested.connect(self.open_dialog)
        self.welcome.openPath.connect(self.open_file)
        self.welcome.actionRequested.connect(self._welcome_action)
        from PySide6.QtWidgets import QFrame, QScrollArea
        self.welcome_scroll = QScrollArea()
        self.welcome_scroll.setObjectName("WelcomeScroll")
        self.welcome_scroll.setFrameShape(QFrame.NoFrame)
        self.welcome_scroll.setWidgetResizable(True)
        self.welcome_scroll.setWidget(self.welcome)
        self.stack.addWidget(self.welcome_scroll)

        work = QWidget()
        wl = QHBoxLayout(work)
        wl.setContentsMargins(0, 0, 0, 0)
        wl.setSpacing(0)

        self.splitter = QSplitter(Qt.Horizontal)
        self.splitter.setChildrenCollapsible(False)
        self.splitter.setHandleWidth(1)
        self.side_box = QWidget()
        self.side_box.setObjectName("SidePanel")
        self.side_box.setAttribute(Qt.WA_StyledBackground, True)
        self.side_box.setMinimumWidth(200)
        sbl = QVBoxLayout(self.side_box)
        sbl.setContentsMargins(0, 0, 0, 0)
        sbl.setSpacing(0)
        side_head = QWidget()
        side_head.setObjectName("SideHead")
        side_head.setAttribute(Qt.WA_StyledBackground, True)
        shl = QHBoxLayout(side_head)
        shl.setContentsMargins(6, 6, 6, 6)
        shl.setSpacing(2)
        self._side_buttons = {}
        for key, text, ic in (("thumbs", "Páginas", "view-grid-outline"), ("outline", "Marcadores", "bookmark-outline"),
                              ("comments", "Comentarios", "comment-text-multiple-outline"),
                              ("search", "Buscar", "magnify")):
            b = QToolButton()
            b.setObjectName("SideTab")
            b.setCheckable(True)
            b.setToolTip(text)
            b.setIconSize(QSize(30, 30))
            b.setCursor(Qt.PointingHandCursor)
            b.setFocusPolicy(Qt.NoFocus)
            icons.bind_tile(b, *ICON_STYLE[f"side_{key}"])
            b.clicked.connect(lambda _=False, k=key: self.show_side(k))
            shl.addWidget(b)
            self._side_buttons[key] = b
        shl.addStretch(1)
        hide = QToolButton()
        hide.setObjectName("SideTab")
        hide.setToolTip("Ocultar el panel (vuelve a mostrarlo en Ver → Panel lateral)")
        hide.setIconSize(QSize(20, 20))
        hide.setFocusPolicy(Qt.NoFocus)
        icons.bind(hide, "chevron-double-left")
        hide.clicked.connect(lambda: self.toggle_side_panel(False))
        shl.addWidget(hide)
        sbl.addWidget(side_head)
        self.side_stack = QStackedWidget()
        sbl.addWidget(self.side_stack, 1)
        self.thumbs = ThumbnailsPanel()
        self.outline = OutlinePanel()
        self.comments = CommentsPanel()
        self.search_panel = SearchPanel()
        for w in (self.thumbs, self.outline, self.comments, self.search_panel):
            self.side_stack.addWidget(w)
        self.thumbs.pageActivated.connect(lambda i: self._view_call("go_to_page", i))
        self.thumbs.actionRequested.connect(lambda name, pages: self.page_action(name, pages))
        self.thumbs.movePages.connect(self.move_pages)
        self.thumbs.insertFiles.connect(self.insert_files_at)
        self.outline.pageActivated.connect(self._goto_outline)
        self.outline.tocEdited.connect(self._toc_edited)
        self.outline.current_page = lambda: self.view().current_page() if self.view() else 0
        self.comments.annotActivated.connect(self.goto_annot)
        self.comments.deleteRequested.connect(self._delete_annot)
        self.search_panel.resultActivated.connect(self._goto_search)
        self.search_panel.resultsChanged.connect(self._search_marks)
        self.search_panel.replaceRequested.connect(self.replace_text)
        self.splitter.addWidget(self.side_box)

        self.tabs = QTabWidget()
        self.tabs.setObjectName("DocTabs")
        self.tabs.setDocumentMode(True)
        self.tabs.setMovable(True)
        self.tabs.currentChanged.connect(self._tab_changed)
        self.splitter.addWidget(self.tabs)
        self.props = PropertiesPanel(TL_style())
        self.props.setMinimumWidth(230)
        self.props.annotChanged.connect(self._annot_props_changed)
        self.props.annotDelete.connect(self._delete_annot)
        self.props.closeRequested.connect(lambda: self.show_properties_panel(False))
        self.splitter.addWidget(self.props)
        self.splitter.setStretchFactor(1, 1)
        self.splitter.setSizes([250, 900, 260])
        wl.addWidget(self.splitter, 1)
        self.stack.addWidget(work)
        self.work = work

    SECTIONS = [
        ("home", "Inicio", "home-outline", "Inicio", "Abrir, guardar, imprimir y deshacer.",
         "Abre un PDF con «Abrir» (o arrástralo a la ventana) y elige qué hacer en el menú de la izquierda: "
         "Comentar, Editar, Páginas, Firmar…"),
        ("view", "Ver", "eye-outline", "Ver", "Moverte por el documento, acercar y buscar.",
         "Usa la rueda del ratón para bajar y Ctrl + rueda para acercar. «Seleccionar» es el modo normal."),
        ("comment", "Comentar", "comment-edit-outline", "Comentar", "Resaltar, notas, dibujos y sellos.",
         "Elige una herramienta y úsala sobre la página. Pulsa «Seleccionar» para volver al modo normal."),
        ("edit", "Editar", "pencil-outline", "Editar", "Cambiar el texto y las imágenes del PDF.",
         "«Editar texto»: haz clic en un párrafo y escribe. Clic fuera o Ctrl+Intro para aplicar; Esc para cancelar."),
        ("pages", "Páginas", "file-document-multiple-outline", "Páginas", "Girar, quitar, añadir, unir y dividir.",
         "Selecciona páginas en las miniaturas de la izquierda (Ctrl o Mayús para varias) y pulsa un botón. "
         "Arrastra las miniaturas para cambiar el orden."),
        ("forms", "Formularios", "form-select", "Formularios", "Rellenar y crear campos.",
         "Para rellenar, pulsa «Seleccionar» y haz clic en los campos. Para crear un campo, elige el tipo y dibújalo."),
        ("sign", "Firmar", "draw-pen", "Firmar", "Firma manuscrita o con certificado digital.",
         "«Firmar»: dibuja o escribe tu firma y colócala con un clic. «Firma digital» usa tu certificado (.pfx/.p12)."),
        ("convert", "Convertir", "swap-horizontal-circle-outline", "Convertir", "A Word, Excel, imágenes y OCR.",
         "Convierte el PDF abierto a otros formatos o crea un PDF nuevo. «Reconocer texto» lee documentos escaneados."),
    ]

    def _build_tasks(self):
        a = self.a
        ta = self.task_area
        rail = self.rail
        self._section_hints = []
        for key, text, _ic, title, sub, hint in self.SECTIONS:
            ic, tone = SECTION_STYLE[key]
            rail.add_section(text, ic, sub, tone)
            self._section_hints.append(hint)
        rail.add_bottom(a["theme_toggle"], "theme-light-dark")
        rail.add_bottom(a["settings"], "cog")
        rail.sectionChanged.connect(self.set_section)
        pages = {key: ta.add_page(title, sub, *SECTION_STYLE[key]) for key, _t, _i, title, sub, _h in self.SECTIONS}

        # cabecera: accesos rápidos
        for k in ("undo", "redo", "save"):
            self.header.add_quick(a[k])

        # menús auxiliares
        self.recent_menu = QMenu(self)
        self.recent_menu.aboutToShow.connect(lambda: self._fill_recent())
        self.stamp_menu = QMenu(self)
        self._fill_stamp_menu()
        self.logo_menu = QMenu(self)
        self.logo_menu.aboutToShow.connect(self._fill_logo_menu)
        self.sign_menu = QMenu(self)
        self.sign_menu.aboutToShow.connect(self._fill_sign_menu)
        export = QMenu("Exportar como", self)
        export.setIcon(icons.icon("file-export-outline"))
        for k in ("to_word", "to_excel", "to_images", "to_text"):
            export.addAction(a[k])
        theme_menu = QMenu("Tema", self)
        theme_menu.setIcon(icons.icon("theme-light-dark"))
        for k in ("theme_light", "theme_dark", "theme_system"):
            theme_menu.addAction(a[k])

        p = pages["home"]
        p.add(a["open"], self.recent_menu, split=True)
        p.add(a["save"])
        p.add(a["save_as"])
        p.add(a["print"])
        p.add_separator()
        p.add(a["undo"])
        p.add(a["redo"])
        p.add(a["find"])
        p.add_more([a["new"], export, None, a["props"], a["close"], None, a["settings"], a["help_keys"], a["tour"],
                    a["about"], None, a["quit"]])

        p = pages["view"]
        p.add(a["tool_select"])
        p.add(a["tool_hand"])
        p.add_separator()
        p.add(a["zoom_in"])
        p.add(a["zoom_out"])
        p.add(a["fit_width"])
        p.add(a["fit_page"])
        p.add_separator()
        p.add(a["side_toggle"])
        p.add(a["rulers"])
        p.add(a["grid"])
        p.add(a["find"])
        p.add(a["compare"])
        p.add(a["fullscreen"])
        p.add_more([a["actual_size"], None, a["side_thumbs"], a["side_outline"], a["side_comments"],
                    a["props_panel"], None, theme_menu])

        p = pages["comment"]
        p.add(a["tool_select"])
        p.add_separator()
        p.add(a["tool_highlight"])
        p.add(a["tool_underline"])
        p.add(a["tool_strike"])
        p.add(a["tool_note"])
        p.add(a["tool_freetext"])
        p.add(a["tool_ink"])
        p.add_menu("Formas", "shape-plus", [a["tool_rect"], a["tool_ellipse"], a["tool_line"], a["tool_arrow"]],
                   "Rectángulos, elipses, líneas y flechas")
        p.add(a["stamp"], self.stamp_menu, split=True)
        p.add_more([a["tool_squiggly"], None, a["comments_panel"], a["flatten_annots"]])

        p = pages["edit"]
        p.add(a["tool_select"])
        p.add_separator()
        p.add(a["tool_edittext"])
        p.add(a["tool_addtext"])
        p.add(a["tool_editimage"])
        p.add(a["add_image"])
        p.add(a["tool_whiteout"])
        p.add(a["replace"])
        p.add_separator()
        p.add(a["rulers"])
        p.add(a["grid"])
        p.add_more([a["spell"], None, a["watermark"], a["page_numbers"]])

        p = pages["pages"]
        p.add(a["rotate_left"])
        p.add(a["rotate_right"])
        p.add(a["delete_pages"])
        p.add_separator()
        p.add(a["insert_blank"])
        p.add(a["insert_file"])
        p.add(a["extract"])
        p.add_separator()
        p.add(a["merge"])
        p.add(a["split"])
        p.add_more([a["duplicate"], None, a["crop_draw"], a["crop_margins"], None, a["watermark"],
                    a["page_numbers"]])

        p = pages["forms"]
        p.add(a["tool_select"])
        p.add_separator()
        p.add(a["tool_field_text"])
        p.add(a["tool_field_checkbox"])
        p.add(a["tool_field_radio"])
        p.add(a["tool_field_combo"])
        p.add(a["tool_field_signature"])
        p.add_more([a["tool_field_list"], None, a["reset_form"], a["flatten_form"]])

        p = pages["sign"]
        p.add(a["sign_hand"], self.sign_menu, split=True)
        p.add(a["logo_stamp"], self.logo_menu, split=True)
        p.add(a["insert_date"])
        p.add(a["my_signatures"])
        p.add_separator()
        p.add(a["sign_digital"])
        p.add(a["verify_sigs"])
        p.add_more([a["create_cert"]])

        p = pages["convert"]
        for k in ("to_word", "to_excel", "to_images", "to_text"):
            p.add(a[k])
        p.add_separator()
        p.add(a["ocr"])
        p.add_separator()
        p.add(a["from_images"])
        p.add(a["from_office"])
        p.add_more([a["ocr_region"], a["merge"]])
        self.set_section(0)

    def set_section(self, idx: int):
        idx = max(0, min(idx, self.rail.count() - 1))
        self.rail.set_current(idx)
        self.task_area.set_current(idx)
        self.task_area.set_hint(self._section_hints[idx])
        if self.SECTIONS[idx][0] == "pages" and self.current_tab() is not None:
            self.show_side("thumbs")

    def section_index(self, key: str) -> int:
        for i, sec in enumerate(self.SECTIONS):
            if sec[0] == key:
                return i
        return 0

    def _build_statusbar(self):
        sb = self.statusBar()
        sb.setSizeGripEnabled(False)
        self.status_label = QLabel("")
        self.status_label.setContentsMargins(8, 0, 0, 0)
        sb.addWidget(self.status_label, 1)
        nav = QWidget()
        nl = QHBoxLayout(nav)
        nl.setContentsMargins(0, 0, 0, 0)
        nl.setSpacing(2)

        def tb(icon_name, tip, slot):
            b = QToolButton()
            icons.bind(b, icon_name)
            b.setIconSize(QSize(20, 20))
            b.setToolTip(kb(tip))
            b.setAutoRaise(True)
            b.clicked.connect(slot)
            nl.addWidget(b)
            return b

        tb("page-first", "Primera página", lambda: self._view_call("go_to_page", 0))
        tb("chevron-left", "Página anterior", lambda: self._view_call("prev_page"))
        self.page_edit = QLineEdit()
        self.page_edit.setFixedWidth(46)
        self.page_edit.setAlignment(Qt.AlignCenter)
        self.page_edit.returnPressed.connect(self._page_entered)
        nl.addWidget(self.page_edit)
        self.page_total = QLabel("/ 0")
        nl.addWidget(self.page_total)
        tb("chevron-right", "Página siguiente", lambda: self._view_call("next_page"))
        tb("page-last", "Última página", lambda: self._view_call("go_to_page", 10 ** 9))
        nl.addSpacing(14)
        tb("magnify-minus-outline", "Alejar (Ctrl+-)", lambda: self._view_call("zoom_out"))
        self.zoom_combo = QComboBox()
        self.zoom_combo.setEditable(True)
        self.zoom_combo.setFixedWidth(104)
        for z in ZOOM_STEPS:
            self.zoom_combo.addItem(f"{int(round(z * 100))} %", z)
        self.zoom_combo.lineEdit().returnPressed.connect(self._zoom_entered)
        self.zoom_combo.activated.connect(lambda i: self._view_call("set_zoom", self.zoom_combo.itemData(i)))
        nl.addWidget(self.zoom_combo)
        tb("magnify-plus-outline", "Acercar (Ctrl++)", lambda: self._view_call("zoom_in"))
        nl.addSpacing(6)
        for key in ("fit_width", "fit_page"):
            b = QToolButton()
            b.setDefaultAction(self.a[key])
            b.setIconSize(QSize(20, 20))
            b.setAutoRaise(True)
            nl.addWidget(b)
        sb.addPermanentWidget(nav)
        self.nav_widget = nav

    # =================================================================== estado / pestañas
    def current_tab(self) -> DocumentTab | None:
        w = self.tabs.currentWidget()
        return w if isinstance(w, DocumentTab) else None

    def view(self):
        t = self.current_tab()
        return t.view if t else None

    def model(self):
        t = self.current_tab()
        return t.model if t else None

    def _view_call(self, name, *args):
        v = self.view()
        if v is not None:
            getattr(v, name)(*args)

    def show_status(self, msg: str, timeout: int = 0):
        msg = kb(msg)
        self.status_label.setText(msg)
        if timeout:
            QTimer.singleShot(timeout, lambda m=msg: self.status_label.text() == m and self.status_label.setText(""))

    def _update_state(self):
        tab = self.current_tab()
        has = tab is not None
        for a in self._doc_actions:
            a.setEnabled(has)
        self.stack.setCurrentWidget(self.work if has else self.welcome_scroll)
        self.nav_widget.setVisible(has)
        if not has:
            self.setWindowTitle(APP_NAME)
            if IS_MAC:
                self.setWindowFilePath("")
                self.setWindowModified(False)
            self.header.title_label.setText("")
            self.welcome.refresh()
            return
        m = tab.model
        self.a["undo"].setEnabled(m.can_undo())
        self.a["redo"].setEnabled(m.can_redo())
        self.a["undo"].setToolTip(f"Deshacer: {m.undo_label()}" if m.can_undo() else "Deshacer")
        self.a["redo"].setToolTip(f"Rehacer: {m.redo_label()}" if m.can_redo() else "Rehacer")
        self.a["save"].setEnabled(True)
        title = tab.title_text()
        if IS_MAC:
            self.setWindowTitle(f"{m.title}[*]")
            self.setWindowFilePath(m.path or "")
            self.setWindowModified(m.modified)
        else:
            self.setWindowTitle(f"{title} — {APP_NAME}")
        self.header.title_label.setText(m.path or m.title)
        idx = self.tabs.indexOf(tab)
        self.tabs.setTabText(idx, title)
        self.tabs.setTabToolTip(idx, m.path or m.title)
        self.page_total.setText(f"/ {m.page_count}")
        self._update_page(tab.view.current_page())
        self._update_zoom(tab.view.zoom)

    def _update_page(self, idx: int):
        self.page_edit.setText(str(idx + 1))
        self.thumbs.set_current(idx)

    def _update_zoom(self, z: float):
        self.zoom_combo.setEditText(f"{int(round(z * 100))} %")

    def _page_entered(self):
        try:
            n = int(self.page_edit.text().strip())
            self._view_call("go_to_page", n - 1)
        except ValueError:
            pass

    def _zoom_entered(self):
        txt = self.zoom_combo.currentText().replace("%", "").replace(",", ".").strip()
        try:
            self._view_call("set_zoom", float(txt) / 100.0)
        except ValueError:
            pass

    def _tab_changed(self, _idx):
        tab = self.current_tab()
        for p in (self.thumbs, self.outline, self.comments, self.search_panel):
            p.set_model(tab.model if tab else None)
        if tab is not None:
            if tab.view.tool is None or tab.view.tool.name != self._tool_class_name(self.current_tool):
                self.set_tool(self.current_tool if not self.current_tool.startswith("_") else "select")
        self._update_state()

    @staticmethod
    def _tool_class_name(name):
        return name

    def set_spell(self, on: bool):
        from .spell import SPELL
        SPELL.set_enabled(on)
        self.a["spell"].setChecked(bool(on))

    def set_rulers(self, on: bool):
        settings().set("view/rulers", bool(on))
        self.a["rulers"].setChecked(bool(on))
        for i in range(self.tabs.count()):
            self.tabs.widget(i).view.set_rulers_visible(on)

    def set_grid(self, on: bool):
        settings().set("view/grid", bool(on))
        self.a["grid"].setChecked(bool(on))
        for i in range(self.tabs.count()):
            self.tabs.widget(i).view.set_grid_visible(on)

    def add_document(self, model: PdfDocument, select: bool = True) -> DocumentTab:
        tab = DocumentTab(model, self)
        tab.view.set_rulers_visible(bool(settings().get("view/rulers", False, bool)))
        tab.view.set_grid_visible(bool(settings().get("view/grid", False, bool)))
        idx = self.tabs.addTab(tab, tab.title_text())
        close = QToolButton()
        close.setObjectName("TabClose")
        close.setAutoRaise(True)
        close.setFocusPolicy(Qt.NoFocus)
        close.setIconSize(QSize(12, 12))
        close.setFixedSize(18, 18)
        close.setToolTip(kb("Cerrar (Ctrl+W)"))
        icons.bind(close, "close")
        close.clicked.connect(lambda _=False, t=tab: self.close_tab(self.tabs.indexOf(t)))
        self.tabs.tabBar().setTabButton(idx, self.tabs.tabBar().ButtonPosition.RightSide, close)
        tab.titleChanged.connect(self._update_state)
        model.undoChanged.connect(self._update_state)
        model.structureChanged.connect(lambda t=tab: self._doc_structure_changed(t))
        tab.view.currentPageChanged.connect(lambda i, t=tab: t is self.current_tab() and self._update_page(i))
        tab.view.zoomChanged.connect(lambda z, t=tab: t is self.current_tab() and self._update_zoom(z))
        tab.view.contextRequested.connect(lambda te, gp, t=tab: self._view_context_menu(t, te, gp))
        if select:
            self.tabs.setCurrentIndex(idx)
        self._update_state()
        if model.has_signatures():
            tab.infobar.show_message("Este documento está firmado digitalmente. Si lo modificas y guardas, "
                                     "las firmas dejarán de ser válidas.", "certificate-outline",
                                     "Verificar firmas", self.verify_signatures)
        elif F.has_form(model.doc):
            tab.infobar.show_message("Este documento contiene un formulario. Usa la herramienta «Seleccionar» "
                                     "para rellenar los campos.", "form-textbox")
        return tab

    def _doc_structure_changed(self, tab):
        if tab is self.current_tab():
            self.page_total.setText(f"/ {tab.model.page_count}")
            self._update_state()

    # =================================================================== abrir / guardar
    def _welcome_action(self, key: str):
        tasks = {"task_edit": ("edit", "edittext"), "task_sign": ("sign", None), "task_fill": ("forms", "select")}
        if key in tasks:
            if not self.open_dialog():
                return
            section, tool = tasks[key]
            self.set_section(self.section_index(section))
            if tool:
                self.set_tool(tool)
            return
        {"new": self.new_blank, "merge": self.merge_files, "images": self.images_to_pdf,
         "office": self.office_to_pdf, "ocr_file": self._ocr_from_welcome}[key]()

    def _ocr_from_welcome(self):
        if self.open_dialog():
            self.ocr_document()

    def new_blank(self):
        items = list(P.PAGE_SIZES.keys())
        size, ok = QInputDialog.getItem(self, "Nuevo PDF", "Tamaño de página:", items, 0, False)
        if not ok:
            return
        w, h = P.PAGE_SIZES[size]
        self.add_document(PdfDocument.new_blank(w, h))

    def open_dialog(self) -> bool:
        files, _ = QFileDialog.getOpenFileNames(self, "Abrir documento", settings().last_dir, OPEN_FILTER)
        ok = False
        for f in files:
            ok = self.open_file(f) or ok
        return ok

    def open_file(self, path: str) -> bool:
        path = os.path.abspath(path)
        for i in range(self.tabs.count()):
            t = self.tabs.widget(i)
            if isinstance(t, DocumentTab) and t.model.path and os.path.normcase(t.model.path) == os.path.normcase(path):
                self.tabs.setCurrentIndex(i)
                return True
        if not os.path.isfile(path):
            QMessageBox.warning(self, APP_NAME, f"No se encuentra el archivo:\n{path}")
            settings().remove_recent(path)
            self.welcome.refresh()
            return False
        password = None
        attempts = 0
        while True:
            try:
                QApplication.setOverrideCursor(Qt.WaitCursor)
                try:
                    model = PdfDocument.open(path, password)
                finally:
                    QApplication.restoreOverrideCursor()
                break
            except PasswordRequired:
                attempts += 1
                msg = "Este documento está protegido. Escribe la contraseña:" if attempts == 1 else \
                    "Contraseña incorrecta. Inténtalo de nuevo:"
                password, ok = QInputDialog.getText(self, os.path.basename(path), msg, QLineEdit.Password)
                if not ok:
                    return False
            except DocumentError as exc:
                QMessageBox.critical(self, APP_NAME, str(exc))
                return False
            except Exception as exc:  # noqa: BLE001
                QMessageBox.critical(self, APP_NAME, f"No se pudo abrir el archivo:\n{exc}")
                return False
        settings().last_dir = path
        if model.path:
            settings().add_recent(path)
        self.add_document(model)
        if model.doc.is_repaired:
            self.current_tab().infobar.show_message("El archivo estaba dañado y se ha reparado al abrirlo. "
                                                    "Guárdalo para conservar la versión reparada.",
                                                    "wrench-outline")
        return True

    def _fill_recent(self, menu: QMenu | None = None):
        menu = menu if isinstance(menu, QMenu) else self.recent_menu
        menu.clear()
        files = settings().recent_files()
        if not files:
            a = menu.addAction("(vacío)")
            a.setEnabled(False)
            return
        for f in files:
            menu.addAction(icons.icon("file-pdf-box"), os.path.basename(f),
                           lambda p=f: self.open_file(p)).setToolTip(f)
        menu.addSeparator()
        menu.addAction("Borrar lista", lambda: (settings().clear_recent(), self.welcome.refresh()))

    def save(self, tab: DocumentTab | None = None) -> bool:
        tab = tab or self.current_tab()
        if tab is None:
            return False
        if not tab.model.path:
            return self.save_as(tab)
        return self._save_to(tab, tab.model.path)

    def save_as(self, tab: DocumentTab | None = None) -> bool:
        tab = tab or self.current_tab()
        if tab is None:
            return False
        default = tab.model.path or os.path.join(settings().last_dir, tab.model.title)
        path, _ = QFileDialog.getSaveFileName(self, "Guardar como", default, PDF_FILTER)
        if not path:
            return False
        if not path.lower().endswith(".pdf"):
            path += ".pdf"
        return self._save_to(tab, path)

    def _save_to(self, tab: DocumentTab, path: str) -> bool:
        m = tab.model
        if tab.view.tool is not None and hasattr(tab.view.tool, "commit") and getattr(tab.view.tool, "editor", None):
            tab.view.tool.commit()
        if m.has_signatures() and not tab._signature_warned and m.modified:
            r = QMessageBox.question(self, "Documento firmado",
                                     "Este documento tiene firmas digitales. Si guardas los cambios, las firmas "
                                     "dejarán de ser válidas.\n\n¿Guardar de todos modos?",
                                     QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
            if r != QMessageBox.Yes:
                return False
            tab._signature_warned = True
        try:
            QApplication.setOverrideCursor(Qt.WaitCursor)
            try:
                m.save(path)
            finally:
                QApplication.restoreOverrideCursor()
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(self, "Error al guardar", str(exc))
            return False
        settings().add_recent(path)
        settings().last_dir = path
        self.show_status(f"Guardado: {path}", 5000)
        self._update_state()
        return True

    def close_tab(self, idx: int) -> bool:
        tab = self.tabs.widget(idx)
        if not isinstance(tab, DocumentTab):
            return True
        if tab.model.modified:
            self.tabs.setCurrentIndex(idx)
            box = QMessageBox(self)
            box.setWindowTitle(APP_NAME)
            box.setIcon(QMessageBox.Warning)
            box.setText(f"¿Guardar los cambios de «{tab.model.title}»?")
            box.setInformativeText("Si no los guardas, se perderán.")
            save = box.addButton("Guardar", QMessageBox.AcceptRole)
            discard = box.addButton("No guardar", QMessageBox.DestructiveRole)
            box.addButton("Cancelar", QMessageBox.RejectRole)
            box.setDefaultButton(save)
            box.exec()
            clicked = box.clickedButton()
            if clicked is save:
                if not self.save(tab):
                    return False
            elif clicked is not discard:
                return False
        if tab.view.tool is not None:
            tab.view.set_tool(None)
        self.tabs.removeTab(idx)
        tab.model.close()
        tab.deleteLater()
        self._update_state()
        return True

    def close_current(self):
        idx = self.tabs.currentIndex()
        if idx >= 0:
            self.close_tab(idx)

    def closeEvent(self, ev):
        open_files = [self.tabs.widget(i).model.path for i in range(self.tabs.count())
                      if isinstance(self.tabs.widget(i), DocumentTab) and self.tabs.widget(i).model.path]
        while self.tabs.count():
            if not self.close_tab(self.tabs.count() - 1):
                ev.ignore()
                return
        s = settings()
        s.set("session/files", open_files)
        s.set("win/geometry", self.saveGeometry())
        s.set("win/splitter", self.splitter.saveState())
        s.set("win/side", self._side_key or "")
        s.set("win/props", self.props.isVisible())
        s.set("win/section", self.rail.current())
        s.sync()
        ev.accept()

    def _restore_state(self):
        s = settings()
        geo = s.get("win/geometry", None)
        if isinstance(geo, (QByteArray, bytes)) and geo:
            self.restoreGeometry(geo)
        sp = s.get("win/splitter", None)
        if isinstance(sp, (QByteArray, bytes)) and sp:
            self.splitter.restoreState(sp)
        self.a["rulers"].setChecked(bool(s.get("view/rulers", False, bool)))
        self.a["spell"].setChecked(bool(s.get("spell/enabled", True, bool)))
        self.a["grid"].setChecked(bool(s.get("view/grid", False, bool)))
        self._side_key = None
        self._last_side = "thumbs"
        side = s.get("win/side", "thumbs")
        if side:
            self.show_side(side)
        else:
            self.side_box.hide()
        self.show_properties_panel(s.get("win/props", True, bool))
        self.set_section(0)

    def reopen_session(self):
        if settings().get("ui/reopen", False, bool):
            for f in settings().get("session/files", [], list):
                if os.path.isfile(f):
                    self.open_file(f)

    # =================================================================== arrastrar y soltar
    def dragEnterEvent(self, ev):
        if ev.mimeData().hasUrls():
            ev.acceptProposedAction()

    def dropEvent(self, ev):
        paths = [u.toLocalFile() for u in ev.mimeData().urls() if u.isLocalFile()]
        images = [p for p in paths if os.path.splitext(p)[1].lower() in IMAGE_EXTS]
        others = [p for p in paths if p not in images and os.path.splitext(p)[1].lower() in OPENABLE_EXTS]
        for p in others:
            self.open_file(p)
        if images:
            if len(images) == 1 and not others:
                self.open_file(images[0])
            else:
                dlg = D.ImagesToPdfDialog(self, images)
                if dlg.exec() == QDialog.Accepted:
                    self._create_from_images(dlg)
        ev.acceptProposedAction()

    # =================================================================== deshacer
    def undo(self):
        m = self.model()
        if m and m.can_undo():
            self._commit_editors()
            m.undo()
            self.show_status("Deshecho.", 2500)

    def redo(self):
        m = self.model()
        if m and m.can_redo():
            m.redo()
            self.show_status("Rehecho.", 2500)

    def _commit_editors(self):
        tab = self.current_tab()
        if tab and tab.view.tool is not None and getattr(tab.view.tool, "editor", None) is not None:
            tab.view.tool.cancel()

    # =================================================================== herramientas
    def make_tool(self, name: str, tab: DocumentTab):
        kinds = {"highlight": fitz.PDF_ANNOT_HIGHLIGHT, "underline": fitz.PDF_ANNOT_UNDERLINE,
                 "strike": fitz.PDF_ANNOT_STRIKE_OUT, "squiggly": fitz.PDF_ANNOT_SQUIGGLY}
        if name == "select":
            return TL.SelectTool(tab)
        if name == "hand":
            return TL.HandTool(tab)
        if name in kinds:
            return TL.MarkupTool(tab, kinds[name])
        if name == "note":
            return TL.NoteTool(tab)
        if name == "freetext":
            return TL.FreeTextTool(tab)
        if name == "ink":
            return TL.InkTool(tab)
        if name in ("rect", "ellipse", "line", "arrow"):
            return TL.ShapeTool(tab, name)
        if name == "edittext":
            return TL.EditTextTool(tab)
        if name == "addtext":
            return TL.AddTextTool(tab)
        if name == "editimage":
            return TL.EditImageTool(tab)
        if name == "whiteout":
            return TL.WhiteoutTool(tab)
        if name.startswith("field_"):
            return TL.FieldTool(tab, name[6:])
        return TL.SelectTool(tab)

    def set_tool(self, name: str, factory=None):
        tab = self.current_tab()
        self.current_tool = name if factory is None else "_custom"
        act = self.a.get(f"tool_{name}")
        for a in self.tool_group.actions():
            a.setChecked(a is act)
        if tab is not None:
            tool = factory(tab) if factory is not None else self.make_tool(name, tab)
            tab.view.set_tool(tool)
            tab.view.setFocus()
            if tool.hint:
                self.task_area.set_hint(tool.hint)
        if name in PROPS_KEY:
            self.props.show_tool(PROPS_KEY[name])
            if not self.props.isVisible() and settings().get("win/props_auto", True, bool):
                self.show_properties_panel(True)
        elif factory is None:
            self.props.show_empty()

    def on_selection_changed(self, tab, sel):
        if sel is None:
            if self.current_tool in PROPS_KEY:
                self.props.show_tool(PROPS_KEY[self.current_tool])
            else:
                self.props.show_empty()
            return
        page = tab.model.doc.load_page(sel.page)
        annot = A.find_annot(page, sel.xref)
        if annot is not None:
            self.props.show_annot(sel.page, sel.xref, A.annot_props(annot))

    def on_text_selection_changed(self, tab, has: bool):
        if has:
            self.show_status("Texto seleccionado: Ctrl+C para copiar; clic derecho para resaltar, subrayar o tachar.")

    def on_text_editor(self, tab, editor):
        if editor is not None:
            self.props.show_editor(editor, tab.resolver)
            if not self.props.isVisible():
                self.show_properties_panel(True)
        elif self.current_tool in PROPS_KEY:
            self.props.show_tool(PROPS_KEY[self.current_tool])
        else:
            self.props.show_empty()

    def _annot_props_changed(self, page, xref, props):
        tab = self.current_tab()
        if tab is None:
            return
        with tab.model.edit("Cambiar propiedades", pages=[page]):
            annot = A.set_props(tab.model.doc.load_page(page), xref, **props)
        tool = tab.view.tool
        if annot is not None and isinstance(tool, TL.SelectTool):
            new = A.find_annot(tab.model.doc.load_page(page), annot.xref)
            if new is not None:
                tool.select(TL.Selection("annot", page, new.xref, fitz.Rect(new.rect), A.can_transform(new)))

    def _delete_annot(self, page, xref):
        tab = self.current_tab()
        if tab is None:
            return
        tool = tab.view.tool
        if isinstance(tool, TL.SelectTool):
            tool.select(None)
        with tab.model.edit("Eliminar comentario", pages=[page]):
            A.delete_annot(tab.model.doc.load_page(page), xref)

    def goto_annot(self, page, xref):
        tab = self.current_tab()
        if tab is None:
            return
        annot = A.find_annot(tab.model.doc.load_page(page), xref)
        if annot is None:
            return
        if not isinstance(tab.view.tool, TL.SelectTool):
            self.set_tool("select")
        local = tab.view.pdf_rect_to_local(page, annot.rect)
        tab.view.ensure_visible_rect(page, local)
        tab.view.tool.select(TL.Selection("annot", page, xref, fitz.Rect(annot.rect), A.can_transform(annot)))

    def edit_freetext(self, tab, pno, xref):
        self.set_tool("freetext", factory=lambda t: TL.FreeTextTool(t, edit_existing=(pno, xref)))

    def edit_annot_note(self, tab, pno, xref):
        annot = A.find_annot(tab.model.doc.load_page(pno), xref)
        if annot is None:
            return
        text = D.ask_text(self, "Comentario", f"{A.type_name(annot)} — comentario:", (annot.info or {}).get("content", ""))
        if text is None:
            return
        with tab.model.edit("Editar comentario", pages=[pno]):
            A.set_props(tab.model.doc.load_page(pno), xref, content=text)

    def edit_field_props(self, tab, pno, xref):
        w = F.find_widget(tab.model.doc.load_page(pno), xref)
        if w is None:
            return
        dlg = D.FieldPropsDialog(self, w)
        if dlg.exec() == QDialog.Accepted:
            with tab.model.edit("Propiedades del campo", pages=[pno]):
                F.update_field(tab.model.doc.load_page(pno), xref, **dlg.values())

    def _view_context_menu(self, tab, te, gpos):
        m = QMenu(self)
        m.addAction(self.a["tool_select"])
        m.addAction(self.a["tool_hand"])
        m.addSeparator()
        m.addAction(self.a["tool_note"])
        m.addAction(self.a["tool_freetext"])
        m.addAction(self.a["tool_addtext"])
        m.addSeparator()
        m.addAction(self.a["rotate_right"])
        m.addAction(self.a["zoom_in"])
        m.addAction(self.a["zoom_out"])
        m.addAction(self.a["fit_width"])
        m.exec(gpos)

    def copy_selection(self):
        tab = self.current_tab()
        if tab and isinstance(tab.view.tool, TL.SelectTool) and tab.view.tool.textsel.has():
            tab.copy_text(tab.view.tool.textsel.text())

    def delete_selection(self):
        tab = self.current_tab()
        if tab and isinstance(tab.view.tool, TL.SelectTool):
            tab.view.tool.delete_selected()

    # =================================================================== sellos, firmas e imágenes
    def _fill_stamp_menu(self):
        m = self.stamp_menu
        m.clear()
        for text, color in STAMPS:
            png, w, h = render_stamp(text, color)
            a = m.addAction(QIcon(_png_pixmap(png)), text)
            a.triggered.connect(lambda _=False, t=text, c=color: self.place_stamp(t, c))
        m.addSeparator()
        m.addAction(icons.icon("format-text", "tone:indigo"), "Sello de texto personalizado…", self.custom_stamp)
        m.addSeparator()
        self._add_logo_stamps(m)

    def _add_logo_stamps(self, m):
        from .stamps import logo_stamps, render_template
        for t in logo_stamps()[:10]:
            png, _w, _h = render_template(t, settings().author, scale=1.5)
            a = m.addAction(QIcon(_png_pixmap(png)), t["name"])
            a.triggered.connect(lambda _=False, t=t: self.place_logo_stamp(t))
        m.addAction(icons.icon("plus", "tone:green"), "Crear sello con logo…", self.create_logo_stamp)
        m.addAction(icons.icon("stamper", "tone:magenta"), "Mis sellos…", self.manage_logo_stamps)

    def _fill_logo_menu(self):
        self.logo_menu.clear()
        self._add_logo_stamps(self.logo_menu)

    def logo_stamp_default(self):
        from .stamps import logo_stamps
        items = logo_stamps()
        if items:
            self.place_logo_stamp(items[0])
        else:
            self.create_logo_stamp()

    def place_logo_stamp(self, t: dict):
        from .stamps import render_template
        png, w, h = render_template(t, settings().author)
        self.set_tool("stamp", factory=lambda tab: TL.PlaceImageTool(tab, png, (w, h), "stamp", t["name"]))

    def create_logo_stamp(self):
        from .dialogs.stamps import LogoStampDialog
        dlg = LogoStampDialog(self)
        if dlg.exec() == QDialog.Accepted:
            t = dlg.save()
            self._fill_stamp_menu()
            if self.current_tab() is not None:
                self.place_logo_stamp(t)

    def manage_logo_stamps(self):
        from .dialogs.stamps import ManageStampsDialog
        ManageStampsDialog(self).exec()
        self._fill_stamp_menu()

    def stamp_default(self):
        self.place_stamp(*STAMPS[0])

    def place_stamp(self, text, color, subtitle=None):
        sub = subtitle if subtitle is not None else f"{settings().author} · {_dt.datetime.now():%d/%m/%Y %H:%M}".strip(" ·")
        png, w, h = render_stamp(text, color, sub)
        self.set_tool("stamp", factory=lambda t: TL.PlaceImageTool(t, png, (w, h), "stamp", f"Sello {text}"))

    def custom_stamp(self):
        text, ok = QInputDialog.getText(self, "Sello personalizado", "Texto del sello:")
        if ok and text.strip():
            self.place_stamp(text.strip().upper(), "#383089")

    def _fill_sign_menu(self):
        m = self.sign_menu
        m.clear()
        sigs = SD.saved_signatures()
        for f in sigs[:8]:
            a = m.addAction(QIcon(f), "")
            a.setIconVisibleInMenu(True)
            a.triggered.connect(lambda _=False, p=f: self.place_signature_file(p))
        if sigs:
            m.addSeparator()
        m.addAction(icons.icon("plus"), "Crear firma nueva…", self.create_and_place_signature)
        m.addAction(icons.icon("signature-image"), "Gestionar mis firmas…",
                    lambda: SD.ManageSignaturesDialog(self).exec())
        m.setStyleSheet("QMenu::icon { width: 150px; height: 40px; } QMenu { icon-size: 150px; }")

    def sign_default(self):
        sigs = SD.saved_signatures()
        if sigs:
            self.place_signature_file(sigs[0])
        else:
            self.create_and_place_signature()

    def create_and_place_signature(self):
        dlg = SD.SignatureCreateDialog(self)
        if dlg.exec() == QDialog.Accepted and dlg.png:
            self.place_signature_png(dlg.png)

    def place_signature_file(self, path):
        with open(path, "rb") as fh:
            self.place_signature_png(fh.read())

    def place_signature_png(self, png: bytes):
        img = QImage.fromData(png)
        w, h = img.width(), img.height()
        tw = 150.0
        size = (tw, tw * h / max(w, 1))
        self.set_tool("signature", factory=lambda t: TL.PlaceImageTool(t, png, size, "stamp", "Firma"))
        self.show_status("Haz clic donde quieras firmar (o arrastra para elegir el tamaño).")

    def insert_date(self):
        def cb(pno, rect):
            tab = self.current_tab()
            text = _dt.date.today().strftime("%d/%m/%Y")
            size = float(tool_style_get("freetext.size"))
            r = fitz.Rect(rect.x0, rect.y0, rect.x0 + fitz.get_text_length(text, "helv", size) + 6, rect.y0 + size * 1.6)
            with tab.model.edit("Insertar fecha", pages=[pno]):
                A.add_freetext(tab.model.doc.load_page(pno), r, text, fontsize=size, fontname="helv",
                               text_color=TL_style().rgb("freetext.color"), author=settings().author)
            self.set_tool("select")
        self.set_tool("date", factory=lambda t: TL.RegionTool(t, cb, "Haz clic donde quieras poner la fecha.",
                                                               default_size=(80, 16)))

    def add_image(self):
        f, _ = QFileDialog.getOpenFileName(self, "Añadir imagen", settings().last_dir,
                                           "Imágenes (*.png *.jpg *.jpeg *.bmp *.gif *.tif *.tiff *.webp)")
        if not f:
            return
        settings().last_dir = f
        img = QImage(f)
        if img.isNull():
            QMessageBox.warning(self, APP_NAME, "No se pudo abrir la imagen.")
            return
        w, h = img.width() * 0.75, img.height() * 0.75
        self.set_tool("image", factory=lambda t: TL.PlaceImageTool(t, None, (w, h), "content", "Añadir imagen",
                                                                    filename=f))

    def replace_image(self, tab, pno, xref):
        f, _ = QFileDialog.getOpenFileName(self, "Sustituir imagen", settings().last_dir,
                                           "Imágenes (*.png *.jpg *.jpeg *.bmp *.gif *.tif *.tiff)")
        if not f:
            return
        with tab.model.edit("Sustituir imagen", pages=[pno]):
            IM.replace_image(tab.model.doc.load_page(pno), xref, f)

    def save_image(self, tab, xref):
        data, ext = IM.extract_image_file(tab.model.doc, xref)
        path, _ = QFileDialog.getSaveFileName(self, "Guardar imagen", os.path.join(settings().last_dir,
                                                                                   f"imagen.{ext}"),
                                              f"Imagen (*.{ext})")
        if path:
            with open(path, "wb") as fh:
                fh.write(data)
            self.show_status(f"Imagen guardada: {path}", 5000)

    # =================================================================== páginas
    def target_pages(self, tab=None) -> list[int]:
        tab = tab or self.current_tab()
        if tab is None:
            return []
        if self.side_stack.isVisible() and self.side_stack.currentWidget() is self.thumbs:
            sel = self.thumbs.selected_pages()
            if sel:
                return sel
        return [tab.view.current_page()]

    def page_action(self, name: str, pages: list[int] | None = None):
        tab = self.current_tab()
        if tab is None:
            return
        m = tab.model
        pages = pages or self.target_pages(tab)
        cur = tab.view.current_page()
        try:
            if name == "rotate_left":
                with m.edit("Girar páginas", structural=True):
                    P.rotate_pages(m.doc, pages, -90)
            elif name == "rotate_right":
                with m.edit("Girar páginas", structural=True):
                    P.rotate_pages(m.doc, pages, 90)
            elif name == "delete":
                if len(pages) >= m.page_count:
                    QMessageBox.warning(self, APP_NAME, "No se pueden eliminar todas las páginas.")
                    return
                r = QMessageBox.question(self, "Eliminar páginas",
                                         f"¿Eliminar {'la página' if len(pages) == 1 else 'las páginas'} "
                                         f"{P.format_ranges(pages)}?")
                if r != QMessageBox.Yes:
                    return
                with m.edit("Eliminar páginas", structural=True):
                    P.delete_pages(m.doc, pages)
            elif name == "duplicate":
                with m.edit("Duplicar páginas", structural=True):
                    P.duplicate_pages(m.doc, pages)
            elif name == "insert_blank":
                at = max(pages) + 1
                with m.edit("Insertar página", structural=True):
                    P.insert_blank(m.doc, at)
                tab.view.go_to_page(at)
            elif name == "insert_file":
                self._insert_file_dialog(tab, cur)
            elif name == "extract":
                self.extract_pages(tab, pages)
            elif name == "crop":
                self.crop_margins(tab, pages)
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(self, APP_NAME, f"No se pudo completar la operación:\n{exc}")

    def _insert_file_dialog(self, tab, cur):
        f, _ = QFileDialog.getOpenFileName(self, "Insertar páginas desde", settings().last_dir,
                                           "PDF e imágenes (*.pdf *.png *.jpg *.jpeg *.tif *.tiff *.bmp *.webp)")
        if not f:
            return
        dlg = D.InsertPagesDialog(self, tab.model.page_count, cur, f)
        if dlg.exec() != QDialog.Accepted:
            return
        at, src_pages = dlg.options()
        with tab.model.edit("Insertar páginas", structural=True):
            n = P.insert_from_file(tab.model.doc, f, at, pages=src_pages)
        tab.view.go_to_page(at)
        self.show_status(f"Se han insertado {n} página(s).", 5000)

    def insert_files_at(self, paths, at):
        tab = self.current_tab()
        if tab is None:
            return
        total = 0
        with tab.model.edit("Insertar archivos", structural=True):
            for p in paths:
                n = P.insert_from_file(tab.model.doc, p, at)
                at += n
                total += n
        self.show_status(f"Se han insertado {total} página(s).", 5000)

    def move_pages(self, rows, target):
        tab = self.current_tab()
        if tab is None:
            return
        with tab.model.edit("Reordenar páginas", structural=True):
            new = P.move_pages(tab.model.doc, rows, target)
        if new:
            self.thumbs.list.clearSelection()
            for r in new:
                it = self.thumbs.list.item(r)
                if it:
                    it.setSelected(True)
            tab.view.go_to_page(new[0])

    def extract_pages(self, tab, pages=None):
        pages = D.ask_pages(self, "Extraer páginas", tab.model.page_count, tab.view.current_page(),
                            self.thumbs.selected_pages(), "Extraer…") if pages is None or len(pages) <= 1 else pages
        if not pages:
            return
        base = os.path.splitext(tab.model.title)[0]
        default = os.path.join(settings().last_dir, f"{base}_paginas_{P.format_ranges(pages).replace(', ', '_')}.pdf")
        path, _ = QFileDialog.getSaveFileName(self, "Guardar páginas extraídas", default, PDF_FILTER)
        if not path:
            return
        with open(path, "wb") as fh:
            fh.write(P.extract_pages(tab.model.doc, pages))
        self._offer_open(path, f"Se han extraído {len(pages)} página(s).")

    def split_doc(self):
        tab = self.current_tab()
        if tab is None:
            return
        dlg = D.SplitDialog(self, tab.model.page_count, bool(tab.model.doc.get_toc()))
        if dlg.exec() != QDialog.Accepted:
            return
        mode, value = dlg.groups()
        folder = QFileDialog.getExistingDirectory(self, "Carpeta de destino", settings().last_dir)
        if not folder:
            return
        base = os.path.splitext(tab.model.title)[0]
        try:
            QApplication.setOverrideCursor(Qt.WaitCursor)
            try:
                paths = P.split_document(tab.model.doc, mode, value, folder, base)
            finally:
                QApplication.restoreOverrideCursor()
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(self, APP_NAME, f"No se pudo dividir:\n{exc}")
            return
        r = QMessageBox.information(self, "Dividir documento", f"Se han creado {len(paths)} archivos en:\n{folder}",
                                    QMessageBox.Open | QMessageBox.Ok)
        if r == QMessageBox.Open:
            QDesktopServices.openUrl(QUrl.fromLocalFile(folder))

    def merge_files(self):
        initial = []
        tab = self.current_tab()
        if tab is not None and tab.model.path and not tab.model.modified:
            initial = [tab.model.path]
        dlg = D.MergeDialog(self, initial)
        if dlg.exec() != QDialog.Accepted:
            return
        try:
            QApplication.setOverrideCursor(Qt.WaitCursor)
            try:
                data = P.merge_files(dlg.files.paths())
            finally:
                QApplication.restoreOverrideCursor()
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(self, APP_NAME, f"No se pudieron combinar los archivos:\n{exc}")
            return
        self.add_document(PdfDocument.from_bytes(data, "Combinado.pdf"))
        self.show_status("Documento combinado creado. Guárdalo con Ctrl+S.", 6000)

    def images_to_pdf(self):
        dlg = D.ImagesToPdfDialog(self)
        if dlg.exec() == QDialog.Accepted:
            self._create_from_images(dlg)

    def _create_from_images(self, dlg):
        paths, size, margin = dlg.options()
        try:
            QApplication.setOverrideCursor(Qt.WaitCursor)
            try:
                data = P.images_to_pdf(paths, size, margin)
            finally:
                QApplication.restoreOverrideCursor()
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(self, APP_NAME, f"No se pudo crear el PDF:\n{exc}")
            return
        self.add_document(PdfDocument.from_bytes(data, "Imágenes.pdf"))

    def crop_draw(self):
        def cb(pno, rect):
            tab = self.current_tab()
            pages = self.target_pages(tab)
            if pno not in pages:
                pages = [pno]
            if tab.model.page_count > 1:
                r = QMessageBox.question(self, "Recortar", "¿Aplicar el recorte a todas las páginas?\n"
                                         "(No = solo a la página o páginas seleccionadas)",
                                         QMessageBox.Yes | QMessageBox.No | QMessageBox.Cancel, QMessageBox.No)
                if r == QMessageBox.Cancel:
                    return
                if r == QMessageBox.Yes:
                    pages = list(range(tab.model.page_count))
            with tab.model.edit("Recortar páginas", structural=True):
                P.crop_pages(tab.model.doc, pages, rect)
            self.set_tool("select")
        self.set_tool("crop", factory=lambda t: TL.RegionTool(t, cb, "Recortar: dibuja el área de la página que "
                                                                     "quieres conservar."))

    def crop_margins(self, tab, pages):
        dlg = D.CropDialog(self, tab.model.page_count, tab.view.current_page(), pages)
        if dlg.exec() != QDialog.Accepted:
            return
        margins, reset, pages = dlg.options()
        with tab.model.edit("Recortar páginas", structural=True):
            if reset:
                P.reset_crop(tab.model.doc, pages)
            else:
                for i in pages:
                    page = tab.model.doc.load_page(i)
                    cb = page.cropbox
                    r = fitz.Rect(cb.x0 + margins["left"], cb.y0 + margins["top"], cb.x1 - margins["right"],
                                  cb.y1 - margins["bottom"])
                    P.crop_pages(tab.model.doc, [i], r)

    def watermark(self):
        tab = self.current_tab()
        dlg = D.WatermarkDialog(self, tab.model.page_count, tab.view.current_page(), self.thumbs.selected_pages())
        if dlg.exec() != QDialog.Accepted:
            return
        opts, pages = dlg.options()
        with tab.model.edit("Marca de agua", pages=pages):
            P.add_watermark(tab.model.doc, pages, **opts)

    def page_numbers(self):
        tab = self.current_tab()
        dlg = D.PageNumbersDialog(self, tab.model.page_count, tab.view.current_page(), self.thumbs.selected_pages())
        if dlg.exec() != QDialog.Accepted:
            return
        opts, pages = dlg.options()
        with tab.model.edit("Numerar páginas", pages=pages):
            P.add_page_numbers(tab.model.doc, pages, **opts)

    # =================================================================== comentarios / formularios
    def flatten_annots(self):
        tab = self.current_tab()
        r = QMessageBox.question(self, "Aplanar comentarios",
                                 "Los comentarios, sellos y firmas manuscritas pasarán a formar parte fija de las "
                                 "páginas y ya no se podrán editar.\n\n¿Continuar?")
        if r == QMessageBox.Yes:
            with tab.model.edit("Aplanar comentarios", structural=True):
                A.flatten(tab.model.doc, annots=True, widgets=False)

    def reset_form(self):
        tab = self.current_tab()
        if QMessageBox.question(self, "Restablecer formulario", "¿Vaciar todos los campos del formulario?") == \
                QMessageBox.Yes:
            with tab.model.edit("Restablecer formulario", structural=True):
                F.reset_form(tab.model.doc)

    def flatten_form(self):
        tab = self.current_tab()
        r = QMessageBox.question(self, "Aplanar formulario",
                                 "Los campos pasarán a ser texto fijo y no se podrán volver a editar.\n\n¿Continuar?")
        if r == QMessageBox.Yes:
            with tab.model.edit("Aplanar formulario", structural=True):
                A.flatten(tab.model.doc, annots=False, widgets=True)

    # =================================================================== firma digital
    def digital_sign(self, field=None):
        tab = self.current_tab()
        if tab is None:
            return
        dlg = SD.DigitalSignDialog(self, visible_possible=True)
        if field is not None:
            dlg.visible.setChecked(True)
            dlg.visible.setText("Firma visible en el campo de firma seleccionado")
        if dlg.exec() != QDialog.Accepted:
            return
        opts = dlg.options()
        if field is not None:
            pno, name, rect = field
            self._do_sign(tab, opts, pno, rect, existing_field=name)
        elif opts["visible"]:
            def cb(pno, rect):
                self.set_tool("select")
                self._do_sign(tab, opts, pno, rect)
            self.set_tool("signregion", factory=lambda t: TL.RegionTool(
                t, cb, "Firma digital: dibuja el rectángulo donde aparecerá la firma.", default_size=(200, 60)))
        else:
            self._do_sign(tab, opts, 0, None)

    def _do_sign(self, tab, opts, pno, rect, existing_field=None):
        m = tab.model
        base = os.path.splitext(m.title)[0]
        folder = os.path.dirname(m.path) if m.path else settings().last_dir
        default = os.path.join(folder, f"{base}_firmado.pdf")
        path, _ = QFileDialog.getSaveFileName(self, "Guardar documento firmado", default, PDF_FILTER)
        if not path:
            return
        if not path.lower().endswith(".pdf"):
            path += ".pdf"
        try:
            QApplication.setOverrideCursor(Qt.WaitCursor)
            try:
                data = m.to_bytes(keep_password=False)
                S.sign_pdf(data, path, opts["pfx"], opts["password"], page_index=pno, rect=rect,
                           reason=opts["reason"], location=opts["location"], image_png=opts["image_png"],
                           show_text=opts["show_text"], existing_field=existing_field)
            finally:
                QApplication.restoreOverrideCursor()
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(self, "Firma digital", str(exc))
            return
        m.password = None
        m.was_encrypted = False
        m.reload_from(path)
        settings().add_recent(path)
        tab._signature_warned = False
        tab.infobar.show_message("Documento firmado digitalmente y guardado. Cualquier cambio posterior invalidará "
                                 "la firma.", "certificate-outline", "Verificar firmas", self.verify_signatures)
        self._update_state()

    def verify_signatures(self):
        tab = self.current_tab()
        if tab is None:
            return
        m = tab.model
        if not m.path:
            QMessageBox.information(self, "Firmas digitales", "Guarda el documento para poder verificar sus firmas.")
            return
        if m.modified:
            QMessageBox.information(self, "Firmas digitales", "Se verificará la versión guardada en disco "
                                                              "(los cambios sin guardar no se tienen en cuenta).")
        try:
            with open(m.path, "rb") as fh:
                data = fh.read()
            QApplication.setOverrideCursor(Qt.WaitCursor)
            try:
                results = S.verify_signatures(data)
            finally:
                QApplication.restoreOverrideCursor()
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(self, "Firmas digitales", f"No se pudieron verificar las firmas:\n{exc}")
            return
        SD.VerifyDialog(self, results).exec()

    # =================================================================== conversión
    def _ask_pages(self, title, ok_text="Aceptar"):
        tab = self.current_tab()
        return D.ask_pages(self, title, tab.model.page_count, tab.view.current_page(), self.thumbs.selected_pages(),
                           ok_text)

    def _offer_open(self, path: str, msg: str):
        box = QMessageBox(self)
        box.setWindowTitle(APP_NAME)
        box.setIcon(QMessageBox.Information)
        box.setText(msg)
        box.setInformativeText(path)
        open_btn = box.addButton("Abrir", QMessageBox.AcceptRole)
        folder_btn = box.addButton("Abrir carpeta", QMessageBox.ActionRole)
        box.addButton("Cerrar", QMessageBox.RejectRole)
        box.exec()
        if box.clickedButton() is open_btn:
            if path.lower().endswith(".pdf"):
                self.open_file(path)
            else:
                QDesktopServices.openUrl(QUrl.fromLocalFile(path))
        elif box.clickedButton() is folder_btn:
            QDesktopServices.openUrl(QUrl.fromLocalFile(os.path.dirname(path)))

    def _export_path(self, ext: str, label: str) -> str | None:
        tab = self.current_tab()
        base = os.path.splitext(tab.model.title)[0]
        folder = os.path.dirname(tab.model.path) if tab.model.path else settings().last_dir
        path, _ = QFileDialog.getSaveFileName(self, f"Exportar a {label}", os.path.join(folder, f"{base}.{ext}"),
                                              f"{label} (*.{ext})")
        if not path:
            return None
        if not path.lower().endswith(f".{ext}"):
            path += f".{ext}"
        return path

    def export_word(self):
        pages = self._ask_pages("Exportar a Word", "Continuar…")
        if not pages:
            return
        path = self._export_path("docx", "Documento de Word")
        if not path:
            return
        data = self.model().to_bytes(keep_password=False)
        all_pages = pages if len(pages) != self.model().page_count else None
        try:
            run_in_process(self, "Exportar a Word", "Convirtiendo a Word… Puede tardar un poco.",
                           "editorpdf.ops.convert.pdf_to_word", data, path, all_pages)
        except TaskCancelled:
            return
        except TaskError as exc:
            QMessageBox.critical(self, "Exportar a Word", str(exc))
            return
        self._offer_open(path, "Documento de Word creado.")

    def export_excel(self):
        pages = self._ask_pages("Exportar a Excel", "Continuar…")
        if not pages:
            return
        path = self._export_path("xlsx", "Libro de Excel")
        if not path:
            return
        data = self.model().to_bytes(keep_password=False)
        try:
            n = run_in_process(self, "Exportar a Excel", "Buscando tablas…", "editorpdf.ops.convert.excel_from_bytes",
                               data, pages, path, with_progress=True)
        except TaskCancelled:
            return
        except TaskError as exc:
            QMessageBox.critical(self, "Exportar a Excel", str(exc))
            return
        msg = f"Se han exportado {n} tabla(s) a Excel." if n else \
            "No se han detectado tablas; se ha exportado el texto línea a línea."
        self._offer_open(path, msg)

    def export_images(self):
        tab = self.current_tab()
        dlg = D.ExportImagesDialog(self, tab.model.page_count, tab.view.current_page(), self.thumbs.selected_pages())
        if dlg.exec() != QDialog.Accepted:
            return
        fmt, dpi, pages = dlg.options()
        folder = QFileDialog.getExistingDirectory(self, "Carpeta de destino", settings().last_dir)
        if not folder:
            return
        base = os.path.splitext(tab.model.title)[0]
        data = tab.model.to_bytes(keep_password=False)
        try:
            paths = run_in_process(self, "Exportar imágenes", "Generando imágenes…",
                                   "editorpdf.ops.convert.images_from_bytes", data, pages, folder, base, fmt, dpi,
                                   with_progress=True)
        except TaskCancelled:
            return
        except TaskError as exc:
            QMessageBox.critical(self, "Exportar imágenes", str(exc))
            return
        r = QMessageBox.information(self, "Exportar imágenes", f"Se han creado {len(paths)} imágenes en:\n{folder}",
                                    QMessageBox.Open | QMessageBox.Ok)
        if r == QMessageBox.Open:
            QDesktopServices.openUrl(QUrl.fromLocalFile(folder))

    def export_text(self):
        pages = self._ask_pages("Exportar texto", "Continuar…")
        if not pages:
            return
        path = self._export_path("txt", "Texto")
        if not path:
            return
        from .ops.convert import pdf_to_text
        pdf_to_text(self.model().doc, pages, path, layout=True)
        self._offer_open(path, "Archivo de texto creado.")

    def office_to_pdf(self):
        from .ops.convert import office_available
        if office_available() is None:
            QMessageBox.information(self, "Office a PDF", "Para convertir documentos de Office necesitas tener "
                                    + ("instalado LibreOffice (gratuito, libreoffice.org)." if IS_MAC else
                                       "instalado Microsoft Office o LibreOffice."))
            return
        f, _ = QFileDialog.getOpenFileName(self, "Documento de Office", settings().last_dir,
                                           "Documentos (*.doc *.docx *.rtf *.odt *.txt *.xls *.xlsx *.ods *.csv "
                                           "*.ppt *.pptx *.odp)")
        if not f:
            return
        import tempfile
        out = os.path.join(tempfile.mkdtemp(), os.path.splitext(os.path.basename(f))[0] + ".pdf")
        try:
            run_in_process(self, "Office a PDF", f"Convirtiendo «{os.path.basename(f)}»…",
                           "editorpdf.ops.convert.office_to_pdf", f, out)
        except TaskCancelled:
            return
        except TaskError as exc:
            QMessageBox.critical(self, "Office a PDF", str(exc))
            return
        with open(out, "rb") as fh:
            data = fh.read()
        self.add_document(PdfDocument.from_bytes(data, os.path.basename(out)))

    # =================================================================== OCR
    def ocr_document(self):
        tab = self.current_tab()
        if tab is None:
            return
        dlg = D.OcrDialog(self, tab.model.page_count, tab.view.current_page(), self.thumbs.selected_pages())
        if dlg.exec() != QDialog.Accepted:
            return
        lang, dpi, skip, pages = dlg.options()
        data = tab.model.to_bytes(keep_password=False)
        try:
            res = run_in_process(self, "Reconocer texto (OCR)", "Reconociendo texto…",
                                 "editorpdf.ops.ocr.ocr_document", data, pages, lang, dpi, skip, with_progress=True)
        except TaskCancelled:
            return
        except TaskError as exc:
            QMessageBox.critical(self, "OCR", str(exc))
            return
        out, done, skipped = res
        if done:
            tab.model.replace_document(out, "Reconocer texto (OCR)")
        msg = f"Texto reconocido en {done} página(s)."
        if skipped:
            msg += f"\n{skipped} página(s) ya tenían texto y se han omitido."
        if done:
            msg += "\n\nAhora puedes buscar, seleccionar y copiar el texto. Guarda el documento para conservarlo."
        QMessageBox.information(self, "OCR", msg)

    def ocr_region(self):
        def cb(pno, rect):
            from .ops import ocr as O
            tab = self.current_tab()
            lang = settings().get("ocr/lang", "spa")
            try:
                QApplication.setOverrideCursor(Qt.WaitCursor)
                try:
                    text = O.ocr_region(tab.model.doc.load_page(pno), rect, lang)
                finally:
                    QApplication.restoreOverrideCursor()
            except Exception as exc:  # noqa: BLE001
                QMessageBox.critical(self, "OCR", str(exc))
                return
            if not text:
                QMessageBox.information(self, "OCR", "No se ha reconocido texto en esa zona.")
                return
            QApplication.clipboard().setText(text)
            D.ask_text(self, "Texto reconocido (copiado al portapapeles)", "Puedes revisarlo o copiarlo:", text)
        self.set_tool("ocrregion", factory=lambda t: TL.RegionTool(
            t, cb, "Copiar texto de zona: dibuja un rectángulo sobre el texto escaneado."))

    # =================================================================== varios
    def doc_properties(self):
        tab = self.current_tab()
        dlg = D.MetadataDialog(self, tab.model)
        if dlg.exec() == QDialog.Accepted:
            vals = dlg.values()
            meta = dict(tab.model.doc.metadata or {})
            if any((meta.get(k) or "") != v for k, v in vals.items()):
                meta.update(vals)
                with tab.model.edit("Propiedades del documento", pages=[]):
                    tab.model.doc.set_metadata(meta)

    def open_settings(self):
        dlg = D.SettingsDialog(self)
        if dlg.exec() == QDialog.Accepted:
            dlg.apply()
            theme().apply(settings().theme)

    def set_theme(self, mode):
        settings().theme = mode
        theme().apply(mode)

    def toggle_theme(self):
        self.set_theme("light" if theme().is_dark else "dark")

    def _on_theme(self):
        for i in range(self.tabs.count()):
            t = self.tabs.widget(i)
            if isinstance(t, DocumentTab):
                t.view.viewport().update()
        self._fill_stamp_menu()

    def toggle_fullscreen(self):
        if self.isFullScreen():
            self.showNormal()
        else:
            self.showFullScreen()

    def open_external_link(self, uri: str):
        r = QMessageBox.question(self, "Abrir enlace", f"¿Abrir este enlace en el navegador?\n\n{uri}")
        if r == QMessageBox.Yes:
            QDesktopServices.openUrl(QUrl(uri))

    # =================================================================== paneles
    def show_side(self, key: str):
        widgets = {"thumbs": self.thumbs, "outline": self.outline, "comments": self.comments,
                   "search": self.search_panel}
        self._side_key = key
        self.side_stack.setCurrentWidget(widgets[key])
        self.side_box.show()
        for k in widgets:
            self.a[f"side_{k}"].setChecked(k == key)
            self._side_buttons[k].setChecked(k == key)
        self.a["side_toggle"].setChecked(True)

    def toggle_side(self, key: str):
        if self.side_box.isVisible() and self._side_key == key:
            self.toggle_side_panel(False)
        else:
            self.show_side(key)

    def toggle_side_panel(self, visible=None):
        if visible is None:
            visible = not self.side_box.isVisible()
        if visible:
            self.show_side(self._side_key or self._last_side or "thumbs")
            return
        if self._side_key:
            self._last_side = self._side_key
        self.side_box.hide()
        for k in ("thumbs", "outline", "comments", "search"):
            self.a[f"side_{k}"].setChecked(False)
        self.a["side_toggle"].setChecked(False)
        self._side_key = None

    def show_shortcuts(self):
        rows = [("Abrir / Guardar / Guardar como", "Ctrl+O / Ctrl+S / Ctrl+Mayús+S"),
                ("Deshacer / Rehacer", "Ctrl+Z / Ctrl+Mayús+Z" if IS_MAC else "Ctrl+Z / Ctrl+Y"), ("Buscar", "Ctrl+F (siguiente: Ctrl+G)" if IS_MAC else "Ctrl+F (siguiente: F3)"),
                ("Buscar y reemplazar", "Ctrl+Alt+F" if IS_MAC else "Ctrl+H"),
                ("Acercar / Alejar / Ajustar al ancho", "Ctrl++ / Ctrl+- / Ctrl+0"),
                ("Seleccionar / Mano", "Ctrl+1 / Ctrl+2"), ("Imprimir", "Ctrl+P"), ("Cerrar documento", "Ctrl+W"),
                ("Al editar texto: aplicar / cancelar", "Ctrl+Intro / Esc"),
                ("Al editar texto: negrita / cursiva / subrayado", "Ctrl+B / Ctrl+I / Ctrl+U"),
                ("Al editar texto: mover el párrafo", "Alt + flechas (con Mayús: 10 pt)"),
                ("Editar texto: seleccionar varios párrafos", "Ctrl+clic o arrastrar en vacío (todos: Ctrl+A)"),
                ("Párrafos seleccionados: mover / borrar", "Flechas (con Mayús: 10 pt) / Supr"),
                ("Al arrastrar un párrafo: en línea recta / sin guías", "Mayús / Alt"),
                ("Pantalla completa", "⌃⌘F" if IS_MAC else "F11")]
        if IS_MAC:
            rows += [("Ajustes / Minimizar / Ocultar", "Ctrl+, / Ctrl+M / Ctrl+H"),
                     ("Menú contextual", "Clic con dos dedos (o Control+clic)")]
        html = "<table cellspacing='0' cellpadding='5'>" + "".join(
            f"<tr><td>{a}</td><td><b>{kb(b)}</b></td></tr>" for a, b in rows) + "</table>"
        QMessageBox.information(self, "Atajos de teclado", html)

    def show_properties_panel(self, visible):
        if visible is None:
            visible = not self.props.isVisible()
        self.props.setVisible(bool(visible))
        self.a["props_panel"].setChecked(bool(visible))

    def open_search(self, text):
        if self.current_tab() is None:
            return
        self.show_side("search")
        self.search_panel.focus(text)

    def showEvent(self, ev):
        super().showEvent(ev)
        if not getattr(self, "_tour_checked", False):
            self._tour_checked = True
            QTimer.singleShot(700, self._maybe_tour)

    def _maybe_tour(self):
        from PySide6.QtGui import QGuiApplication
        if (settings().get("tour/done", False, bool) or QGuiApplication.platformName() == "offscreen"
                or os.environ.get("EDITORPDF_NO_TOUR")):
            return
        self.start_tour()

    def start_tour(self):
        from .widgets.tour import TourOverlay
        self.set_section(0)
        steps = [
            (self.rail, "El menú de tareas",
             "Elige aquí lo que quieres hacer: Ver, Comentar, Editar, Páginas, Formularios, Firmar o Convertir. "
             "Cada sección tiene su propio color."),
            (self.task_area.pages, "Botones grandes",
             "Aquí aparecen los botones de la sección elegida. Pasa el ratón por encima para ver qué hace cada uno "
             "y su atajo de teclado. Los que tienen una flecha ofrecen más opciones."),
            (self.task_area.hint_bar, "La línea de ayuda",
             "Te explica en todo momento qué hacer con la herramienta que has elegido."),
            (self.header, "Siempre a mano",
             "Guardar, Deshacer y Rehacer están siempre arriba (Ctrl+S, Ctrl+Z y "
             + ("Ctrl+Mayús+Z)." if IS_MAC else "Ctrl+Y).")),
            (self.stack, "¡A trabajar!",
             "Abre un PDF (o arrástralo a la ventana) o elige una de las tareas habituales. Puedes repetir esta "
             "visita cuando quieras en Inicio → Más → Recorrido guiado."),
        ]
        self._tour = TourOverlay(self, steps)

    def compare_dialog(self):
        """Compara el documento abierto (versión nueva) con otra versión y abre el resultado marcado."""
        from .document import open_fitz
        from .ops.compare import compare_documents
        tab = self.current_tab()
        filt = "Documentos PDF (*.pdf)"
        if tab is not None:
            new_doc, new_name = tab.model.doc, tab.model.title
        else:
            f, _ = QFileDialog.getOpenFileName(self, "Comparar: elige la versión NUEVA", settings().last_dir, filt)
            if not f:
                return
            try:
                new_doc, _c = open_fitz(f)
            except Exception as exc:  # noqa: BLE001
                QMessageBox.warning(self, "Comparar", f"No se pudo abrir el archivo:\n{exc}")
                return
            new_name = os.path.basename(f)
        f, _ = QFileDialog.getOpenFileName(self, f"Comparar «{new_name}» con la versión ANTERIOR",
                                           settings().last_dir, filt)
        if not f:
            return
        try:
            old_doc, _c = open_fitz(f)
        except PasswordRequired:
            QMessageBox.warning(self, "Comparar", "El PDF anterior tiene contraseña. Ábrelo, quítale la contraseña "
                                "y vuelve a intentarlo.")
            return
        except Exception as exc:  # noqa: BLE001
            QMessageBox.warning(self, "Comparar", f"No se pudo abrir el archivo:\n{exc}")
            return
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            out, st = compare_documents(old_doc, new_doc)
            data = out.tobytes(garbage=1, deflate=True)
        finally:
            QApplication.restoreOverrideCursor()
        base = os.path.splitext(new_name)[0]
        self.add_document(PdfDocument.from_bytes(data, display_name=f"Comparación - {base}.pdf"))
        self.show_side("comments")
        if not st["pages"]:
            QMessageBox.information(self, "Comparar", "No hay diferencias de texto entre las dos versiones.")
            return
        n = len(st["pages"])
        QMessageBox.information(
            self, "Comparar",
            f"Hay cambios en {n} página{'s' if n != 1 else ''}:\n\n"
            f"  • {st['added']} palabras añadidas (en verde)\n"
            f"  • {st['changed']} palabras cambiadas (en ámbar; la nota dice cómo era antes)\n"
            f"  • {st['removed']} palabras eliminadas (notas rojas)\n\n"
            "Tienes la lista completa en el panel «Comentarios». El resultado es un documento nuevo: "
            "guárdalo si quieres conservarlo.")

    def open_replace(self):
        if self.current_tab() is None:
            return
        self.show_side("search")
        sp = self.search_panel
        if not sp.edit.text().strip():
            sp.edit.setFocus()
        else:
            sp.repl.setFocus()
            sp.repl.selectAll()

    def replace_text(self, all_: bool):
        """Reemplaza en el texto del PDF lo que hay en el panel Buscar (conserva fuente y tamaño)."""
        tab = self.current_tab()
        sp = self.search_panel
        if tab is None:
            return
        needle = sp.edit.text().strip()
        repl = sp.repl.text()
        if not needle:
            self.show_status("Escribe primero el texto que quieres buscar.")
            sp.edit.setFocus()
            return
        case, whole = sp.case.isChecked(), sp.whole.isChecked()
        if all_:
            if not sp.hits or sp._last != (sp.edit.text(), case, whole):
                sp.run()
            n_hits = len(sp.hits)
            if not n_hits:
                self.show_status("No hay nada que reemplazar.")
                return
            r = QMessageBox.question(self, "Reemplazar todo",
                                     f"¿Reemplazar las {n_hits} apariciones de «{needle}» por «{repl}» en todo el "
                                     "documento?\n\nSe conservan la fuente, el tamaño y el color. Puedes deshacerlo "
                                     + kb("con Ctrl+Z."))
            if r != QMessageBox.Yes:
                return
            only, keep = None, 0
        else:
            hit = sp.current_hit()
            if hit is None or sp._last != (sp.edit.text(), case, whole):
                sp.run()
                return
            only, keep = (hit[0], hit[1]), sp.index
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            pages_before = sorted({h[0] for h in sp.hits}) if only is None else [only[0]]
            with tab.model.edit("Reemplazar texto", pages=pages_before):
                n, changed = T.replace_text(tab.model.doc, needle, repl, tab.resolver(), case, whole,
                                            pages=pages_before, only=only)
                tab.model.fonts_inserted = True
        finally:
            QApplication.restoreOverrideCursor()
        for p in changed:
            tab.invalidate_text(p)
        if all_:
            self.show_status(f"Se han hecho {n} reemplazo{'s' if n != 1 else ''}." if n else
                        "No se pudo reemplazar: el texto está partido de forma especial en el PDF.")
        sp.rerun(keep)

    def _goto_search(self, pno, rect):
        v = self.view()
        if v is not None:
            local = v.pdf_rect_to_local(pno, rect)
            v.ensure_visible_rect(pno, local, 120)

    def _search_marks(self, marks, current):
        v = self.view()
        if v is None:
            return
        local = {p: [v.pdf_rect_to_local(p, r) for r in rects] for p, rects in marks.items()}
        v.set_search_marks(local, current)

    def _goto_outline(self, page, y):
        self._view_call("go_to_page", page, 0.0, y if y is not None and y >= 0 else None)

    def _toc_edited(self, toc):
        tab = self.current_tab()
        if tab is None:
            return
        with tab.model.edit("Editar marcadores", pages=[]):
            tab.model.doc.set_toc(toc)
        self.outline.refresh()

    # =================================================================== imprimir
    def print_doc(self):
        tab = self.current_tab()
        if tab is None:
            return
        from PySide6.QtPrintSupport import QPrintDialog, QPrinter
        printer = QPrinter(QPrinter.HighResolution)
        printer.setDocName(tab.model.title)
        printer.setFromTo(1, tab.model.page_count)
        dlg = QPrintDialog(printer, self)
        dlg.setWindowTitle("Imprimir")
        dlg.setMinMax(1, tab.model.page_count)
        dlg.setOption(QPrintDialog.PrintPageRange, True)
        dlg.setOption(QPrintDialog.PrintCurrentPage, True)
        if dlg.exec() != QDialog.Accepted:
            return
        doc = tab.model.doc
        if printer.printRange() == QPrinter.PageRange:
            pages = list(range(printer.fromPage() - 1, printer.toPage()))
        elif printer.printRange() == QPrinter.CurrentPage:
            pages = [tab.view.current_page()]
        else:
            pages = list(range(doc.page_count))
        dpi = min(printer.resolution(), 300)
        painter = QPainter()
        if not painter.begin(printer):
            QMessageBox.critical(self, "Imprimir", "No se pudo iniciar la impresión.")
            return
        try:
            with MainThreadProgress(self, "Imprimir", "Enviando páginas a la impresora…") as prog:
                for k, pno in enumerate(pages):
                    if k:
                        printer.newPage()
                    page = doc.load_page(pno)
                    pix = page.get_pixmap(dpi=dpi, alpha=False, annots=True)
                    img = QImage(pix.samples, pix.width, pix.height, pix.stride, QImage.Format_RGB888)
                    target = painter.viewport()
                    size = img.size().scaled(target.size(), Qt.KeepAspectRatio)
                    x = (target.width() - size.width()) // 2
                    y = (target.height() - size.height()) // 2
                    painter.drawImage(target.x() + x, target.y() + y, img.scaled(size, Qt.KeepAspectRatio,
                                                                                 Qt.SmoothTransformation))
                    prog.step(k + 1, len(pages))
        except TaskCancelled:
            printer.abort()
        finally:
            painter.end()
        self.show_status("Documento enviado a la impresora.", 5000)


def _png_pixmap(png: bytes):
    from PySide6.QtGui import QPixmap
    pm = QPixmap()
    pm.loadFromData(png)
    return pm.scaledToHeight(24, Qt.SmoothTransformation)


def TL_style():
    from .toolstyle import tool_style
    return tool_style()


def tool_style_get(key):
    return TL_style().get(key)
