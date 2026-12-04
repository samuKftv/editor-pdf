"""Icono y color de cada acción: el mismo color siempre significa lo mismo.

Azul = archivo y vista · Amarillo/ámbar = resaltar y notas · Verde = guardar, aprobar y Excel ·
Rojo = eliminar y tachar · Magenta = firmas y sellos · Morado = formularios y OCR · Turquesa = páginas.
"""
from __future__ import annotations

# clave de la acción -> (icono MDI, tono)
ACTIONS: dict[str, tuple[str, str]] = {
    # archivo
    "new": ("file-document-plus-outline", "blue"),
    "open": ("folder-open", "amber"),
    "save": ("content-save", "blue"),
    "save_as": ("content-save-edit", "indigo"),
    "print": ("printer", "slate"),
    "props": ("information", "sky"),
    "close": ("close-circle-outline", "red"),
    "settings": ("cog", "slate"),
    "about": ("information", "sky"),
    "quit": ("exit-to-app", "red"),
    "undo": ("undo-variant", "indigo"),
    "redo": ("redo-variant", "indigo"),
    "theme_toggle": ("theme-light-dark", "slate"),
    # herramientas
    "tool_select": ("cursor-default", "indigo"),
    "tool_hand": ("hand-back-right", "amber"),
    "tool_highlight": ("marker", "yellow"),
    "tool_underline": ("format-underline", "green"),
    "tool_strike": ("format-strikethrough-variant", "red"),
    "tool_squiggly": ("wave", "orange"),
    "tool_note": ("note-text", "amber"),
    "tool_freetext": ("format-textbox", "blue"),
    "tool_ink": ("draw", "purple"),
    "tool_rect": ("rectangle-outline", "sky"),
    "tool_ellipse": ("ellipse-outline", "sky"),
    "tool_line": ("vector-line", "sky"),
    "tool_arrow": ("arrow-top-right-thin", "sky"),
    "tool_edittext": ("text-box-edit", "magenta"),
    "tool_addtext": ("format-text", "blue"),
    "tool_editimage": ("image-edit", "green"),
    "tool_whiteout": ("eraser", "orange"),
    "tool_field_text": ("form-textbox", "purple"),
    "tool_field_checkbox": ("checkbox-marked", "green"),
    "tool_field_radio": ("radiobox-marked", "blue"),
    "tool_field_combo": ("form-dropdown", "teal"),
    "tool_field_list": ("format-list-bulleted-square", "teal"),
    "tool_field_signature": ("signature-freehand", "magenta"),
    # vista
    "zoom_in": ("magnify-plus", "blue"),
    "zoom_out": ("magnify-minus", "blue"),
    "fit_width": ("arrow-expand-horizontal", "sky"),
    "fit_page": ("fit-to-page", "sky"),
    "actual_size": ("magnify", "blue"),
    "find": ("text-search", "indigo"),
    "fullscreen": ("fullscreen", "slate"),
    "copy": ("content-copy", "slate"),
    "delete_sel": ("delete", "red"),
    # comentar
    "stamp": ("stamper", "magenta"),
    "flatten_annots": ("layers", "slate"),
    "comments_panel": ("comment-text-multiple", "amber"),
    # editar
    "add_image": ("image-plus", "teal"),
    "watermark": ("water", "sky"),
    "page_numbers": ("numeric-1-box-multiple-outline", "purple"),
    # páginas
    "insert_blank": ("file-plus", "green"),
    "insert_file": ("file-import", "teal"),
    "rotate_left": ("rotate-left", "blue"),
    "rotate_right": ("rotate-right", "blue"),
    "duplicate": ("content-duplicate", "sky"),
    "delete_pages": ("delete", "red"),
    "extract": ("file-export", "orange"),
    "split": ("call-split", "orange"),
    "merge": ("call-merge", "purple"),
    "crop_draw": ("crop", "teal"),
    "crop_margins": ("crop", "teal"),
    # formularios
    "reset_form": ("form-textbox-password", "orange"),
    "flatten_form": ("layers", "slate"),
    # firmar
    "sign_hand": ("draw-pen", "magenta"),
    "my_signatures": ("signature-image", "magenta"),
    "insert_date": ("calendar-today", "orange"),
    "sign_digital": ("certificate", "green"),
    "verify_sigs": ("shield-check", "green"),
    "create_cert": ("key", "amber"),
    # convertir
    "to_word": ("microsoft-word", "word"),
    "to_excel": ("microsoft-excel", "excel"),
    "to_images": ("file-image", "orange"),
    "to_text": ("file-document", "slate"),
    "from_images": ("image-multiple", "orange"),
    "from_office": ("microsoft-office", "red"),
    "ocr": ("text-recognition", "purple"),
    "ocr_region": ("selection-drag", "purple"),
    # paneles
    "side_thumbs": ("view-grid", "teal"),
    "side_outline": ("bookmark", "orange"),
    "side_comments": ("comment-text-multiple", "amber"),
    "side_search": ("text-search", "indigo"),
    "props_panel": ("tune-variant", "slate"),
    "side_toggle": ("dock-left", "slate"),
    "help_keys": ("keyboard", "slate"),
    "theme_light": ("white-balance-sunny", "amber"),
    "theme_dark": ("weather-night", "indigo"),
    "theme_system": ("monitor", "slate"),
}

# secciones del menú lateral -> (icono, tono)
SECTIONS: dict[str, tuple[str, str]] = {
    "home": ("home", "indigo"),
    "view": ("eye", "blue"),
    "comment": ("comment-text", "amber"),
    "edit": ("pencil", "magenta"),
    "pages": ("file-document-multiple", "teal"),
    "forms": ("form-select", "purple"),
    "sign": ("draw-pen", "orange"),
    "convert": ("swap-horizontal-circle", "green"),
}
