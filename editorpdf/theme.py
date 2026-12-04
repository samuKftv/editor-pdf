"""Temas claro y oscuro (paleta + hoja de estilos) y gestor de tema."""
from __future__ import annotations

from dataclasses import dataclass

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtGui import QColor, QGuiApplication, QPalette
from PySide6.QtWidgets import QApplication, QStyleFactory


# Paleta corporativa (índigo, turquesa y magenta)
BRAND_INDIGO = "#383089"
BRAND_TEAL = "#59bdb3"
BRAND_MAGENTA = "#c80e81"


@dataclass(frozen=True)
class Colors:
    name: str
    bg: str            # fondo de la ventana
    panel: str         # paneles y cinta
    panel_alt: str     # cabeceras, zonas secundarias
    border: str
    text: str
    muted: str
    accent: str
    accent_hover: str
    accent_text: str
    accent_soft: str   # fondo de elementos seleccionados
    hover: str
    pressed: str
    canvas: str        # fondo detrás de las páginas
    input: str
    danger: str
    tooltip_bg: str
    tooltip_text: str
    # colores corporativos
    brand: str = BRAND_INDIGO
    brand2: str = BRAND_TEAL
    brand3: str = BRAND_MAGENTA
    header_bg: str = BRAND_INDIGO      # banda superior (pestañas de la cinta)
    header_text: str = "#ffffff"
    header_muted: str = "#cfcbef"
    header_hover: str = "rgba(255,255,255,0.14)"
    brand2_fg: str = "#2e9488"         # turquesa legible sobre fondo claro (iconos, textos)
    brand3_fg: str = BRAND_MAGENTA


LIGHT = Colors(
    name="light",
    bg="#eef0f3",
    panel="#ffffff",
    panel_alt="#f6f7f9",
    border="#dcdfe4",
    text="#1f2328",
    muted="#6a717c",
    accent=BRAND_INDIGO,
    accent_hover="#2a2470",
    accent_text="#ffffff",
    accent_soft="#e9e7f6",
    hover="#efeff5",
    pressed="#e2e1ee",
    canvas="#e4e7ec",
    input="#ffffff",
    danger="#d93a3a",
    tooltip_bg="#2b2f36",
    tooltip_text="#ffffff",
)

DARK = Colors(
    name="dark",
    bg="#1c1d20",
    panel="#26282c",
    panel_alt="#2c2e33",
    border="#3a3d43",
    text="#e7e8eb",
    muted="#9aa0a9",
    accent="#8a82e6",
    accent_hover="#a39cf0",
    accent_text="#15132e",
    accent_soft="#34325a",
    hover="#33363c",
    pressed="#3d4047",
    canvas="#141517",
    input="#1f2124",
    danger="#ef5350",
    tooltip_bg="#f1f2f4",
    tooltip_text="#1f2328",
    header_bg="#2b2570",
    header_muted="#c4c0ea",
    brand2_fg=BRAND_TEAL,
    brand3_fg="#ec6fb9",
)


def _palette(c: Colors) -> QPalette:
    p = QPalette()
    col = QColor
    p.setColor(QPalette.Window, col(c.bg))
    p.setColor(QPalette.WindowText, col(c.text))
    p.setColor(QPalette.Base, col(c.input))
    p.setColor(QPalette.AlternateBase, col(c.panel_alt))
    p.setColor(QPalette.ToolTipBase, col(c.tooltip_bg))
    p.setColor(QPalette.ToolTipText, col(c.tooltip_text))
    p.setColor(QPalette.PlaceholderText, col(c.muted))
    p.setColor(QPalette.Text, col(c.text))
    p.setColor(QPalette.Button, col(c.panel))
    p.setColor(QPalette.ButtonText, col(c.text))
    p.setColor(QPalette.BrightText, col(c.danger))
    p.setColor(QPalette.Highlight, col(c.accent))
    p.setColor(QPalette.HighlightedText, col(c.accent_text))
    p.setColor(QPalette.Link, col(c.accent))
    p.setColor(QPalette.Light, col(c.panel))
    p.setColor(QPalette.Midlight, col(c.panel_alt))
    p.setColor(QPalette.Mid, col(c.border))
    p.setColor(QPalette.Dark, col(c.border))
    p.setColor(QPalette.Shadow, col("#000000"))
    for role in (QPalette.WindowText, QPalette.Text, QPalette.ButtonText):
        p.setColor(QPalette.Disabled, role, col(c.muted))
    p.setColor(QPalette.Disabled, QPalette.Highlight, col(c.border))
    return p


def _arrow_files(c: Colors) -> dict[str, str]:
    """Flechas SVG para combos y selectores numéricos (Qt solo las admite como archivo en QSS)."""
    import tempfile
    from pathlib import Path
    base = Path(tempfile.gettempdir()) / "EditorPDF-ui"
    base.mkdir(parents=True, exist_ok=True)
    out = {}
    shapes = {"down": "M2 4 L6 8 L10 4", "up": "M2 8 L6 4 L10 8"}
    for state, color in (("", c.muted), ("_dis", c.border)):
        for name, d in shapes.items():
            f = base / f"{name}{state}_{color.strip('#')}.svg"
            if not f.exists():
                f.write_text(f'<svg xmlns="http://www.w3.org/2000/svg" width="12" height="12" viewBox="0 0 12 12">'
                             f'<path d="{d}" fill="none" stroke="{color}" stroke-width="1.6" '
                             f'stroke-linecap="round" stroke-linejoin="round"/></svg>', encoding="utf-8")
            out[name + state] = f.as_posix()
    return out


def _stylesheet(c: Colors) -> str:
    a = _arrow_files(c)
    return f"""
* {{ outline: none; }}
QWidget {{ font-size: 10pt; }}
QMainWindow, QDialog {{ background: {c.bg}; }}
QToolTip {{ background: {c.tooltip_bg}; color: {c.tooltip_text}; border: none;
           padding: 6px 8px; border-radius: 6px; }}

/* ---------- Cabecera corporativa ---------- */
#AppHeader {{ background: {c.header_bg}; border: none; }}
#AppName {{ color: {c.header_text}; font-size: 12pt; font-weight: 700; }}
#DocTitle {{ color: {c.header_muted}; padding-left: 10px; }}
#QuickButton {{ background: transparent; border: none; border-radius: 8px; padding: 5px 10px;
    color: {c.header_text}; font-weight: 600; }}
#QuickButton:hover {{ background: {c.header_hover}; }}
#QuickButton:disabled {{ color: {c.header_muted}; background: transparent; }}

/* ---------- Menú de secciones ---------- */
#NavRail {{ background: {c.panel}; border-right: 1px solid {c.border}; }}
QToolButton#NavButton {{ background: transparent; border: none; border-radius: 12px; color: {c.muted};
    font-size: 9pt; font-weight: 600; padding: 6px 2px 4px 2px; }}
QToolButton#NavButton:hover {{ background: {c.hover}; color: {c.text}; }}
QToolButton#NavButton:checked {{ background: {c.accent_soft}; color: {c.accent}; }}

/* ---------- Botones grandes de la sección ---------- */
#TaskArea {{ background: {c.panel}; border-bottom: 1px solid {c.border}; }}
#TaskButtons, #TaskScroll, #TaskScroll > QWidget > QWidget {{ background: transparent; }}
#TaskTitle {{ color: {c.accent}; font-size: 15pt; font-weight: 700; }}
#TaskSubtitle {{ color: {c.muted}; font-size: 9pt; }}
#TaskSeparator {{ background: {c.border}; border: none; }}
QToolButton#TaskButton {{ background: transparent; border: 1px solid transparent; border-radius: 12px;
    padding: 6px 8px 5px 8px; color: {c.text}; font-weight: 600; }}
QToolButton#TaskButton:hover {{ background: {c.hover}; border: 1px solid {c.border}; }}
QToolButton#TaskButton:pressed {{ background: {c.pressed}; }}
QToolButton#TaskButton:checked {{ background: {c.accent_soft}; border: 1px solid {c.accent}; color: {c.accent}; }}
QToolButton#TaskButton:disabled {{ color: {c.muted}; }}
QToolButton#TaskButton::menu-indicator {{ image: none; width: 0; }}
QToolButton#TaskButton[popupMode="1"] {{ padding-right: 18px; }}
QToolButton#TaskButton::menu-button {{ border: none; width: 16px; border-top-right-radius: 12px;
    border-bottom-right-radius: 12px; }}
QToolButton#TaskButton::menu-button:hover {{ background: {c.pressed}; }}
QToolButton#TaskButton::menu-arrow {{ image: url({a["down"]}); width: 10px; height: 10px; }}
#HintBar {{ background: {c.panel_alt}; border-bottom: 1px solid {c.border}; border-left: 4px solid {c.brand2}; }}
#HintText {{ color: {c.text}; font-size: 10pt; }}

/* ---------- Barra flotante sobre el documento ---------- */
#FloatBar {{ background: {c.panel}; border: 1px solid {c.border}; border-radius: 12px; }}
#FloatBarLabel {{ color: {c.muted}; font-size: 9pt; font-weight: 600; padding: 0 4px; }}
#FloatSeparator {{ background: {c.border}; border: none; }}
QToolButton#FloatButton {{ background: transparent; border: none; border-radius: 9px; padding: 2px;
    color: {c.text}; font-weight: 600; }}
QToolButton#FloatButton:hover {{ background: {c.hover}; }}
QToolButton#FloatButton:checked {{ background: {c.accent_soft}; }}
QToolButton#FloatButton:disabled {{ color: {c.muted}; }}

/* ---------- Recorrido guiado ---------- */
#TourBubble {{ background: {c.panel}; border: 1px solid {c.border}; border-radius: 16px; }}
#TourStep {{ color: {c.brand2_fg}; font-size: 9pt; font-weight: 700; }}
#TourTitle {{ color: {c.accent}; font-size: 14pt; font-weight: 700; }}
#TourText {{ color: {c.text}; font-size: 10.5pt; }}

/* ---------- Barra lateral ---------- */
#SideHead {{ background: {c.panel}; border-bottom: 1px solid {c.border}; }}
QToolButton#SideTab {{ background: transparent; border: none; border-radius: 10px; padding: 3px; }}
QToolButton#SideTab:hover {{ background: {c.hover}; }}
QToolButton#SideTab:checked {{ background: {c.accent_soft}; }}
#SidePanel, #PropsPanel {{ background: {c.panel}; }}
#SidePanel {{ border-right: 1px solid {c.border}; }}
#PropsPanel {{ border-left: 1px solid {c.border}; }}
#PanelTitle {{ font-size: 10pt; font-weight: 600; color: {c.text}; padding: 10px 12px 6px 12px; }}
#PanelSubtitle {{ color: {c.muted}; font-size: 8pt; font-weight: 600; padding: 8px 0 2px 0; }}
#Hint {{ color: {c.muted}; }}

/* ---------- Pestañas de documentos ---------- */
QTabWidget#DocTabs::pane {{ border: none; }}
QTabWidget#DocTabs > QTabBar {{ background: {c.bg}; }}
QTabBar::tab {{ background: transparent; color: {c.muted}; padding: 6px 10px 6px 12px; margin: 4px 2px 0 2px;
    border: 1px solid transparent; border-top-left-radius: 7px; border-top-right-radius: 7px; min-width: 80px; }}
QTabBar::tab:selected {{ background: {c.panel}; color: {c.text}; border: 1px solid {c.border}; border-bottom-color: {c.panel}; }}
QTabBar::tab:hover:!selected {{ background: {c.hover}; }}
QTabBar::close-button {{ subcontrol-position: right; }}

/* ---------- Visor ---------- */
#PdfView {{ background: {c.canvas}; border: none; }}

/* ---------- Controles ---------- */
QPushButton {{ background: {c.panel}; color: {c.text}; border: 1px solid {c.border}; border-radius: 6px;
    padding: 5px 14px; min-height: 18px; }}
QPushButton:hover {{ background: {c.hover}; }}
QPushButton:pressed {{ background: {c.pressed}; }}
QPushButton:disabled {{ color: {c.muted}; background: {c.panel_alt}; }}
QPushButton:default, QPushButton[primary="true"] {{ background: {c.accent}; color: {c.accent_text}; border: 1px solid {c.accent}; }}
QPushButton:default:hover, QPushButton[primary="true"]:hover {{ background: {c.accent_hover}; }}
QPushButton[flat="true"] {{ background: transparent; border: none; }}
QPushButton[flat="true"]:hover {{ background: {c.hover}; }}
QLineEdit, QSpinBox, QDoubleSpinBox, QComboBox, QPlainTextEdit, QTextEdit, QDateEdit {{
    background: {c.input}; color: {c.text}; border: 1px solid {c.border}; border-radius: 6px;
    padding: 4px 6px; selection-background-color: {c.accent}; selection-color: {c.accent_text}; }}
QLineEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus, QComboBox:focus, QPlainTextEdit:focus, QTextEdit:focus {{
    border: 1px solid {c.accent}; }}
QComboBox {{ padding-right: 22px; }}
QComboBox::drop-down {{ subcontrol-origin: padding; subcontrol-position: center right; border: none; width: 22px; }}
QComboBox::down-arrow {{ image: url({a["down"]}); width: 10px; height: 10px; }}
QComboBox::down-arrow:disabled {{ image: url({a["down_dis"]}); }}
QSpinBox, QDoubleSpinBox, QDateEdit {{ padding-right: 20px; }}
QSpinBox::up-button, QDoubleSpinBox::up-button, QDateEdit::up-button {{ subcontrol-origin: border;
    subcontrol-position: top right; width: 18px; border: none; border-left: 1px solid {c.border};
    border-top-right-radius: 6px; background: transparent; }}
QSpinBox::down-button, QDoubleSpinBox::down-button, QDateEdit::down-button {{ subcontrol-origin: border;
    subcontrol-position: bottom right; width: 18px; border: none; border-left: 1px solid {c.border};
    border-bottom-right-radius: 6px; background: transparent; }}
QSpinBox::up-button:hover, QDoubleSpinBox::up-button:hover, QDateEdit::up-button:hover,
QSpinBox::down-button:hover, QDoubleSpinBox::down-button:hover, QDateEdit::down-button:hover {{ background: {c.hover}; }}
QSpinBox::up-arrow, QDoubleSpinBox::up-arrow, QDateEdit::up-arrow {{ image: url({a["up"]}); width: 8px; height: 8px; }}
QSpinBox::down-arrow, QDoubleSpinBox::down-arrow, QDateEdit::down-arrow {{ image: url({a["down"]}); width: 8px; height: 8px; }}
QSpinBox::up-arrow:disabled, QDoubleSpinBox::up-arrow:disabled {{ image: url({a["up_dis"]}); }}
QSpinBox::down-arrow:disabled, QDoubleSpinBox::down-arrow:disabled {{ image: url({a["down_dis"]}); }}
QComboBox QAbstractItemView {{ background: {c.panel}; border: 1px solid {c.border}; selection-background-color: {c.accent_soft};
    selection-color: {c.text}; outline: none; }}
QCheckBox, QRadioButton {{ spacing: 6px; color: {c.text}; }}
QGroupBox {{ border: 1px solid {c.border}; border-radius: 8px; margin-top: 14px; padding: 10px 8px 8px 8px; }}
QGroupBox::title {{ subcontrol-origin: margin; left: 10px; padding: 0 4px; color: {c.muted}; font-weight: 600; }}
QSlider::groove:horizontal {{ height: 4px; background: {c.border}; border-radius: 2px; }}
QSlider::handle:horizontal {{ background: {c.brand2}; width: 14px; height: 14px; margin: -5px 0; border-radius: 7px; }}
QSlider::sub-page:horizontal {{ background: {c.brand2}; border-radius: 2px; }}
QProgressBar {{ background: {c.panel_alt}; border: 1px solid {c.border}; border-radius: 6px; text-align: center; height: 16px; }}
QProgressBar::chunk {{ background: {c.brand2}; border-radius: 5px; }}

QListWidget, QTreeWidget, QListView, QTreeView, QTableWidget {{ background: {c.panel}; border: none; color: {c.text}; }}
QListWidget::item, QTreeWidget::item {{ border-radius: 6px; padding: 3px; }}
QListWidget::item:hover, QTreeWidget::item:hover {{ background: {c.hover}; }}
QListWidget::item:selected, QTreeWidget::item:selected {{ background: {c.accent_soft}; color: {c.text}; }}
QHeaderView::section {{ background: {c.panel_alt}; color: {c.muted}; border: none; border-bottom: 1px solid {c.border}; padding: 4px; }}

QMenu {{ background: {c.panel}; border: 1px solid {c.border}; border-radius: 8px; padding: 5px; }}
QMenu::item {{ padding: 6px 22px 6px 10px; border-radius: 5px; color: {c.text}; }}
QMenu::item:selected {{ background: {c.accent_soft}; }}
QMenu::item:disabled {{ color: {c.muted}; }}
QMenu::separator {{ height: 1px; background: {c.border}; margin: 4px 6px; }}
QMenu::icon {{ padding-left: 6px; }}

QStatusBar {{ background: {c.panel}; border-top: 1px solid {c.border}; color: {c.muted}; }}
QStatusBar::item {{ border: none; }}
QStatusBar QToolButton {{ background: transparent; border: none; border-radius: 5px; padding: 2px; }}
QStatusBar QToolButton:hover {{ background: {c.hover}; }}
QStatusBar QToolButton:checked {{ background: {c.accent_soft}; }}

QScrollBar:vertical {{ background: transparent; width: 12px; margin: 0; }}
QScrollBar::handle:vertical {{ background: {c.border}; min-height: 30px; border-radius: 4px; margin: 2px 3px; }}
QScrollBar::handle:vertical:hover {{ background: {c.muted}; }}
QScrollBar:horizontal {{ background: transparent; height: 12px; margin: 0; }}
QScrollBar::handle:horizontal {{ background: {c.border}; min-width: 30px; border-radius: 4px; margin: 3px 2px; }}
QScrollBar::handle:horizontal:hover {{ background: {c.muted}; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
QSplitter::handle {{ background: transparent; }}

/* ---------- Pantalla de inicio ---------- */
#Welcome, #WelcomeScroll {{ background: {c.bg}; }}
#WelcomeCard {{ background: {c.panel}; border: 1px solid {c.border}; border-radius: 14px; }}
#WelcomeTitle {{ font-size: 22pt; font-weight: 700; color: {c.accent}; }}
#WelcomeBar {{ background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 {c.brand}, stop:0.34 {c.brand}, stop:0.34 {c.brand2}, stop:0.67 {c.brand2}, stop:0.67 {c.brand3}, stop:1 {c.brand3}); min-height: 4px; max-height: 4px; border: none; border-radius: 2px; }}
#WelcomeSubtitle {{ color: {c.muted}; font-size: 11pt; }}
#WelcomeQuestion {{ color: {c.text}; font-size: 13pt; font-weight: 700; }}
#ActionTile {{ background: {c.panel_alt}; border: 1px solid {c.border}; border-radius: 14px; text-align: left;
    padding: 0; min-height: 78px; max-height: 78px; }}
#ActionTile:hover {{ border: 1px solid {c.accent}; background: {c.accent_soft}; }}
#RecentList {{ background: transparent; }}
#RecentList::item {{ padding: 7px 6px; }}
#DropOverlay {{ background: rgba(89,189,179,0.14); border: 2px dashed {c.brand2}; border-radius: 14px; }}

/* ---------- Barra de búsqueda / avisos ---------- */
#FindBar {{ background: {c.panel}; border-bottom: 1px solid {c.border}; }}
#InfoBar {{ background: {c.accent_soft}; border-bottom: 1px solid {c.border}; border-left: 4px solid {c.brand2}; }}
#InfoBar QLabel {{ color: {c.text}; }}
#ColorButton {{ border: 1px solid {c.border}; border-radius: 6px; padding: 2px; min-width: 28px; min-height: 22px; }}
#Swatch {{ border-radius: 9px; border: 1px solid {c.border}; }}
"""


class ThemeManager(QObject):
    """Aplica el tema y avisa cuando cambia (para recolorear iconos)."""

    changed = Signal()

    def __init__(self):
        super().__init__()
        self._mode = "system"
        self.colors: Colors = LIGHT
        hints = QGuiApplication.styleHints()
        if hasattr(hints, "colorSchemeChanged"):
            hints.colorSchemeChanged.connect(self._on_system_changed)

    @property
    def mode(self) -> str:
        return self._mode

    @property
    def is_dark(self) -> bool:
        return self.colors.name == "dark"

    def _system_is_dark(self) -> bool:
        hints = QGuiApplication.styleHints()
        try:
            return hints.colorScheme() == Qt.ColorScheme.Dark
        except Exception:  # noqa: BLE001
            return False

    def _on_system_changed(self, *_):
        if self._mode == "system":
            self.apply(self._mode)

    def apply(self, mode: str):
        self._mode = mode if mode in ("light", "dark", "system") else "system"
        dark = self._mode == "dark" or (self._mode == "system" and self._system_is_dark())
        self.colors = DARK if dark else LIGHT
        app = QApplication.instance()
        if app is None:
            return
        if "Fusion" in QStyleFactory.keys():
            app.setStyle(QStyleFactory.create("Fusion"))
        app.setPalette(_palette(self.colors))
        app.setStyleSheet(_stylesheet(self.colors))
        self.changed.emit()


_tm: ThemeManager | None = None


def theme() -> ThemeManager:
    global _tm
    if _tm is None:
        _tm = ThemeManager()
    return _tm


def colors() -> Colors:
    return theme().colors
