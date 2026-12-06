# -*- mode: python ; coding: utf-8 -*-
# Compilación con PyInstaller:  pyinstaller --noconfirm packaging/editor-pdf.spec
# En Windows genera dist/EditorPDF/EditorPDF.exe; en macOS, además, dist/EditorPDF.app.
import os
import re
import sys

from PyInstaller.utils.hooks import collect_data_files, collect_submodules

ROOT = os.path.abspath(os.path.join(SPECPATH, ".."))
with open(os.path.join(ROOT, "editorpdf", "__init__.py"), encoding="utf-8") as fh:
    VERSION = re.search(r'__version__\s*=\s*"([^"]+)"', fh.read()).group(1)

tessdata = os.path.join(ROOT, "resources", "tessdata")
if not any(f.endswith(".traineddata") for f in os.listdir(tessdata)):
    raise SystemExit("Faltan los datos de OCR: ejecuta  python packaging/get_tessdata.py")

datas = [(os.path.join(ROOT, "resources"), "resources")]
datas += collect_data_files("qtawesome")
datas += collect_data_files("pyhanko")
datas += collect_data_files("pyhanko_certvalidator")
datas += collect_data_files("pdf2docx")

hiddenimports = ["editorpdf.ops.convert", "editorpdf.ops.ocr", "editorpdf.ops.sign", "editorpdf.selftest",
                 "PySide6.QtPrintSupport", "PySide6.QtSvg"]
hiddenimports += collect_submodules("spylls")
hiddenimports += collect_submodules("pyhanko.sign")
hiddenimports += collect_submodules("pyhanko.pdf_utils")
hiddenimports += collect_submodules("pyhanko_certvalidator")

excludes = ["tkinter", "matplotlib", "IPython", "pytest", "PyQt5", "PyQt6", "PySide2",
            "PySide6.QtWebEngineCore", "PySide6.QtWebEngineWidgets", "PySide6.QtWebEngineQuick",
            "PySide6.QtQuick", "PySide6.QtQml", "PySide6.QtQuickWidgets", "PySide6.Qt3DCore",
            "PySide6.QtMultimedia", "PySide6.QtCharts", "PySide6.QtDataVisualization", "PySide6.QtPdf",
            "PySide6.QtPdfWidgets", "PySide6.QtBluetooth", "PySide6.QtSql", "PySide6.QtDesigner"]

a = Analysis(
    [os.path.join(ROOT, "main.py")],
    pathex=[ROOT],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    runtime_hooks=[],
    excludes=excludes,
    noarchive=False,
)
pyz = PYZ(a.pure)

version_file = None
if sys.platform.startswith("win"):
    from PyInstaller.utils.win32.versioninfo import (FixedFileInfo, StringFileInfo, StringStruct, StringTable,
                                                     VarFileInfo, VarStruct, VSVersionInfo)
    nums = tuple(int(x) for x in (VERSION.split(".") + ["0", "0", "0"])[:4])
    version_file = VSVersionInfo(
        ffi=FixedFileInfo(filevers=nums, prodvers=nums),
        kids=[
            StringFileInfo([StringTable("0C0A04B0", [
                StringStruct("CompanyName", "Editor PDF"),
                StringStruct("FileDescription", "Editor PDF"),
                StringStruct("FileVersion", VERSION),
                StringStruct("InternalName", "EditorPDF"),
                StringStruct("OriginalFilename", "EditorPDF.exe"),
                StringStruct("ProductName", "Editor PDF"),
                StringStruct("ProductVersion", VERSION),
            ])]),
            VarFileInfo([VarStruct("Translation", [0x0C0A, 1200])]),
        ],
    )

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="EditorPDF",
    debug=False,
    strip=False,
    upx=False,
    console=False,
    icon=os.path.join(ROOT, "resources", "icons", "app.ico" if sys.platform.startswith("win") else "app.icns"),
    version=version_file,
    argv_emulation=False,
)
coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name="EditorPDF")

if sys.platform == "darwin":
    app = BUNDLE(
        coll,
        name="EditorPDF.app",
        icon=os.path.join(ROOT, "resources", "icons", "app.icns"),
        bundle_identifier="io.github.samukftv.editorpdf",
        version=VERSION,
        info_plist={
            "CFBundleName": "Editor PDF",
            "CFBundleDisplayName": "Editor PDF",
            "CFBundleShortVersionString": VERSION,
            "CFBundleVersion": VERSION,
            "CFBundleDevelopmentRegion": "es",
            "LSApplicationCategoryType": "public.app-category.productivity",
            "LSMinimumSystemVersion": "14.0",
            "NSHighResolutionCapable": True,
            "NSRequiresAquaSystemAppearance": False,
            "NSHumanReadableCopyright": "Licencia GNU AGPL v3",
            "CFBundleDocumentTypes": [{
                "CFBundleTypeName": "Documento PDF",
                "CFBundleTypeRole": "Editor",
                "LSHandlerRank": "Alternate",
                "LSItemContentTypes": ["com.adobe.pdf"],
            }],
        },
    )
