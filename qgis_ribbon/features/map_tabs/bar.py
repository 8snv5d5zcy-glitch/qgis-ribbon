"""Reiterleiste über der Hauptkarte (Kartenreiter) und ihr Einbau ins Hauptfenster.

``MapTabBar`` ist die Leiste (Reiter links, „+“ daneben, Kontur-Stil wie die Tabs des Ribbons).
``MapTabsUi`` verbindet sie mit ``qgis_integration.map_tabs.MapTabController`` und setzt sie über
den Stapel der Hauptkarte in das ``QGridLayout`` des ``centralWidget`` von QGIS: Alle Einträge
rücken eine Zeile tiefer, die Leiste kommt in die frei gewordene oberste Zeile. Die Karte wird
nicht umgehängt. ``uninstall()`` setzt die Einträge auf ihre alten Zellen zurück und stellt die
Zeilenstreckung her; die dabei angelegte leere Zeile bleibt ohne Höhe (``QGridLayout`` kann Zeilen
nicht entfernen), die Karte hat danach dieselbe Größe wie vorher.
"""
from qgis.core import Qgis
from qgis.PyQt import sip
from qgis.PyQt.QtWidgets import QInputDialog, QMenu, QStackedWidget, QWidget

from ...kit.i18n import tr
from ...kit import motifs, theme
from ...kit import lifetime

from ...kit.tab_bar import DIRTY_MARK, MapTabBar, bar_qss  # noqa: F401 (DIRTY_MARK für Aufrufer)


class MapTabsUi(object):
    """Leiste über der Hauptkarte, verbunden mit dem Controller; Ein- und Ausbau ins Hauptfenster."""

    def __init__(self, iface, controller, user):
        self.iface = iface
        self.controller = controller
        self.user = user
        self.bar = None
        self._cells = None           # [(widget/item, row, col, rowspan, colspan)] vorher
        self._stretch = None
        self._grid = None
        self.menu = None

    # Einbau
    def _grid_and_stack(self):
        central = self.iface.mainWindow().centralWidget()
        grid = central.layout() if central is not None else None
        canvas = self.iface.mapCanvas()
        stack = next((w for w in central.findChildren(QStackedWidget) if w.indexOf(canvas) >= 0), None) \
            if central is not None else None
        if grid is None or stack is None or not hasattr(grid, "getItemPosition"):
            return None, None
        return grid, central

    def install(self):
        if self.bar is not None:
            return True
        grid, central = self._grid_and_stack()
        if grid is None:
            return False
        cells = []
        for i in range(grid.count()):
            item = grid.itemAt(i)
            if item.layout() is not None:
                return False         # Teil-Layouts lassen sich nicht exakt umsetzen (Eltern bleiben gesetzt)
            target = item.widget() or item
            cells.append((target, item.alignment()) + tuple(grid.getItemPosition(i)))
        self._grid = grid
        self._cells = cells
        self._stretch = [grid.rowStretch(r) for r in range(grid.rowCount())]
        columns = max((c + cs for _t, _a, _r, c, _rs, cs in self._cells), default=1)
        self._place(grid, 1)
        for r, value in enumerate(self._stretch):
            grid.setRowStretch(r + 1, value)
        grid.setRowStretch(0, 0)
        self.bar = MapTabBar(central)
        grid.addWidget(self.bar, 0, 0, 1, columns)
        self.bar.tabChosen.connect(self.controller.select)
        self.bar.tabMoved.connect(self.controller.move)
        self.bar.addRequested.connect(lambda: self.controller.add())
        self.bar.renameRequested.connect(self.rename)
        self.bar.menuRequested.connect(self.show_menu)
        self.controller.changed.connect(self.refresh)
        self.controller.dirtyChanged.connect(self.refresh)
        self.controller.ownStyleCreated.connect(self._own_style)
        self.restyle()
        self.refresh()
        return True

    def _place(self, grid, shift):
        """Einträge aus ``_cells`` entnehmen und ``shift`` Zeilen tiefer wieder einsetzen."""
        for target, _a, _r, _c, _rs, _cs in self._cells:
            if isinstance(target, QWidget):
                grid.removeWidget(target)
            else:
                grid.removeItem(target)
        for target, align, r, c, rs, cs in self._cells:
            if isinstance(target, QWidget):
                grid.addWidget(target, r + shift, c, rs, cs, align)
            else:
                grid.addItem(target, r + shift, c, rs, cs, align)
            # Die Widgets gehören QGIS: Python darf sie beim Freigeben der Hülle nie löschen
            # (``removeWidget``/``removeItem`` können den Besitz an Python geben; sonst Absturz)
            sip.transferto(target, None)

    def uninstall(self):
        if self.bar is None:
            return
        try:
            self.controller.changed.disconnect(self.refresh)
            self.controller.dirtyChanged.disconnect(self.refresh)
            self.controller.ownStyleCreated.disconnect(self._own_style)
        except (TypeError, RuntimeError):
            pass
        if self.menu is not None:
            try:
                self.menu.close()
            except RuntimeError:
                pass
            self.menu = None
        grid = self._grid
        grid.removeWidget(self.bar)
        self.bar.hide()
        lifetime.dispose(self.bar)       # Eltern-Widget bleibt Besitzer bis zum Löschen
        self.bar = None
        self._place(grid, 0)
        for r in range(grid.rowCount()):
            grid.setRowStretch(r, self._stretch[r] if r < len(self._stretch) else 0)
        self._cells = None
        self._grid = None

    def restyle(self):
        if self.bar is not None:
            self.bar.setStyleSheet(bar_qss(theme.current()))
            self.bar.fit_height()

    def set_visible(self, on):
        self.user.set_map_tabs_visible(on)
        self._show_bar()
        self.controller.apply_filter()      # ausgeblendet: kein Filter ohne sichtbaren Hinweis

    def _show_bar(self):
        """Sichtbar, wenn eingeschaltet und QGIS die Karte zeigt (nicht seine Willkommensseite)."""
        if self.bar is not None:
            self.bar.setVisible(bool(self.user.map_tabs_visible()) and self.controller.map_shown())

    def refresh(self, *_args):
        if self.bar is None:
            return
        self._show_bar()
        model = self.controller.model
        tips = [(tr("Map theme: %s") % t.theme) if t.theme else tr("No map theme") for t in model.tabs]
        self.bar.set_tabs(model.names(), model.active, self.controller.dirty, tips)

    def _own_style(self, layer, style):
        self.iface.messageBar().pushMessage(
            tr("Map Tabs"), tr("“%s” now has its own style “%s” in this map tab; other map tabs keep theirs.")
            % (layer, style), level=Qgis.MessageLevel.Info, duration=6)

    # Bedienung
    def rename(self, index):
        model = self.controller.model
        if not 0 <= index < len(model):
            return
        name, ok = QInputDialog.getText(self.iface.mainWindow(), tr("Rename Map Tab"), tr("Name:"),
                                        text=model.tabs[index].name)
        if ok:
            self.controller.rename(index, name)

    def build_menu(self, index):
        """Kontextmenü eines Reiters (``index``) bzw. der Leiste (-1)."""
        c = self.controller
        model = c.model
        menu = QMenu(self.iface.mainWindow())
        menu.setStyleSheet(theme.widgets_qss(theme.current()))   # wie die Menüs des Ribbons (hell/dunkel)
        menu.setObjectName("ribbon_map_tab_menu")
        if 0 <= index < len(model):
            tab = model.tabs[index]
            menu.addAction(tr("Rename …"), lambda: self.rename(index)).setObjectName("ribbon_map_tab_rename")
            themes = menu.addMenu(motifs.motif_icon("kartenthemen"), tr("Map Theme"))  # Motiv wie im Layer-Bedienfeld
            themes.setObjectName("ribbon_map_tab_themes")
            none = themes.addAction(tr("No Map Theme"), lambda: c.set_theme(index, None))
            none.setCheckable(True)
            none.setChecked(tab.theme is None)
            names = c.theme_names()
            if names:
                themes.addSeparator()
            for name in names:
                act = themes.addAction(name, lambda n=name: c.set_theme(index, n))
                act.setCheckable(True)
                act.setChecked(name == tab.theme)
            save = menu.addAction(tr("Save to Map Theme") if tab.theme else tr("Save as New Map Theme"),
                                  lambda: c.save_theme(index))
            save.setObjectName("ribbon_map_tab_save")
            save.setEnabled(index == model.active)
            menu.addAction(tr("Duplicate"), lambda: c.duplicate(index)).setObjectName("ribbon_map_tab_duplicate")
            close = menu.addAction(tr("Close"), lambda: c.close(index))
            close.setObjectName("ribbon_map_tab_close")
            close.setEnabled(len(model) > 1)
            menu.addSeparator()
        menu.addAction(tr("New Map Tab"), lambda: c.add()).setObjectName("ribbon_map_tab_new")
        menu.addSeparator()
        only = menu.addAction(tr("Show Only Layers of the Map Theme"))
        only.setObjectName("ribbon_map_tab_filter")
        only.setCheckable(True)
        only.setChecked(self.user.map_tabs_filter())
        only.setToolTip(tr("Hide layers that are not part of the tab's map theme in the Layers panel."))
        only.toggled.connect(self._set_filter)
        auto = menu.addAction(tr("Save Changes to Map Theme When Switching Tabs"))
        auto.setObjectName("ribbon_map_tab_auto_save")
        auto.setCheckable(True)
        auto.setChecked(self.user.map_tabs_auto_save())
        auto.toggled.connect(self.user.set_map_tabs_auto_save)
        hide = menu.addAction(tr("Hide Map Tabs"), lambda: self.set_visible(False))
        hide.setObjectName("ribbon_map_tab_hide")
        menu.setToolTipsVisible(True)
        return menu

    def _set_filter(self, on):
        self.user.set_map_tabs_filter(on)
        self.controller.apply_filter()

    def show_menu(self, index, pos):
        self.menu = self.build_menu(index)
        self.menu.aboutToHide.connect(self.menu.deleteLater)
        self.menu.popup(pos)
