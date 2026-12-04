"""Editor PDF — punto de entrada."""
import multiprocessing
import os
import sys

if __name__ == "__main__":
    multiprocessing.freeze_support()
    # En el ejecutable sin consola no hay stdout/stderr: algunas librerías escriben en ellos.
    if sys.stdout is None:
        sys.stdout = open(os.devnull, "w", encoding="utf-8")
    if sys.stderr is None:
        sys.stderr = open(os.devnull, "w", encoding="utf-8")
    from editorpdf.app import main
    sys.exit(main())
