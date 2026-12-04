"""Cinta de opciones (estilo Office): pestañas con grupos de botones."""
from __future__ import annotations

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtGui import QAction, QKeySequence
from PySide6.QtWidgets import (QButtonGroup, QFrame, QHBoxLayout, QLabel, QMenu, QPushButton, QSizePolicy,
                               QStackedWidget, QToolButton, QVBoxLayout, QWidget)

LARGE_ICON = QSize(26, 26)
SMALL_ICON = QSize(16, 16)
BODY_HEIGHT = 86


class RibbonButton(QToolButton):
    def __init__(self, action: QAction, large: bool = True, menu: QMenu | None = None, parent=None,
                 split: bool = False):
        super().__init__(parent)
        self.setObjectName("RibbonButton")
        self.setDefaultAction(action)
        self.setAutoRaise(True)
        self.setFocusPolicy(Qt.NoFocus)
        if large:
            self.setToolButtonStyle(Qt.ToolButtonTextUnderIcon)
            self.setIconSize(LARGE_ICON)
            self.setMinimumWidth(54)
            self.setFixedHeight(64)
            self.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
        else:
            self.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
            self.setIconSize(SMALL_ICON)
            self.setFixedHeight(22)
            self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        if menu is not None:
            self.setMenu(menu)
            self.setPopupMode(QToolButton.MenuButtonPopup if split else QToolButton.InstantPopup)
        tip = action.toolTip()
        sc = action.shortcut().toString()
        if sc and sc not in tip:
            self.setToolTip(f"{tip}  ({sc})")


class RibbonGroup(QWidget):
    def __init__(self, title: str, parent=None):
        super().__init__(parent)
        self.setObjectName("RibbonGroup")
        outer = QVBoxLayout(self)
        outer.setContentsMargins(4, 4, 4, 0)
        outer.setSpacing(0)
        self._row = QHBoxLayout()
        self._row.setSpacing(2)
        self._row.setContentsMargins(0, 0, 0, 0)
        outer.addLayout(self._row, 1)
        lab = QLabel(title)
        lab.setObjectName("RibbonGroupLabel")
        lab.setAlignment(Qt.AlignHCenter | Qt.AlignBottom)
        outer.addWidget(lab)

    def add_large(self, action: QAction, menu: QMenu | None = None, split: bool = False) -> RibbonButton:
        b = RibbonButton(action, True, menu, self, split)
        self._row.addWidget(b, 0, Qt.AlignTop)
        return b

    def add_small_column(self, actions: list, menus: dict | None = None) -> list[RibbonButton]:
        col = QVBoxLayout()
        col.setSpacing(0)
        col.setContentsMargins(0, 0, 0, 0)
        out = []
        for a in actions:
            b = RibbonButton(a, False, (menus or {}).get(a), self)
            col.addWidget(b)
            out.append(b)
        col.addStretch(1)
        self._row.addLayout(col)
        return out

    def add_widget(self, w: QWidget):
        self._row.addWidget(w, 0, Qt.AlignTop)
        return w


class RibbonTab(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._lay = QHBoxLayout(self)
        self._lay.setContentsMargins(6, 0, 6, 0)
        self._lay.setSpacing(2)
        self._lay.addStretch(1)
        self._count = 0

    def add_group(self, title: str) -> RibbonGroup:
        if self._count:
            sep = QFrame()
            sep.setObjectName("RibbonSeparator")
            sep.setFrameShape(QFrame.NoFrame)
            sep.setFixedWidth(1)
            self._lay.insertWidget(self._lay.count() - 1, sep)
        g = RibbonGroup(title)
        self._lay.insertWidget(self._lay.count() - 1, g)
        self._count += 1
        return g


class Ribbon(QWidget):
    tabChanged = Signal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)

        self.header = QFrame()
        self.header.setObjectName("RibbonHeader")
        hl = QHBoxLayout(self.header)
        hl.setContentsMargins(0, 0, 8, 0)
        hl.setSpacing(0)
        self.file_button = QPushButton("Archivo")
        self.file_button.setObjectName("FileButton")
        self.file_button.setCursor(Qt.PointingHandCursor)
        hl.addWidget(self.file_button)
        self.tabbar = QWidget()
        self.tabbar.setObjectName("RibbonTabBar")
        self._tabs_lay = QHBoxLayout(self.tabbar)
        self._tabs_lay.setContentsMargins(4, 0, 0, 0)
        self._tabs_lay.setSpacing(0)
        hl.addWidget(self.tabbar)
        hl.addStretch(1)
        self.title_label = QLabel("")
        self.title_label.setObjectName("AppTitle")
        hl.addWidget(self.title_label)
        self._quick = QHBoxLayout()
        self._quick.setSpacing(2)
        hl.addLayout(self._quick)
        lay.addWidget(self.header)

        self.body = QStackedWidget()
        self.body.setObjectName("RibbonBody")
        self.body.setFixedHeight(BODY_HEIGHT)
        lay.addWidget(self.body)

        self._group = QButtonGroup(self)
        self._group.setExclusive(True)
        self._group.idClicked.connect(self.set_current)

    def add_tab(self, title: str) -> RibbonTab:
        idx = self.body.count()
        btn = QPushButton(title)
        btn.setCheckable(True)
        btn.setCursor(Qt.PointingHandCursor)
        btn.setFocusPolicy(Qt.NoFocus)
        self._group.addButton(btn, idx)
        self._tabs_lay.addWidget(btn)
        tab = RibbonTab()
        self.body.addWidget(tab)
        if idx == 0:
            btn.setChecked(True)
        return tab

    def set_current(self, idx: int):
        self.body.setCurrentIndex(idx)
        b = self._group.button(idx)
        if b is not None and not b.isChecked():
            b.setChecked(True)
        self.tabChanged.emit(idx)

    def current(self) -> int:
        return self.body.currentIndex()

    def set_file_menu(self, menu: QMenu):
        self.file_button.setMenu(menu)

    def add_quick(self, action: QAction):
        """Botón de acceso rápido en la banda superior (iconos claros sobre el color corporativo)."""
        from .. import icons
        b = QToolButton()
        b.setObjectName("QuickButton")
        b.setIconSize(QSize(18, 18))
        b.setAutoRaise(True)
        b.setFocusPolicy(Qt.NoFocus)
        b.setCursor(Qt.PointingHandCursor)
        b.clicked.connect(action.trigger)

        def sync():
            b.setEnabled(action.isEnabled())
            b.setVisible(action.isVisible())
            tip = action.toolTip()
            sc = action.shortcut().toString(QKeySequence.NativeText)
            b.setToolTip(f"{tip} ({sc})" if sc and sc not in tip else tip)

        action.changed.connect(sync)
        sync()
        name = action.property("icon_name")
        if name:
            icons.bind(b, name, icons.HEADER)
        else:
            b.setIcon(action.icon())
        self._quick.addWidget(b)
        return b
