<p align="center">
  <img src="resources/icons/app.png" width="96" alt="Editor PDF">
</p>

<h1 align="center">Editor PDF</h1>

<p align="center">
  Editor de PDF para Windows y Mac, completo y <b>100 % sin conexión</b>: anota, edita, organiza, rellena, firma y convierte tus documentos sin subir nada a internet.
</p>

---

## Descargar e instalar

### Windows

1. Entra en la sección **[Releases](../../releases/latest)** del repositorio.
2. Descarga `EditorPDF-x.y.z-instalador.exe` y ejecútalo.
   - Si Windows SmartScreen muestra un aviso (el instalador no está firmado), pulsa **Más información → Ejecutar de todas formas**.
   - Durante la instalación puedes elegir crear un acceso directo en el escritorio y usar Editor PDF para abrir los PDF.
3. ¿Prefieres no instalar nada? Descarga `EditorPDF-x.y.z-portable.zip`, descomprímelo y ejecuta `EditorPDF.exe`.

Requisitos: Windows 10 u 11 de 64 bits. No necesita conexión a internet ni cuentas de usuario.

### Mac

1. En **[Releases](../../releases/latest)** descarga `EditorPDF-x.y.z-mac.dmg` y ábrelo.
2. Arrastra **Editor PDF** a la carpeta **Aplicaciones**.
3. La primera vez macOS avisa de que no puede verificar el desarrollador (la aplicación no está firmada con un certificado de Apple). Ábrela una vez, cierra el aviso y ve a **Ajustes del Sistema → Privacidad y seguridad → Abrir igualmente**. Solo hay que hacerlo una vez.
   - Si dice que la aplicación «está dañada», ejecuta en Terminal: `xattr -dr com.apple.quarantine "/Applications/Editor PDF.app"`

Requisitos: Mac con chip Apple (M1 o posterior) y macOS 14 Sonoma o posterior.

En Mac la aplicación sigue las costumbres del sistema: barra de menús arriba (Archivo, Edición, Visualización, Herramientas, Páginas, Firmar, Ventana y Ayuda), **Ajustes** en el menú de la aplicación (⌘,), menú del Dock con los documentos recientes, nombre del documento en la barra de título (⌘+clic en él muestra la carpeta) con el punto de «sin guardar», **Archivo → Mostrar en Finder**, pantalla completa con ⌃⌘F, minimizar con ⌘M y zoom pellizcando el trackpad. Los atajos son los mismos cambiando Ctrl por ⌘ y Alt por ⌥, salvo **Reemplazar (⌥⌘F)** y **Buscar siguiente/anterior (⌘G / ⇧⌘G)**. Para convertir Word, Excel o PowerPoint a PDF hace falta [LibreOffice](https://www.libreoffice.org) (gratuito).

## Funciones

**Fácil de usar**
- Interfaz por tareas con botones grandes y con nombre: menú a la izquierda (Inicio, Ver, Comentar, Editar, Páginas, Formularios, Firmar y Convertir) y, arriba, los botones de cada sección.
- Iconos de color que se reconocen de un vistazo y siempre significan lo mismo: amarillo para resaltar, verde para subrayar, rojo para tachar o eliminar, magenta para firmas y sellos, morado para formularios y OCR… Cada sección tiene su propio color y el botón activo se ilumina con él.
- Una línea de ayuda explica en todo momento qué hacer con la herramienta elegida.
- Pantalla de inicio con las tareas más habituales: editar el texto, firmar, rellenar un formulario, unir PDF, fotos a PDF…
- Recorrido guiado la primera vez que se abre (y cuando quieras en Inicio → Más → Recorrido guiado).
- Reglas en centímetros y cuadrícula de 5 mm opcionales (Ver → Reglas / Cuadrícula).

**Ver y navegar**
- Pestañas para varios documentos, miniaturas, marcadores (índice editable), lista de comentarios y búsqueda con resaltado.
- Zoom, ajuste al ancho o a la página, pantalla completa, tema claro/oscuro (o según Windows) con colores corporativos (índigo, turquesa y magenta).
- Arrastrar y soltar archivos, documentos recientes, deshacer y rehacer hasta 50 pasos (Ctrl+Z / Ctrl+Y).

**Comentar y marcar**
- Resaltar, subrayar, tachar y subrayado ondulado sobre el texto.
- Notas adhesivas, cuadros de texto, dibujo a mano alzada, rectángulos, elipses, líneas y flechas.
- Sellos (Aprobado, Revisado, Confidencial, Borrador… o personalizados) con nombre y fecha.
- Mover, redimensionar y cambiar color, grosor u opacidad de cualquier comentario; aplanarlos.

**Editar contenido**
- Editar el texto existente del PDF conservando fuente, tamaño, color y posición (negrita, cursiva, subrayado…), con un editor completo: espacios, flechas, Inicio/Fin, selección con ratón o Mayús, copiar/pegar y deshacer. El tamaño de la letra se mantiene siempre aunque escribas mucho más texto: el párrafo crece hacia abajo.
- Mover párrafos con total libertad: arrástralos directamente con la herramienta «Editar texto» o, mientras escribes, con el asa «Mover»; cambia el ancho del párrafo con el borde derecho. Unas líneas guía rosas aparecen al acercarlo a otro párrafo (bordes izquierdo y derecho, centro, arriba y abajo) o al centro de la página y lo dejan perfectamente alineado; con Mayús se mueve en línea recta (solo horizontal o solo vertical) y con Alt se mueve libremente, sin guías. Mientras lo mueves ves la distancia en milímetros al párrafo de encima y al borde, y también se ajusta al mismo espacio que ya hay entre otros párrafos.
- Seleccionar varios párrafos (Ctrl+clic, arrastrar en una zona vacía o Ctrl+A) para moverlos con las flechas (1 pt; con Mayús, 10 pt), borrarlos o alinearlos desde la barra flotante: a la izquierda, al centro, a la derecha, arriba, centrados en la página o repartidos con el mismo espacio.
- Barra de formato flotante junto al texto que editas: tamaño, negrita, cursiva, subrayado, color, alineación, Aplicar y Cancelar. Con Alt + flechas mueves el párrafo sin soltar el teclado.
- Corrector ortográfico en español (sin conexión): subraya las palabras mal escritas y, con clic derecho, propone correcciones o permite añadirlas al diccionario.
- Buscar y reemplazar en todo el PDF (Ctrl+H) conservando la fuente, el tamaño y el color.
- Añadir texto nuevo, tapar zonas (típex), insertar, mover, redimensionar, sustituir y eliminar imágenes.
- Marca de agua (texto o imagen) y numeración de páginas.

**Comparar**
- Compara el PDF abierto con otra versión: marca en verde lo añadido, en ámbar lo cambiado (con el texto anterior en la nota) y en rojo lo eliminado; la lista completa queda en el panel Comentarios.

**Organizar páginas**
- Insertar páginas en blanco o desde otros PDF/imágenes, girar, duplicar, eliminar y reordenar arrastrando.
- Extraer páginas, dividir en varios archivos, combinar varios PDF e imágenes, recortar márgenes.

**Formularios y firmas**
- Rellenar formularios; crear campos de texto, casillas, botones de opción, listas y campos de firma.
- Restablecer y aplanar formularios.
- Firma manuscrita (dibujada, escrita o desde una imagen) que se guarda para reutilizarla.
- **Sello del centro**: diseña sellos con tu logo, un título y líneas con la fecha, la hora o tu nombre automáticos (y, si quieres, tu firma). Quedan guardados para ponerlos con un clic.
- **Firma digital** con certificado (.pfx/.p12, por ejemplo el de la FNMT) en formato PAdES, visible o invisible, y verificación de firmas. También puedes crear un certificado personal autofirmado.

**OCR y conversión**
- Reconocimiento de texto (OCR) en español e inglés para hacer buscables y copiables los documentos escaneados, o copiar el texto de una zona.
- Exportar a Word (.docx), Excel (tablas a .xlsx), imágenes (PNG/JPG) y texto.
- Crear PDF desde imágenes y desde documentos de Office (requiere Microsoft Office o LibreOffice instalado).

**Otros**
- Imprimir, propiedades del documento (título, autor, asunto…), apertura de PDF protegidos con contraseña.

## Atajos de teclado

En Mac, Ctrl es ⌘ (Cmd) y Alt es ⌥ (Opción).

| Acción | Atajo |
| --- | --- |
| Abrir / Guardar / Guardar como | Ctrl+O / Ctrl+S / Ctrl+Mayús+S |
| Deshacer / Rehacer | Ctrl+Z / Ctrl+Y |
| Buscar / siguiente / anterior | Ctrl+F / F3 / Mayús+F3 |
| Buscar y reemplazar | Ctrl+H |
| Acercar / Alejar / Ajustar al ancho | Ctrl++ / Ctrl+- / Ctrl+0 |
| Seleccionar / Mano | Ctrl+1 / Ctrl+2 (o mantener la barra espaciadora fuera de un texto) |
| Al editar texto: aplicar / cancelar | Ctrl+Intro (o clic fuera) / Esc |
| Al editar texto: negrita / cursiva / subrayado | Ctrl+B / Ctrl+I / Ctrl+U |
| Al editar texto: mover el párrafo | Alt + flechas (con Mayús: 10 pt) |
| Editar texto: seleccionar varios párrafos | Ctrl+clic, arrastrar en vacío o Ctrl+A |
| Párrafos seleccionados: mover / borrar | Flechas (con Mayús: 10 pt) / Supr |
| Al arrastrar un párrafo: en línea recta / sin guías | Mayús / Alt |
| Imprimir | Ctrl+P |
| Cerrar documento | Ctrl+W |
| Pantalla completa | F11 |

## Desarrollo

Necesitas Python 3.12 o posterior.

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements-dev.txt
python packaging/get_tessdata.py
python main.py
```

Pruebas automáticas:

```bash
python -m pytest -q tests
```

Generar el ejecutable y el instalador en Windows (requiere [Inno Setup 6](https://jrsoftware.org/isinfo.php)):

```bash
pyinstaller --noconfirm packaging/editor-pdf.spec
"C:\Program Files (x86)\Inno Setup 6\ISCC.exe" packaging\installer.iss
```

Generar la aplicación de Mac (en un Mac con chip Apple):

```bash
pyinstaller --noconfirm packaging/editor-pdf.spec   # crea dist/EditorPDF.app
```

### Compilación automática

Cada cambio en `main` se compila en GitHub Actions (pestaña **Actions**) para Windows y para Mac: se ejecutan las pruebas, se genera la aplicación, se comprueba que arranca y se crean el instalador y la versión portable de Windows y la imagen de disco (`.dmg`) de Mac.
Para publicar una versión nueva, actualiza `__version__` en `editorpdf/__init__.py` y crea una etiqueta:

```bash
git tag v1.0.1
git push origin v1.0.1
```

La compilación de la etiqueta publica automáticamente los archivos en **Releases**.

### Estructura

```
main.py                 punto de entrada
editorpdf/
  app.py                arranque, instancia única, traducciones
  mainwindow.py         ventana principal y cinta de opciones
  doctab.py             pestaña de documento
  document.py           modelo de documento con deshacer/rehacer y guardado seguro
  view/                 visor de páginas y herramientas (selección, anotación, edición…)
  ops/                  operaciones sobre PDF (páginas, texto, imágenes, formularios, firma, OCR, conversión)
  widgets/, dialogs/    componentes de la interfaz
resources/              icono y datos de OCR
packaging/              PyInstaller, Inno Setup, icono y descarga de datos de OCR
tests/                  pruebas automáticas
```

## Licencia

Editor PDF se distribuye bajo la licencia **GNU AGPL v3** (ver [LICENSE](LICENSE)), la misma que [PyMuPDF/MuPDF](https://pymupdf.readthedocs.io/), su motor de PDF.
Otras bibliotecas utilizadas: [Qt / PySide6](https://doc.qt.io/qtforpython/) (LGPL), [pyHanko](https://github.com/MatthiasValvekens/pyHanko) (MIT), [pdf2docx](https://github.com/ArtifexSoftware/pdf2docx) (MIT), [openpyxl](https://openpyxl.readthedocs.io/) (MIT), [QtAwesome](https://github.com/spyder-ide/qtawesome) (MIT; iconos Material Design Icons, Apache 2.0) los datos de [Tesseract](https://github.com/tesseract-ocr/tessdata) (Apache 2.0), [spylls](https://github.com/zverok/spylls) (MPL 2.0) y el diccionario español de [LibreOffice](https://github.com/LibreOffice/dictionaries/tree/master/es) (GPL / LGPL / MPL, ver `resources/dict`).
