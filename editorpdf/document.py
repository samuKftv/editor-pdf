"""Modelo de documento: envuelve un pymupdf.Document con deshacer/rehacer y guardado seguro."""
from __future__ import annotations

import os
import tempfile
from contextlib import contextmanager

import pymupdf as fitz
from PySide6.QtCore import QObject, Signal

try:
    fitz.TOOLS.mupdf_display_errors(False)
    fitz.TOOLS.mupdf_display_warnings(False)
except Exception:  # noqa: BLE001
    pass

MAX_UNDO_STEPS = 50
MAX_UNDO_BYTES = 600 * 1024 * 1024

IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".bmp", ".gif", ".tif", ".tiff", ".webp", ".jxr", ".pnm", ".pgm", ".ppm"}
OPENABLE_EXTS = {".pdf", ".xps", ".oxps", ".epub", ".cbz", ".fb2", ".svg"} | IMAGE_EXTS


class PasswordRequired(Exception):
    """El PDF está protegido y hace falta contraseña."""


class DocumentError(Exception):
    pass


def open_fitz(path: str, password: str | None = None) -> tuple[fitz.Document, bool]:
    """Abre un archivo (PDF, imagen, XPS…) en memoria. Devuelve (doc_pdf, convertido)."""
    with open(path, "rb") as fh:
        data = fh.read()
    ext = os.path.splitext(path)[1].lower()
    try:
        if ext == ".pdf" or data[:5] == b"%PDF-":
            doc = fitz.open(stream=data, filetype="pdf")
        else:
            doc = fitz.open(stream=data, filetype=ext.lstrip(".") or None)
    except Exception as exc:  # noqa: BLE001
        raise DocumentError(f"No se pudo abrir el archivo:\n{exc}") from exc
    if doc.needs_pass:
        if not password or not doc.authenticate(password):
            raise PasswordRequired()
    converted = False
    if not doc.is_pdf:
        pdf_bytes = doc.convert_to_pdf()
        doc.close()
        doc = fitz.open(stream=pdf_bytes, filetype="pdf")
        converted = True
    if doc.page_count == 0:
        raise DocumentError("El documento no tiene páginas.")
    return doc, converted


class PdfDocument(QObject):
    """Documento abierto en la aplicación.

    Toda modificación debe hacerse dentro de ``with model.edit("Etiqueta", pages=[...]):``
    para que se pueda deshacer y para que las vistas se actualicen.
    """

    pagesChanged = Signal(list)      # índices de página cuyo contenido cambió
    structureChanged = Signal()      # número/orden/tamaño de páginas cambió o se recargó
    modifiedChanged = Signal(bool)
    undoChanged = Signal()
    pathChanged = Signal(str)

    def __init__(self, doc: fitz.Document, path: str | None = None, password: str | None = None,
                 display_name: str | None = None):
        super().__init__()
        self.doc = doc
        self.path = path
        self.password = password
        self.was_encrypted = bool(password)
        self.permissions = doc.permissions if password else None
        self._display_name = display_name
        self._modified = False
        self._undo: list[tuple[str, bytes]] = []
        self._redo: list[tuple[str, bytes]] = []
        self._depth = 0
        self.fonts_inserted = False

    # ------------------------------------------------------------------ apertura
    @classmethod
    def open(cls, path: str, password: str | None = None) -> "PdfDocument":
        doc, converted = open_fitz(path, password)
        if converted:
            name = os.path.splitext(os.path.basename(path))[0] + ".pdf"
            m = cls(doc, None, None, display_name=name)
            m._modified = True
            return m
        return cls(doc, path, password)

    @classmethod
    def new_blank(cls, width: float = 595.0, height: float = 842.0, pages: int = 1) -> "PdfDocument":
        doc = fitz.open()
        for _ in range(max(1, pages)):
            doc.new_page(width=width, height=height)
        m = cls(doc, None, display_name="Sin título.pdf")
        m._modified = True
        return m

    @classmethod
    def from_bytes(cls, data: bytes, display_name: str = "Sin título.pdf") -> "PdfDocument":
        doc = fitz.open(stream=data, filetype="pdf")
        m = cls(doc, None, display_name=display_name)
        m._modified = True
        return m

    # ------------------------------------------------------------------ info
    @property
    def title(self) -> str:
        if self.path:
            return os.path.basename(self.path)
        return self._display_name or "Sin título.pdf"

    @property
    def page_count(self) -> int:
        return self.doc.page_count

    @property
    def modified(self) -> bool:
        return self._modified

    def set_modified(self, value: bool):
        if self._modified != value:
            self._modified = value
            self.modifiedChanged.emit(value)

    def has_signatures(self) -> bool:
        """True si el documento contiene alguna firma digital aplicada (no solo campos vacíos)."""
        try:
            if self.doc.get_sigflags() <= 0:
                return False
            for x in range(1, min(self.doc.xref_length(), 20000)):
                try:
                    if self.doc.xref_get_key(x, "ByteRange")[0] == "array":
                        return True
                except Exception:  # noqa: BLE001  (objetos libres o dañados)
                    continue
            return False
        except Exception:  # noqa: BLE001
            return False

    # ------------------------------------------------------------------ edición
    def _snapshot(self) -> bytes:
        return self.doc.tobytes(garbage=0, deflate=False, encryption=fitz.PDF_ENCRYPT_NONE)

    @contextmanager
    def edit(self, label: str, pages: list[int] | None = None, structural: bool = False):
        """Envuelve una modificación: guarda una instantánea para deshacer y notifica a las vistas."""
        if self._depth > 0:  # ediciones anidadas: solo la exterior crea instantánea
            self._depth += 1
            try:
                yield self.doc
            finally:
                self._depth -= 1
            return
        snap = self._snapshot()
        self._depth = 1
        try:
            yield self.doc
        except Exception:
            self._restore(snap)
            self._depth = 0
            self.structureChanged.emit()
            raise
        self._depth = 0
        self._undo.append((label, snap))
        self._redo.clear()
        self._trim()
        self.set_modified(True)
        self.undoChanged.emit()
        if structural or pages is None:
            self.structureChanged.emit()
        else:
            self.pagesChanged.emit(sorted(set(pages)))

    def _trim(self):
        while len(self._undo) > MAX_UNDO_STEPS:
            self._undo.pop(0)
        total = sum(len(s) for _, s in self._undo)
        while self._undo and total > MAX_UNDO_BYTES and len(self._undo) > 1:
            total -= len(self._undo.pop(0)[1])

    def _restore(self, data: bytes):
        try:
            self.doc.close()
        except Exception:  # noqa: BLE001
            pass
        self.doc = fitz.open(stream=data, filetype="pdf")

    def can_undo(self) -> bool:
        return bool(self._undo)

    def can_redo(self) -> bool:
        return bool(self._redo)

    def undo_label(self) -> str:
        return self._undo[-1][0] if self._undo else ""

    def redo_label(self) -> str:
        return self._redo[-1][0] if self._redo else ""

    def undo(self):
        if not self._undo:
            return
        label, snap = self._undo.pop()
        self._redo.append((label, self._snapshot()))
        self._restore(snap)
        self.set_modified(True)
        self.undoChanged.emit()
        self.structureChanged.emit()

    def redo(self):
        if not self._redo:
            return
        label, snap = self._redo.pop()
        self._undo.append((label, self._snapshot()))
        self._restore(snap)
        self.set_modified(True)
        self.undoChanged.emit()
        self.structureChanged.emit()

    def replace_document(self, data: bytes, label: str = "Cambio"):
        """Sustituye el contenido completo (p. ej. tras OCR) de forma deshacible."""
        snap = self._snapshot()
        self._restore(data)
        self._undo.append((label, snap))
        self._redo.clear()
        self._trim()
        self.set_modified(True)
        self.undoChanged.emit()
        self.structureChanged.emit()

    def reload_from(self, path: str):
        """Recarga desde disco (p. ej. tras firmar digitalmente) y limpia el historial."""
        doc, _ = open_fitz(path, self.password)
        try:
            self.doc.close()
        except Exception:  # noqa: BLE001
            pass
        self.doc = doc
        self.path = path
        self._undo.clear()
        self._redo.clear()
        self.set_modified(False)
        self.undoChanged.emit()
        self.pathChanged.emit(path)
        self.structureChanged.emit()

    # ------------------------------------------------------------------ guardado
    def to_bytes(self, keep_password: bool = True) -> bytes:
        kwargs = dict(garbage=3, deflate=True, deflate_images=False, deflate_fonts=True)
        if keep_password and self.was_encrypted and self.password:
            kwargs.update(
                encryption=fitz.PDF_ENCRYPT_AES_256,
                owner_pw=self.password,
                user_pw=self.password,
                permissions=self.permissions if self.permissions not in (None, -1) else
                int(fitz.PDF_PERM_ACCESSIBILITY | fitz.PDF_PERM_PRINT | fitz.PDF_PERM_COPY
                    | fitz.PDF_PERM_ANNOTATE | fitz.PDF_PERM_FORM | fitz.PDF_PERM_MODIFY
                    | fitz.PDF_PERM_ASSEMBLE | fitz.PDF_PERM_PRINT_HQ),
            )
        else:
            kwargs["encryption"] = fitz.PDF_ENCRYPT_NONE
        if self.fonts_inserted:
            try:
                work = fitz.open(stream=self.doc.tobytes(garbage=0, encryption=fitz.PDF_ENCRYPT_NONE),
                                 filetype="pdf")
                work.subset_fonts()
                return work.tobytes(**kwargs)
            except Exception:  # noqa: BLE001 - si falla el subconjunto, se guarda tal cual
                pass
        return self.doc.tobytes(**kwargs)

    def save(self, path: str | None = None, keep_password: bool = True):
        target = path or self.path
        if not target:
            raise DocumentError("No hay ruta de destino.")
        data = self.to_bytes(keep_password=keep_password)
        directory = os.path.dirname(os.path.abspath(target)) or "."
        fd, tmp = tempfile.mkstemp(prefix=".editorpdf-", suffix=".tmp", dir=directory)
        try:
            with os.fdopen(fd, "wb") as fh:
                fh.write(data)
            os.replace(tmp, target)
        except PermissionError as exc:
            try:
                os.remove(tmp)
            except OSError:
                pass
            raise DocumentError(
                "No se puede escribir el archivo. Puede que esté abierto en otro programa "
                "o que no tengas permisos en esa carpeta."
            ) from exc
        except Exception:
            try:
                os.remove(tmp)
            except OSError:
                pass
            raise
        if not keep_password:
            self.was_encrypted = False
            self.password = None
        if self.path != target:
            self.path = target
            self.pathChanged.emit(target)
        self.set_modified(False)

    def close(self):
        try:
            self.doc.close()
        except Exception:  # noqa: BLE001
            pass
