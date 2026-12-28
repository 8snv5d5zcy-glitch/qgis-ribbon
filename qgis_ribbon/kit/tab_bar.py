"""Reiterleiste (Reiter links, „+“ daneben, Kontur-Stil wie die Tabs des Ribbons) für Karten- und Layout-Reiter."""
from qgis.PyQt.QtCore import QEvent, QPoint, Qt, pyqtSignal
from qgis.PyQt.QtWidgets import QHBoxLayout, QTabBar, QToolButton, QWidget

from .i18n import tr
from . import theme

DIRTY_MARK = " •"


def bar_qss(t):
    c = lambda k: theme.css(k, t)  # noqa: E731
    return "\n".join([
        "#ribbon_map_tabs { background: %s; border-bottom: 1px solid %s; }" % (c("win"), c("div")),
        ("#ribbon_map_tabs QTabBar::tab { background: transparent; color: %s; padding: 3px 12px 4px 12px; "
         "border: 0px; border-bottom: 2px solid transparent; }") % c("muted"),
        "#ribbon_map_tabs QTabBar::tab:selected { color: %s; border-bottom-color: %s; }" % (c("text"), c("acc")),
        "#ribbon_map_tabs QTabBar::tab:hover { color: %s; background: %s; }" % (c("text"), c("hover")),
        ("#ribbon_map_tabs QToolButton { background: transparent; color: %s; border: 0px; border-radius: 3px; "
         "padding: 0px 6px; font-size: 14px; font-weight: bold; }") % c("text"),
        "#ribbon_map_tabs QToolButton:hover { background: %s; color: %s; }" % (c("hover"), c("text")),
        "#ribbon_map_tabs QToolButton::menu-indicator { image: none; width: 0px; }",
    ])


class MapTabBar(QWidget):
    """Reiter links, „+“ daneben; meldet Klicks, Ziehen und Kontextmenüs."""

    tabChosen = pyqtSignal(int)
    tabMoved = pyqtSignal(int, int)
    addRequested = pyqtSignal()
    menuRequested = pyqtSignal(int, QPoint)      # Index (-1: Leiste), globale Position
    renameRequested = pyqtSignal(int)

    def __init__(self, parent=None):
        QWidget.__init__(self, parent)
        self.setObjectName("ribbon_map_tabs")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(4, 2, 4, 0)
        lay.setSpacing(2)
        self.tabs = QTabBar(self)
        self.tabs.setObjectName("ribbon_map_tabbar")
        self.tabs.setDrawBase(False)
        self.tabs.setExpanding(False)
        self.tabs.setMovable(True)
        self.tabs.setUsesScrollButtons(True)
        self.tabs.setElideMode(Qt.TextElideMode.ElideRight)
        self.tabs.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.tabs.customContextMenuRequested.connect(self._tab_menu)
        self.tabs.tabBarClicked.connect(self._clicked)
        # Gewechselt wird nur per Klick (über den Controller); Mausrad und Pfeiltasten der QTabBar
        # würden den Reiter sonst nur in der Leiste umschalten
        self.tabs.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.tabs.installEventFilter(self)
        self.tabs.tabMoved.connect(self.tabMoved.emit)
        self.tabs.tabBarDoubleClicked.connect(self._double_clicked)
        self.plus = QToolButton(self)
        self.plus.setObjectName("ribbon_map_tab_add")
        self.plus.setText("+")
        self.plus.setToolTip(tr("New map tab with its own map theme from the current map"))
        self.plus.clicked.connect(self.addRequested.emit)
        lay.addWidget(self.tabs)
        lay.addWidget(self.plus)
        lay.addStretch(1)
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.customContextMenuRequested.connect(lambda pos: self.menuRequested.emit(-1, self.mapToGlobal(pos)))
        self._filling = False

    def fit_height(self):
        """Höhe der Leiste = Höhe der Reiter (QGIS gibt Werkzeugknöpfen sonst seine Symbolgröße);
        die Reiter nur so breit wie nötig, bei Platzmangel schmaler mit Pfeilen."""
        self.tabs.ensurePolished()
        hint = self.tabs.sizeHint()
        self.tabs.setMaximumWidth(max(hint.width(), 1))   # „+“ direkt neben dem letzten Reiter
        height = max(hint.height(), self.fontMetrics().height() + 8)
        self.plus.setFixedHeight(height)
        margins = self.layout().contentsMargins()
        self.setFixedHeight(height + margins.top() + margins.bottom() + 1)

    def eventFilter(self, obj, event):  # noqa: N802 (Qt)
        if obj is self.tabs and event.type() == QEvent.Type.Wheel:
            return True
        return QWidget.eventFilter(self, obj, event)

    def set_tabs(self, names, active, dirty=False, tips=()):
        """Reiter neu beschriften; ``dirty`` markiert den aktiven Reiter mit „•“."""
        self._filling = True
        try:
            while self.tabs.count() > len(names):
                self.tabs.removeTab(self.tabs.count() - 1)
            while self.tabs.count() < len(names):
                self.tabs.addTab("")
            for i, name in enumerate(names):
                self.tabs.setTabText(i, name + (DIRTY_MARK if dirty and i == active else ""))
                self.tabs.setTabToolTip(i, tips[i] if i < len(tips) else name)
            self.tabs.setCurrentIndex(active)
        finally:
            self._filling = False
        self.fit_height()

    def _clicked(self, index):
        if index >= 0 and not self._filling:
            self.tabChosen.emit(index)

    def _double_clicked(self, index):
        if index >= 0:
            self.renameRequested.emit(index)

    def _tab_menu(self, pos):
        self.menuRequested.emit(self.tabs.tabAt(pos), self.tabs.mapToGlobal(pos))
