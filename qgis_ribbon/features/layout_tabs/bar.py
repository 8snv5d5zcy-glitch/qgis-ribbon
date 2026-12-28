"""Reiterleiste der Layout-Fenster (Fensterverbund aus ``qgis_integration.layout_tabs``).

Gleiche Gestalt wie die Kartenreiter (``map_tab_bar``): Reiter links, „+“ daneben. Jeder Reiter hat
ein ×, das dieses Layout schließt; „+“ legt ein neues Layout an (leer oder aus einer Vorlage, über
``layout_ops`` wie im Ribbon) oder öffnet ein Layout des Projekts oder alle; neue Layouts treten dem Fenster bei
wie jedes geöffnete. Das Kontextmenü löst ein Layout aus dem Fenster oder schaltet die Reiter ab.
"""
from qgis.core import Qgis
from qgis.PyQt.QtCore import QPoint
from qgis.PyQt.QtWidgets import QMenu, QTabBar, QToolButton

from ...kit.i18n import tr
from . import new_layout
from ...kit import activation_guard, theme
from ...kit.tab_bar import MapTabBar, bar_qss

OBJECT_NAME = "ribbon_layout_tabs"


CLOSE_NAME = "ribbon_layout_tab_close"


def layout_bar_qss(t):
    """Wie die Kartenreiter; das × ist ein eigener flacher Knopf (Qts Schließknopf sieht unter Qt5
    und Qt6 verschieden aus, unter Qt6 ein Kasten, rot am aktiven Reiter)."""
    c = lambda k: theme.css(k, t)  # noqa: E731
    return "\n".join([
        bar_qss(t).replace("#ribbon_map_tabs", "#" + OBJECT_NAME),
        ("#%s QToolButton#%s { color: %s; font-size: 13px; font-weight: normal; padding: 0px 3px; }"
         % (OBJECT_NAME, CLOSE_NAME, c("muted"))),
        "#%s QToolButton#%s:hover { color: %s; background: %s; }" % (OBJECT_NAME, CLOSE_NAME, c("text"),
                                                                     c("hover")),
    ])


class LayoutTabBar(MapTabBar):
    def __init__(self, controller, parent=None):
        MapTabBar.__init__(self, parent)
        self.controller = controller
        self.setObjectName(OBJECT_NAME)
        self.tabs.setObjectName("ribbon_layout_tabbar")
        self.tabs.setTabsClosable(False)            # eigene ×-Knöpfe (``_close_buttons``)
        self.plus.setObjectName("ribbon_layout_tab_add")
        self.plus.setToolTip(tr("New layout, or open a layout of the project in this window"))
        self.menu = None
        self.tabChosen.connect(controller.select)
        self.tabMoved.connect(controller.move)
        self.addRequested.connect(self.show_layouts)
        self.menuRequested.connect(self.show_menu)
        self.restyle()

    def restyle(self):
        self.setStyleSheet(layout_bar_qss(theme.current()))
        self.fit_height()

    def set_tabs(self, names, active, dirty=False, tips=()):
        MapTabBar.set_tabs(self, names, active, dirty, tips)
        self._close_buttons()

    def _close_buttons(self):
        side = QTabBar.ButtonPosition.RightSide
        for i in range(self.tabs.count()):
            if self.tabs.tabButton(i, side) is None:
                btn = QToolButton(self.tabs)
                btn.setObjectName(CLOSE_NAME)
                btn.setText("×")
                btn.setToolTip(tr("Close Layout"))
                btn.setAutoRaise(True)
                btn.clicked.connect(lambda _c=False, b=btn: self._close_clicked(b))
                self.tabs.setTabButton(i, side, btn)
        self.fit_height()

    def _close_clicked(self, button):
        side = QTabBar.ButtonPosition.RightSide
        for i in range(self.tabs.count()):
            if self.tabs.tabButton(i, side) is button:
                self.controller.close_tab(i)
                return

    def close_button(self, index):
        return self.tabs.tabButton(index, QTabBar.ButtonPosition.RightSide)

    def _double_clicked(self, index):
        pass                                 # Layouts werden in der Layoutverwaltung umbenannt

    def _popup(self, menu, pos):
        menu.setStyleSheet(theme.widgets_qss(theme.current()))
        menu.aboutToHide.connect(menu.deleteLater)
        self.menu = menu
        activation_guard.watch_menu(menu)
        menu.popup(pos)

    def layouts_menu(self):
        menu = QMenu(self.window())
        menu.setObjectName("ribbon_layout_tabs_open")
        iface = self.controller.iface
        new = menu.addAction(tr("New Layout …"), self._new_layout)
        new.setObjectName("ribbon_layout_tabs_new")
        templates = menu.addMenu(tr("New Layout from Template"))
        templates.setObjectName("ribbon_layout_tabs_template")
        new_layout.fill_template_menu(iface, templates)
        menu.addSeparator()
        layouts = self.controller.project_layouts()
        if not layouts:
            menu.addAction(tr("The project has no layouts.")).setEnabled(False)
        open_names = set(self.controller.names())
        for layout in layouts:
            action = menu.addAction(layout.name(), lambda lay=layout: self.controller.open_layout(lay))
            action.setCheckable(True)
            action.setChecked(layout.name() in open_names)
        if layouts:
            menu.addSeparator()
            every = menu.addAction(tr("Open All Layouts"), self.controller.open_all)
            every.setObjectName("ribbon_layout_tabs_open_all")
            every.setEnabled(bool(self.controller.closed_layouts()))
        return menu

    def _new_layout(self):
        iface = self.controller.iface
        try:
            new_layout.new_layout_here(iface, self.window())
        except RuntimeError as err:
            iface.messageBar().pushMessage(new_layout.LOG_TAG, str(err), level=Qgis.MessageLevel.Warning, duration=8)

    def show_layouts(self):
        self._popup(self.layouts_menu(), self.plus.mapToGlobal(QPoint(0, self.plus.height())))

    def build_menu(self, index):
        menu = QMenu(self.window())
        menu.setObjectName("ribbon_layout_tabs_menu")
        if index >= 0:
            act = menu.addAction(tr("Detach from Window"), lambda: self.controller.detach(index))
            act.setEnabled(len(self.controller.members) > 1)
            menu.addAction(tr("Close Layout"), lambda: self.controller.close_tab(index))
            menu.addSeparator()
        act = menu.addAction(tr("Layouts as Tabs in One Window"))
        act.setCheckable(True)
        act.setChecked(True)
        act.triggered.connect(lambda on: self.controller.set_enabled(bool(on)))
        return menu

    def show_menu(self, index, pos):
        self._popup(self.build_menu(index), pos)


def make_bar(controller, window):
    return LayoutTabBar(controller, window)
