"""Arranque de la aplicación: instancia única, tema y apertura de archivos."""
from __future__ import annotations

import json
import os
import sys

from PySide6.QtCore import QByteArray, QEvent, QLibraryInfo, QLocale, QObject, Qt, QTimer, QTranslator
from PySide6.QtGui import QFont, QIcon
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import QApplication

from . import APP_ID, APP_NAME, ORG_NAME, __version__
from .settings import resource_path, settings

SERVER_NAME = f"{APP_ID}-instancia-unica"


def _send_to_running(paths: list[str]) -> bool:
    """Si ya hay una ventana abierta, le pasa los archivos y devuelve True."""
    sock = QLocalSocket()
    sock.connectToServer(SERVER_NAME)
    if not sock.waitForConnected(400):
        return False
    sock.write(QByteArray(json.dumps(paths).encode("utf-8")))
    sock.flush()
    sock.waitForBytesWritten(1000)
    sock.disconnectFromServer()
    return True


class SingleInstance:
    def __init__(self, on_files):
        self.on_files = on_files
        self.server = QLocalServer()
        self.server.setSocketOptions(QLocalServer.UserAccessOption)
        if not self.server.listen(SERVER_NAME):
            QLocalServer.removeServer(SERVER_NAME)
            self.server.listen(SERVER_NAME)
        self.server.newConnection.connect(self._new)

    def _new(self):
        while self.server.hasPendingConnections():
            sock = self.server.nextPendingConnection()
            buf = bytearray()

            def ready(s=sock, b=buf):
                b.extend(bytes(s.readAll()))

            def done(s=sock, b=buf):
                ready(s, b)
                try:
                    paths = json.loads(bytes(b).decode("utf-8") or "[]")
                except ValueError:
                    paths = []
                self.on_files(paths)
                s.deleteLater()

            sock.readyRead.connect(ready)
            sock.disconnected.connect(done)


def _install_spanish(app: QApplication):
    """Textos estándar de Qt (diálogos de color, impresión…) y formato de números en español."""
    QLocale.setDefault(QLocale(QLocale.Spanish, QLocale.Spain))
    app._translators = []  # deben vivir tanto como la aplicación
    folders = [QLibraryInfo.path(QLibraryInfo.TranslationsPath)]
    base = getattr(sys, "_MEIPASS", None)
    if base:
        folders += [os.path.join(base, "PySide6", "translations"), os.path.join(base, "PySide6", "Qt", "translations")]
    for name in ("qtbase_es", "qt_es"):
        for folder in folders:
            tr = QTranslator(app)
            if folder and tr.load(name, folder):
                app.installTranslator(tr)
                app._translators.append(tr)
                break


class FileOpenFilter(QObject):
    """macOS entrega los archivos abiertos desde Finder (doble clic, «Abrir con») como eventos, no como argumentos.
    Se guardan hasta que la ventana está lista."""

    def __init__(self, app):
        super().__init__(app)
        self.pending: list[str] = []
        self.handler = None
        app.installEventFilter(self)

    def set_handler(self, handler):
        self.handler = handler
        if self.pending:
            paths, self.pending = self.pending, []
            handler(paths)

    def eventFilter(self, obj, ev):
        if ev.type() == QEvent.FileOpen:
            path = ev.file()
            if path:
                if self.handler is not None:
                    self.handler([path])
                else:
                    self.pending.append(path)
            return True
        return False


def _files_from_argv(argv: list[str]) -> list[str]:
    return [os.path.abspath(a) for a in argv[1:] if not a.startswith("-") and os.path.exists(a)]


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv if argv is None else argv)
    selftest = next((a.split("=", 1)[1] if "=" in a else "selftest.txt" for a in argv if a.startswith("--self-test")),
                    None)
    if selftest:
        if not sys.platform.startswith("win"):
            os.environ["QT_QPA_PLATFORM"] = "offscreen"
        app = QApplication([argv[0]])
        app.setApplicationName(APP_ID + "-selftest")
        app.setOrganizationName(ORG_NAME)
        from .selftest import run
        return run(os.path.abspath(selftest))
    if sys.platform.startswith("win"):
        try:
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(f"{ORG_NAME}.{APP_ID}")
        except Exception:  # noqa: BLE001
            pass
    QApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    app = QApplication(argv)
    app.setApplicationName(APP_ID)
    app.setApplicationDisplayName(APP_NAME)
    app.setOrganizationName(ORG_NAME)
    app.setApplicationVersion(__version__)
    file_events = FileOpenFilter(app) if sys.platform == "darwin" else None
    icon_path = resource_path("icons", "app.ico" if sys.platform.startswith("win") else "app.png")
    if os.path.isfile(icon_path):
        app.setWindowIcon(QIcon(icon_path))
    if sys.platform.startswith("win"):
        f = QFont("Segoe UI", 9)
        app.setFont(f)
    _install_spanish(app)

    files = _files_from_argv(argv)
    if "--nueva-ventana" not in argv and _send_to_running(files):
        return 0

    from .theme import theme
    theme().apply(settings().theme)

    from .mainwindow import MainWindow
    win = MainWindow()

    def open_files(paths):
        for p in paths:
            if os.path.isfile(p):
                win.open_file(p)
        if win.isMinimized():
            win.showNormal()
        win.raise_()
        win.activateWindow()

    single = SingleInstance(open_files)  # noqa: F841  (debe vivir mientras dure la app)
    win.show()
    if file_events is not None:
        if file_events.pending:
            files = files + file_events.pending
            file_events.pending = []
        QTimer.singleShot(0, lambda: file_events.set_handler(open_files))
    if files:
        QTimer.singleShot(0, lambda: open_files(files))
    else:
        QTimer.singleShot(0, win.reopen_session)
    return app.exec()
