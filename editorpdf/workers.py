"""Tareas largas: en un proceso aparte (OCR, Word) o en el hilo principal con barra de progreso."""
from __future__ import annotations

import importlib
import multiprocessing as mp
import queue as _queue
import traceback

from PySide6.QtCore import QEventLoop, Qt, QTimer
from PySide6.QtWidgets import QApplication, QProgressDialog


class TaskCancelled(Exception):
    pass


class TaskError(Exception):
    pass


def _child(fn_path: str, args, kwargs, q):
    try:
        mod, name = fn_path.rsplit(".", 1)
        fn = getattr(importlib.import_module(mod), name)

        def progress(a, b):
            try:
                q.put(("progress", int(a), int(b)))
            except Exception:  # noqa: BLE001
                pass

        if kwargs.pop("_with_progress", False):
            kwargs["progress"] = progress
        res = fn(*args, **kwargs)
        q.put(("done", res))
    except Exception as exc:  # noqa: BLE001
        q.put(("error", f"{exc}", traceback.format_exc()))


def _make_dialog(parent, title: str, label: str, determinate: bool) -> QProgressDialog:
    dlg = QProgressDialog(label, "Cancelar", 0, 100 if determinate else 0, parent)
    dlg.setWindowTitle(title)
    dlg.setWindowModality(Qt.WindowModal)
    dlg.setMinimumDuration(0)
    dlg.setAutoClose(False)
    dlg.setAutoReset(False)
    dlg.setMinimumWidth(380)
    dlg.setValue(0)
    dlg.show()
    return dlg


def run_in_process(parent, title: str, label: str, fn_path: str, *args, with_progress: bool = False, **kwargs):
    """Ejecuta ``fn_path`` (módulo.función) en otro proceso mostrando un diálogo de progreso."""
    ctx = mp.get_context("spawn")
    q = ctx.Queue()
    if with_progress:
        kwargs["_with_progress"] = True
    proc = ctx.Process(target=_child, args=(fn_path, args, kwargs, q), daemon=True)
    proc.start()
    dlg = _make_dialog(parent, title, label, with_progress)
    loop = QEventLoop()
    result: dict = {}

    def poll():
        try:
            while True:
                msg = q.get_nowait()
                if msg[0] == "progress":
                    _, a, b = msg
                    if b > 0:
                        dlg.setMaximum(b)
                        dlg.setValue(a)
                        dlg.setLabelText(f"{label}\n{a} de {b}")
                elif msg[0] == "done":
                    result["done"] = msg[1]
                    loop.quit()
                    return
                elif msg[0] == "error":
                    result["error"] = msg[1]
                    loop.quit()
                    return
        except _queue.Empty:
            pass
        except (EOFError, OSError):
            pass
        if dlg.wasCanceled():
            result["cancel"] = True
            loop.quit()
            return
        if not proc.is_alive() and q.empty():
            result.setdefault("error", "El proceso de trabajo terminó inesperadamente.")
            loop.quit()

    timer = QTimer()
    timer.setInterval(80)
    timer.timeout.connect(poll)
    timer.start()
    loop.exec()
    timer.stop()
    dlg.close()
    if "cancel" in result:
        proc.terminate()
        proc.join(2)
        raise TaskCancelled()
    proc.join(5)
    if "error" in result:
        raise TaskError(result["error"])
    return result.get("done")


class MainThreadProgress:
    """Progreso para bucles en el hilo principal: ``with MainThreadProgress(...) as p: p.step(i, n)``."""

    def __init__(self, parent, title: str, label: str):
        self.dlg = _make_dialog(parent, title, label, True)
        self.label = label

    def __enter__(self):
        QApplication.setOverrideCursor(Qt.WaitCursor)
        QApplication.processEvents()
        return self

    def __exit__(self, *exc):
        QApplication.restoreOverrideCursor()
        self.dlg.close()
        return False

    def step(self, a: int, b: int):
        self.dlg.setMaximum(max(b, 1))
        self.dlg.setValue(a)
        self.dlg.setLabelText(f"{self.label}\n{a} de {b}")
        QApplication.processEvents()
        if self.dlg.wasCanceled():
            raise TaskCancelled()

    def cancelled(self) -> bool:
        QApplication.processEvents()
        return self.dlg.wasCanceled()
