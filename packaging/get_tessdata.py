"""Descarga los datos de reconocimiento de texto (Tesseract) a resources/tessdata.

Uso: python packaging/get_tessdata.py [idiomas...]   (por defecto: spa eng)
"""
import os
import sys
import urllib.request

URL = "https://raw.githubusercontent.com/tesseract-ocr/tessdata/main/{}.traineddata"
DEST = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "resources", "tessdata")


def main(langs):
    os.makedirs(DEST, exist_ok=True)
    for lang in langs:
        path = os.path.join(DEST, f"{lang}.traineddata")
        if os.path.isfile(path) and os.path.getsize(path) > 1_000_000:
            print(f"{lang}: ya existe")
            continue
        print(f"{lang}: descargando…", flush=True)
        tmp = path + ".part"
        urllib.request.urlretrieve(URL.format(lang), tmp)
        os.replace(tmp, path)
        print(f"{lang}: {os.path.getsize(path) // 1024} KB")


if __name__ == "__main__":
    main(sys.argv[1:] or ["spa", "eng"])
