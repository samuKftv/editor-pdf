"""Interfaz por tareas: cabecera corporativa, menú lateral de secciones y botones grandes con texto."""
from __future__ import annotations

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtGui import QAction, QKeySequence
from PySide6.QtWidgets import (QButtonGroup, QFrame, QHBoxLayout, QLabel, QMenu, QScrollArea, QSizePolicy,
                               QStackedWidget, QToolButton, QVBoxLayout, QWidget)

from .. import icons

TASK_ICON = QSize(30, 30)
NAV_ICON = QSize(24, 24)


def _tip_with_shortcut(action: QAction) -> str:
    tip = action.toolTip()
    sc = action.shortcut().toString(QKeySequence.NativeText)
    return f"{tip}  ({sc})" if sc and sc not in tip else tip


class BigButton(QToolButton):
    """Botón grande: icono arriba y nombre debajo."""

    def __init__(self, action: QAction | None = None, menu: QMenu | None = None, split: bool = False,
                 text: str = "", icon_name: str = "", tip: str = "", parent=None):
        super().__init__(parent)
        self.setObjectName("TaskButton")
        self.setToolButtonStyle(Qt.ToolButtonTextUnderIcon)
        self.setIconSize(TASK_ICON)
        self.setAutoRaise(True)
        self.setFocusPolicy(Qt.NoFocus)
        self.setCursor(Qt.PointingHandCursor)
        self.setMinimumWidth(84)
        self.setFixedHeight(80)
        self.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
        if action is not None:
            self.setDefaultAction(action)
            self.setToolTip(_tip_with_shortcut(action))
            action.changed.connect(lambda: self.setToolTip(_tip_with_shortcut(action)))
        else:
            self.setText(text)
            self.setToolTip(tip or text)
            if icon_name:
                icons.bind(self, icon_name)
        if menu is not None:
            self.setMenu(menu)
            self.setPopupMode(QToolButton.MenuButtonPopup if split else QToolButton.InstantPopup)
            self.setProperty("hasMenu", True)


class TaskPage(QWidget):
    """Una sección: título y explicación a la izquierda y fila de botones grandes."""

    def __init__(self, title: str, subtitle: str, parent=None):
        super().__init__(parent)
        outer = QHBoxLayout(self)
        outer.setContentsMargins(14, 8, 10, 8)
        outer.setSpacing(12)
        head = QVBoxLayout()
        head.setSpacing(2)
        t = QLabel(title)
        t.setObjectName("TaskTitle")
        s = QLabel(subtitle)
        s.setObjectName("TaskSubtitle")
        s.setWordWrap(True)
        head.addStretch(1)
        head.addWidget(t)
        head.addWidget(s)
        head.addStretch(1)
        hw = QWidget()
        hw.setLayout(head)
        hw.setFixedWidth(190)
        outer.addWidget(hw)
        sep = QFrame()
        sep.setObjectName("TaskSeparator")
        sep.setFixedWidth(1)
        outer.addWidget(sep)
        holder = QWidget()
        holder.setObjectName("TaskButtons")
        self._row = QHBoxLayout(holder)
        self._row.setContentsMargins(0, 0, 0, 0)
        self._row.setSpacing(4)
        self._row.addStretch(1)
        scroll = QScrollArea()
        scroll.setObjectName("TaskScroll")
        scroll.setWidget(holder)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        scroll.setFixedHeight(96)
        outer.addWidget(scroll, 1)

    def _insert(self, w: QWidget):
        self._row.insertWidget(self._row.count() - 1, w, 0, Qt.AlignVCenter)
        return w

    def add(self, action: QAction, menu: QMenu | None = None, split: bool = False) -> BigButton:
        return self._insert(BigButton(action, menu, split))

    def add_menu(self, text: str, icon_name: str, actions: list[QAction], tip: str = "") -> BigButton:
        menu = QMenu(self)
        for a in actions:
            menu.addAction(a)
        return self._insert(BigButton(None, menu, False, text, icon_name, tip))

    def add_separator(self):
        sep = QFrame()
        sep.setObjectName("TaskSeparator")
        sep.setFixedSize(1, 56)
        self._insert(sep)

    def add_more(self, actions: list) -> BigButton:
        """Botón «Más» con las opciones menos habituales (None = separador)."""
        menu = QMenu(self)
        for a in actions:
            if a is None:
                menu.addSeparator()
            elif isinstance(a, QMenu):
                menu.addMenu(a)
            else:
                menu.addAction(a)
        return self._insert(BigButton(None, menu, False, "Más", "dots-horizontal-circle-outline",
                                      "Más opciones de esta sección"))


class NavRail(QWidget):
    """Menú lateral con las secciones (Inicio, Ver, Comentar…) en botones grandes."""

    sectionChanged = Signal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("NavRail")
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setFixedWidth(104)
        self._lay = QVBoxLayout(self)
        self._lay.setContentsMargins(0, 8, 0, 8)
        self._lay.setSpacing(2)
        self._top = QVBoxLayout()
        self._top.setSpacing(2)
        self._lay.addLayout(self._top)
        self._lay.addStretch(1)
        self._bottom = QVBoxLayout()
        self._bottom.setSpacing(2)
        self._lay.addLayout(self._bottom)
        self._group = QButtonGroup(self)
        self._group.setExclusive(True)
        self._group.idClicked.connect(self._clicked)

    def _button(self, text: str, icon_name: str, tip: str) -> QToolButton:
        b = QToolButton()
        b.setObjectName("NavButton")
        b.setText(text)
        b.setToolTip(tip)
        b.setToolButtonStyle(Qt.ToolButtonTextUnderIcon)
        b.setIconSize(NAV_ICON)
        b.setFixedSize(92, 58)
        b.setCursor(Qt.PointingHandCursor)
        b.setFocusPolicy(Qt.NoFocus)
        icons.bind(b, icon_name)
        return b

    def add_section(self, text: str, icon_name: str, tip: str) -> int:
        idx = len(self._group.buttons())
        b = self._button(text, icon_name, tip)
        b.setCheckable(True)
        self._group.addButton(b, idx)
        self._top.addWidget(b, 0, Qt.AlignHCenter)
        if idx == 0:
            b.setChecked(True)
        return idx

    def add_bottom(self, action: QAction, icon_name: str) -> QToolButton:
        b = self._button(action.text().replace("…", ""), icon_name, action.toolTip())
        b.setFixedSize(92, 50)
        b.clicked.connect(action.trigger)
        self._bottom.addWidget(b, 0, Qt.AlignHCenter)
        return b

    def _clicked(self, idx: int):
        self.sectionChanged.emit(idx)

    def set_current(self, idx: int):
        b = self._group.button(idx)
        if b is not None:
            b.setChecked(True)

    def current(self) -> int:
        return max(0, self._group.checkedId())

    def count(self) -> int:
        return len(self._group.buttons())


class AppHeader(QFrame):
    """Banda superior con el nombre de la aplicación, el documento y accesos rápidos."""

    def __init__(self, app_name: str, icon, parent=None):
        super().__init__(parent)
        self.setObjectName("AppHeader")
        lay = QHBoxLayout(self)
        lay.setContentsMargins(12, 0, 10, 0)
        lay.setSpacing(8)
        logo = QLabel()
        logo.setPixmap(icon.pixmap(QSize(24, 24)))
        lay.addWidget(logo)
        name = QLabel(app_name)
        name.setObjectName("AppName")
        lay.addWidget(name)
        self.title_label = QLabel("")
        self.title_label.setObjectName("DocTitle")
        self.title_label.setTextInteractionFlags(Qt.NoTextInteraction)
        lay.addWidget(self.title_label, 1)
        self._quick = QHBoxLayout()
        self._quick.setSpacing(4)
        lay.addLayout(self._quick)
        self.setFixedHeight(46)

    def add_quick(self, action: QAction, with_text: bool = True) -> QToolButton:
        """Botón rápido con texto (Guardar, Deshacer…) sobre la banda de color."""
        b = QToolButton()
        b.setObjectName("QuickButton")
        b.setToolButtonStyle(Qt.ToolButtonTextBesideIcon if with_text else Qt.ToolButtonIconOnly)
        b.setIconSize(QSize(20, 20))
        b.setAutoRaise(True)
        b.setFocusPolicy(Qt.NoFocus)
        b.setCursor(Qt.PointingHandCursor)
        b.clicked.connect(action.trigger)
        b.setText(action.text().replace("…", ""))

        def sync():
            b.setEnabled(action.isEnabled())
            b.setVisible(action.isVisible())
            b.setToolTip(_tip_with_shortcut(action))

        action.changed.connect(sync)
        sync()
        name = action.property("icon_name")
        if name:
            icons.bind(b, name, icons.HEADER)
        else:
            b.setIcon(action.icon())
        self._quick.addWidget(b)
        return b


class TaskArea(QWidget):
    """Zona de botones de la sección actual y, debajo, la línea de ayuda."""

    def __init__(self, parent=None):
        super().__init__(parent)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        self.pages = QStackedWidget()
        self.pages.setObjectName("TaskArea")
        self.pages.setAttribute(Qt.WA_StyledBackground, True)
        lay.addWidget(self.pages)
        self.hint_bar = QFrame()
        self.hint_bar.setObjectName("HintBar")
        hl = QHBoxLayout(self.hint_bar)
        hl.setContentsMargins(14, 6, 14, 6)
        hl.setSpacing(10)
        self.hint_icon = QLabel()
        hl.addWidget(self.hint_icon)
        self.hint_text = QLabel("")
        self.hint_text.setObjectName("HintText")
        self.hint_text.setWordWrap(True)
        hl.addWidget(self.hint_text, 1)
        lay.addWidget(self.hint_bar)
        self._update_icon()
        from ..theme import theme
        theme().changed.connect(self._update_icon)

    def _update_icon(self):
        from ..theme import colors
        self.hint_icon.setPixmap(icons.icon("lightbulb-on-outline", colors().brand2_fg).pixmap(QSize(20, 20)))

    def add_page(self, title: str, subtitle: str) -> TaskPage:
        p = TaskPage(title, subtitle)
        self.pages.addWidget(p)
        return p

    def set_current(self, idx: int):
        self.pages.setCurrentIndex(idx)

    def set_hint(self, text: str):
        self.hint_text.setText(text)
        self.hint_bar.setVisible(bool(text))
