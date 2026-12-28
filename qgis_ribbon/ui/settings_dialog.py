"""Dialog „Ribbon-Einstellungen“: Liste der Seiten links, die gewählte Seite rechts.

Die Seiten stehen als Daten in ``PAGES`` (``register``), spätere Pakete hängen eigene an. Eine Seite
ist ein Widget mit ``apply()`` (bei OK; ``False`` = nicht übernehmen) und optional ``revert()`` (bei
Abbrechen), ``problems()`` (OK gesperrt, solange es welche gibt) und dem Signal ``changed``.
Seiten ohne Bezug (``available``) bleiben in der Liste, ausgegraut. Die Schlüssel in ``QgsSettings``
sind dieselben wie vorher; die Seiten rufen dieselben Signale des ``RibbonWidget`` wie das alte
Menü.
"""
from qgis.core import QgsProject
from qgis.PyQt.QtCore import Qt, pyqtSignal
from qgis.PyQt.QtWidgets import (QAction, QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFormLayout,
                                 QGroupBox, QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QMessageBox, QPushButton,
                                 QStackedWidget, QTabWidget, QVBoxLayout, QWidget)

from ..core import labels
from ..kit import theme_tokens
from ..core import shortcut_table as st
from ..kit.i18n import tr
from ..features.georef import session as georef_session
from ..qgis_integration import layout_output, shortcut_source, shortcut_xml
from ..kit import lifetime
from . import guide, keys
from ..kit import theme
from .qt_compat import APP_FILTER

TITLE = tr("Ribbon Settings")
TEXT_OPEN = tr("Settings …")


class PageSpec(object):
    def __init__(self, page_id, title, factory, available, topic):
        self.id = page_id
        self.title = title
        self.factory = factory          # (ribbon_widget, parent) -> Seite
        self.available = available      # (ribbon_widget) -> bool
        self.topic = topic              # Thema der Anleitung


PAGES = []


def register(page_id, title, factory, available=None, topic="index"):
    PAGES.append(PageSpec(page_id, title, factory, available or (lambda _rw: True), topic))


def available_pages(rw):
    """[(Seite, verfügbar)] in der Reihenfolge der Liste."""
    return [(spec, bool(spec.available(rw))) for spec in PAGES]


def _box(text, checked, enabled=True, tip=None):
    box = QCheckBox(text)
    box.setChecked(bool(checked))
    box.setEnabled(bool(enabled))
    if tip:
        box.setToolTip(tip)
    return box


def _column(widget):
    lay = QVBoxLayout(widget)
    lay.setContentsMargins(0, 0, 0, 0)
    return lay


def _note(text):
    label = QLabel(text)
    label.setWordWrap(True)
    label.setObjectName("ribbon_settings_note")
    return label


# Seiten

class GeneralPage(QWidget):
    classicRequested = pyqtSignal()

    def __init__(self, rw, parent=None):
        QWidget.__init__(self, parent)
        self.setObjectName("ribbon_settings_general")
        from . import ribbon_widget as texts
        self.rw = rw
        lay = _column(self)
        self.designer = _box(texts.TEXT_DESIGNER, rw.user.designer_ribbon(), rw.designer_available,
                             tr("Use the ribbon instead of the toolbars in print layout windows."))
        self.designer.setObjectName("ribbon_designer_ribbon")
        self.menubar = _box(texts.TEXT_HIDE_MENUBAR, rw.menubar_hidden, rw.menubar_available,
                            tr("More room for the map. The QGIS menus stay available via the button "
                               "at the left of the Quick Access Toolbar and Alt+letter."))
        self.menubar.setObjectName("ribbon_hide_menubar")
        self.project_tab = _box(tr("Show the Project tab"), rw.user.project_view(), rw.project_view_available,
                                tr("The Project tab at the left of the tabs opens the Start page, recent projects, "
                                   "templates and project settings. Off: the ribbon shows only its tabs. "
                                   "New, Open and Save stay in the Quick Access Toolbar."))
        self.project_tab.setObjectName("ribbon_project_tab")
        self.start_view = _box(tr("Show the Project view when QGIS starts without a project"),
                               rw.user.backstage_start(),
                               rw.project_view_available and rw.user.project_view(),
                               tr("Opens the Start page of the Project view after QGIS has started, "
                                  "unless a project is loaded."))
        self.start_view.setObjectName("ribbon_backstage_start")
        self.project_tab.toggled.connect(self.start_view.setEnabled)
        lay.addWidget(self.designer)
        lay.addWidget(self.menubar)
        lay.addWidget(self.project_tab)
        lay.addWidget(self.start_view)
        lay.addSpacing(12)
        # Beschriftung der Befehle: Ribbon-Namen oder die Namen aus QGIS
        form = QFormLayout()
        self.labels = QComboBox()
        self.labels.setObjectName("ribbon_label_mode")
        for key, text in labels.mode_labels().items():
            self.labels.addItem(text, key)
        self._labels_before = rw.user.label_mode()
        self.labels.setCurrentIndex(max(0, self.labels.findData(self._labels_before)))
        self.labels.setToolTip(tr("Which name the buttons show. The tooltip always shows the other one."))
        form.addRow(tr("Labels"), self.labels)
        lay.addLayout(form)
        self.long_note = _note("")
        self.long_note.setObjectName("ribbon_label_long")
        lay.addWidget(self.long_note)
        row = QHBoxLayout()
        self.shorten = QPushButton(tr("Use shortened QGIS names"))
        self.shorten.setObjectName("ribbon_label_shorten")
        self.shorten.clicked.connect(lambda _c=False: self.labels.setCurrentIndex(self.labels.findData("qgis_short")))
        row.addWidget(self.shorten)
        row.addStretch(1)
        lay.addLayout(row)
        self.labels.currentIndexChanged.connect(self._update_long)
        self._update_long()
        lay.addSpacing(12)
        row = QHBoxLayout()
        self.classic = QPushButton(texts.TEXT_CLASSIC)
        self.classic.setObjectName("ribbon_classic")
        self.classic.setEnabled(rw.classic_available)
        self.classic.clicked.connect(self.classicRequested.emit)
        row.addWidget(self.classic)
        row.addStretch(1)
        lay.addLayout(row)
        lay.addWidget(_note(tr("Hide the ribbon and show the QGIS toolbars. Back via View › Ribbon Interface.")))
        lay.addStretch(1)
        self._before = (self.designer.isChecked(), self.menubar.isChecked())
        self._project_before = self.project_tab.isChecked()

    def label_mode(self):
        return self.labels.currentData()

    def _update_long(self, *_args):
        """Hinweis, wie viele Namen im gewählten Modus das Ribbon breiter machen."""
        mode = self.label_mode()
        count = len(self.rw.long_labels(mode)) if mode != labels.DEFAULT else 0
        if count:
            self.long_note.setText(tr("Long labels: %d. They make the ribbon wider.") % count)
        self.long_note.setVisible(bool(count))
        self.shorten.setVisible(mode == "qgis")

    def apply(self):
        if self.label_mode() != self._labels_before:
            self.rw.set_label_mode(self.label_mode())
        if self.start_view.isEnabled():
            self.rw.user.set_backstage_start(self.start_view.isChecked())
        if self.project_tab.isEnabled() and self.project_tab.isChecked() != self._project_before:
            self.rw.projectViewToggled.emit(self.project_tab.isChecked())
        designer, menubar = self.designer.isChecked(), self.menubar.isChecked()
        if self.designer.isEnabled() and designer != self._before[0]:
            self.rw.designerToggled.emit(designer)
        if self.menubar.isEnabled() and menubar != self._before[1]:
            self.rw.request_menubar_hidden(menubar)
        return True


class DesignPage(QWidget):
    """Wirkt sofort (Vorschau); ``revert()`` stellt den Stand beim Öffnen her."""

    KEYS = ("mode", "accent", "icons", "animations", "whole")

    def __init__(self, rw, parent=None):
        QWidget.__init__(self, parent)
        self.setObjectName("ribbon_settings_design")
        from . import ribbon_widget as texts
        self.rw = rw
        self.themes = rw.themes
        s = self.themes.settings()
        self._before = {k: s[k] for k in self.KEYS}
        lay = _column(self)
        form = QFormLayout()
        self.mode = QComboBox()
        self.mode.setObjectName("ribbon_design_mode")
        for key in theme_tokens.MODE_SETTINGS:
            self.mode.addItem(theme_tokens.MODE_LABELS[key], key)
        self.mode.setCurrentIndex(max(0, self.mode.findData(s["mode"])))
        self.accent = QComboBox()
        self.accent.setObjectName("ribbon_design_accent")
        current = theme.themes().valid_accent(s["accent"] or None)
        for key in theme.themes().accent_ids():
            self.accent.addItem(theme.themes().accent_label(key), key)
        self.accent.setCurrentIndex(max(0, self.accent.findData(current)))
        for combo in (self.mode, self.accent):
            combo.setEnabled(not self.themes.high_contrast)
        form.addRow(tr("Mode"), self.mode)
        form.addRow(tr("Accent"), self.accent)
        lay.addLayout(form)
        if self.themes.high_contrast:
            lay.addWidget(_note(tr("Windows high contrast is on: the ribbon uses its colours.")))
        self.icons = _box(texts.TEXT_ICONS, s["icons"])
        self.motion = _box(texts.TEXT_ANIMATIONS, s["animations"])
        self.whole = _box(texts.TEXT_WHOLE, s["whole"], rw.whole_available,
                          tr("Docks, layer tree, menu bar and status bar in the same style as the ribbon"))
        self.whole.setObjectName("ribbon_design_whole")
        for box in (self.icons, self.motion, self.whole):
            lay.addWidget(box)
        lay.addStretch(1)
        self.mode.currentIndexChanged.connect(lambda _i: self._set("mode", self.mode.currentData()))
        self.accent.currentIndexChanged.connect(lambda _i: self._set("accent", self.accent.currentData()))
        self.icons.toggled.connect(lambda on: self._set("icons", bool(on)))
        self.motion.toggled.connect(lambda on: self._set("animations", bool(on)))
        self.whole.toggled.connect(lambda on: self._set("whole", bool(on)))

    def _set(self, key, value):
        if self.themes.settings()[key] != value:
            self.themes.set(key, value)

    def apply(self):
        return True

    def revert(self):
        for key in self.KEYS:
            self._set(key, self._before[key])


QGIS_SHORTCUTS = "mActionConfigureShortcuts"     # Einstellungen › Tastaturkürzel von QGIS
SPACE_TEXTS = ((georef_session.SPACE_OFF, tr("Off")),
               (georef_session.SPACE_TOGGLE, tr("Toggle the image")),
               (georef_session.SPACE_HOLD, tr("Hide the image while pressed")))


class KeyboardPage(QWidget):
    """Reiter „General“ (Kürzel des Hauptfensters, KeyTips), „Georeferencing“ (Kürzel, Leertaste) und „Layout“
    (Kürzel der Layout-Fenster). Die Kürzel liest die Tabelle live aus der Kürzelverwaltung von QGIS."""

    def __init__(self, rw, parent=None):
        QWidget.__init__(self, parent)
        from .keytip_dialog import KeyTipPage
        from .shortcut_table import ShortcutTable
        self.rw = rw
        self._places = None
        # Vorgemerkte Änderungen je Fenster {Schlüssel: Kürzel}; geschrieben erst mit OK (apply)
        self.pending = {st.WINDOW_MAIN: {}, st.WINDOW_LAYOUT: {}}
        lay = _column(self)
        self.tabs = QTabWidget(self)
        self.tabs.setObjectName("ribbon_keyboard_tabs")
        lay.addWidget(self.tabs)
        # Allgemein
        general = QWidget(self.tabs)
        general_lay = _column(general)
        self.table = ShortcutTable(lambda: self._entries(shortcut_source.main_manager(), st.WINDOW_MAIN),
                                   general, context_filter="", pending=self.pending[st.WINDOW_MAIN])
        general_lay.addWidget(self.table, 1)
        self.qgis_button = QPushButton(tr("Keyboard Shortcuts of QGIS …"), general)
        self.qgis_button.setObjectName("ribbon_qgis_shortcuts")
        self.qgis_button.setToolTip(tr("Opens the dialog of QGIS with the same shortcuts. Changes made there "
                                       "appear here when you come back."))
        self.qgis_button.clicked.connect(self._open_qgis)
        self.qgis_button.setEnabled(self._qgis_action() is not None)
        self.buttons = QHBoxLayout()
        self.buttons.addStretch(1)
        self.buttons.addWidget(self.qgis_button)
        self._add_io_buttons(self.buttons, self.table, st.WINDOW_MAIN)
        general_lay.addLayout(self.buttons)
        box = QGroupBox(tr("KeyTips"), general)
        box.setObjectName("ribbon_keytips_box")
        box_lay = QVBoxLayout(box)
        self.keytips_on = _box(tr("Show KeyTips when %s is pressed and released") % keys.text("Alt"),
                               rw.user.keytips_on() and APP_FILTER, APP_FILTER,
                               tr("Letters on the tabs and buttons for working without a mouse.") if APP_FILTER
                               else tr("Not available on macOS with QGIS 3."))
        self.keytips_on.setObjectName("ribbon_keytips_on")
        self._keytips_before = self.keytips_on.isChecked()
        row = QHBoxLayout()
        row.addWidget(self.keytips_on, 1)
        self.keytips_button = QPushButton(tr("Customize KeyTips"), box)
        self.keytips_button.setObjectName("ribbon_keytips_customize")
        self.keytips_button.setCheckable(True)
        self.keytips_button.setEnabled(APP_FILTER)
        row.addWidget(self.keytips_button)
        box_lay.addLayout(row)
        self.keytips = KeyTipPage(rw, box)
        self.keytips.setVisible(False)
        self.keytips_button.toggled.connect(self.keytips.setVisible)
        box_lay.addWidget(self.keytips, 1)
        general_lay.addWidget(box)
        self.changed = self.keytips.changed
        self.tabs.addTab(general, tr("General"))
        # Georeferenzieren
        geo = QWidget(self.tabs)
        geo.setObjectName("ribbon_keyboard_georef")
        geo_lay = _column(geo)
        self.georef_table = ShortcutTable(lambda: self._entries(shortcut_source.main_manager(), st.WINDOW_MAIN),
                                          geo, context_filter=st.CONTEXT_GEOREF, pending=self.pending[st.WINDOW_MAIN])
        self.georef_table.show_box.setCurrentIndex(self.georef_table.show_box.findData(st.SHOW_ALL))
        geo_lay.addWidget(self.georef_table, 1)
        form = QFormLayout()
        self.space = QComboBox()
        self.space.setObjectName("ribbon_georef_space")
        for mode, text in SPACE_TEXTS:
            self.space.addItem(text, mode)
        self._space_before = georef_session.space_mode(self._store())
        self.space.setCurrentIndex(self.space.findData(self._space_before))
        self.space.setToolTip(tr("While georeferencing in the map: Space without moving the mouse shows or hides "
                                 "the image. Holding Space and moving the mouse still pans the map. Works when the "
                                 "map has the focus (click into the map)."))
        form.addRow(tr("Space while georeferencing:"), self.space)
        geo_lay.addLayout(form)
        geo_lay.addWidget(_note(tr("These shortcuts work only while georeferencing.")))
        self.tabs.addTab(geo, tr("Georeferencing"))
        # Layout
        lay_page = QWidget(self.tabs)
        lay_page.setObjectName("ribbon_keyboard_layout")
        lay_lay = _column(lay_page)
        self.layout_table = ShortcutTable(self._layout_entries, lay_page, empty_text=tr(
            "Open a print layout to see the shortcuts of the layout window. They apply to all layout windows."),
            pending=self.pending[st.WINDOW_LAYOUT])
        lay_lay.addWidget(self.layout_table, 1)
        layout_buttons = QHBoxLayout()
        layout_buttons.addStretch(1)
        self._add_io_buttons(layout_buttons, self.layout_table, st.WINDOW_LAYOUT)
        lay_lay.addLayout(layout_buttons)
        self.tabs.addTab(lay_page, tr("Layout"))
        if self._layout_window() is not None and self._is_layout():
            self.tabs.setCurrentWidget(lay_page)
        self.tabs.currentChanged.connect(self._tab_changed)
        # Änderung in einer Tabelle (auch: Kürzel bei einem anderen Befehl entfernt) in der anderen zeigen
        self.table.edited.connect(self.georef_table.refresh)
        self.georef_table.edited.connect(self.table.refresh)

    # Quellen
    def _store(self):
        user = getattr(self.rw, "user", None)
        return user.settings if user is not None else None

    def _resolver(self):
        ctx = getattr(self.rw, "ctx", None)
        return getattr(ctx, "resolver", None)

    def _iface(self):
        return getattr(self._resolver(), "iface", None)

    def _is_layout(self):
        """Gehört dieser Ribbon zu einem Layout-Fenster?"""
        resolver = self._resolver()
        iface = self._iface()
        window = getattr(resolver, "window", None)
        return window is not None and iface is not None and window is not iface.mainWindow()

    def _layout_window(self):
        if self._is_layout():
            return self._resolver().window
        iface = self._iface()
        try:
            designers = iface.openLayoutDesigners() if iface is not None else []
        except (AttributeError, RuntimeError):
            designers = []
        return designers[0].window() if designers else None

    def _owner(self):
        catalog = getattr(self._resolver(), "extensions", None)
        return getattr(catalog, "owner", None)

    def places(self):
        if self._places is None:
            self._places = shortcut_source.RibbonPlaces(getattr(self.rw, "ribbon", None), self._resolver())
        return self._places

    def _entries(self, manager, window):
        own = window == (st.WINDOW_LAYOUT if self._is_layout() else st.WINDOW_MAIN)
        places = self.places() if own else None
        found = shortcut_source.entries(manager, window, places, self._owner())
        if own and window == st.WINDOW_MAIN:
            # Ribbon-Befehle ohne Aktion in der Kürzelverwaltung: belegbar über einen Stellvertreter
            found += shortcut_source.new_entries(manager, places, found)
        return found

    def _layout_entries(self):
        return self._entries(shortcut_source.layout_manager(self._layout_window()), st.WINDOW_LAYOUT)

    def _tab_changed(self, _index):
        self.reload()

    def reload(self):
        """Neu aus QGIS lesen (nach Rückkehr aus dem QGIS-Dialog)."""
        for table in (self.table, self.georef_table, self.layout_table):
            table.reload()

    def _qgis_action(self):
        iface = self._iface()
        window = iface.mainWindow() if iface is not None else None
        return window.findChild(QAction, QGIS_SHORTCUTS) if window is not None else None

    def _open_qgis(self):
        act = self._qgis_action()
        if act is not None:
            act.trigger()          # modal: danach neu lesen
            self.reload()

    def problems(self):
        return self.keytips.problems()

    def _write_shortcuts(self):
        """Vorgemerkte Kürzel in die Kürzelverwaltung von QGIS schreiben (speichert wie der QGIS-Dialog)."""
        from . import shortcut_io
        managers = {st.WINDOW_MAIN: shortcut_source.main_manager(),
                    st.WINDOW_LAYOUT: shortcut_source.layout_manager(self._layout_window())}
        tables = {st.WINDOW_MAIN: self.table, st.WINDOW_LAYOUT: self.layout_table}
        wrote = False
        for window, pending in self.pending.items():
            user = self.rw.user if window == st.WINDOW_MAIN else None    # Stellvertreter nur im Hauptfenster
            wrote = shortcut_io.write(user, managers[window], pending, tables[window].all_entries) or wrote
            pending.clear()
        if wrote:
            self.rw.shortcutsChanged.emit()     # Tooltips nennen die Kürzel: neu aufbauen
        return wrote

    # Austausch (Format des QGIS-Dialogs)
    def _add_io_buttons(self, layout, table, window):
        from qgis.PyQt.QtWidgets import QMenu
        export = QPushButton(tr("Export"), self)
        export.setObjectName("ribbon_shortcut_export_" + window)
        menu = QMenu(export)
        menu.addAction(tr("All shortcuts …"), lambda: self.export_shortcuts(table, False))
        menu.addAction(tr("Only changed shortcuts …"), lambda: self.export_shortcuts(table, True))
        export.setMenu(menu)
        imp = QPushButton(tr("Import …"), self)
        imp.setObjectName("ribbon_shortcut_import_" + window)
        imp.setToolTip(tr("Reads a file saved here or in the shortcuts dialog of QGIS. The changes are shown "
                          "first and saved with OK."))
        imp.clicked.connect(lambda: self.import_shortcuts(table))
        layout.insertWidget(0, imp)
        layout.insertWidget(1, export)

    def export_shortcuts(self, table, changed_only, path=None):
        from . import shortcut_io
        path = path or shortcut_io.ask_xml_path(self, True, tr("Export Shortcuts"))
        if not path:
            return None
        try:
            shortcut_io.export_xml(path, table.all_entries, changed_only)
        except OSError as exc:
            QMessageBox.warning(self, tr("Export Shortcuts"), tr("File not written: %s") % exc)
            return None
        return path

    def import_shortcuts(self, table, path=None):
        """Datei lesen, Änderungen zeigen und vormerken (gespeichert mit OK). -> Anzahl vorgemerkter Änderungen."""
        from . import shortcut_io
        title = tr("Import Shortcuts")
        path = path or shortcut_io.ask_xml_path(self, False, title)
        if not path:
            return 0
        try:
            items = shortcut_io.read_xml(path)
        except shortcut_xml.XmlError as exc:
            QMessageBox.warning(self, title, str(exc))
            return 0
        names = {e.key.rsplit("/", 1)[-1]: e.key for e in table.all_entries}
        changes, unknown = st.plan_import(table.all_entries, items, names)
        changes = {k: v for k, v in changes.items()
                   if (st.normalize(v) or "") != (st.normalize(table.entry(k).sequence) or "")}
        if not changes:
            QMessageBox.information(self, title, tr("The file contains no other shortcuts than the current ones."))
            return 0
        if not shortcut_io.ask(self, title, shortcut_io.import_summary(table.all_entries, changes, unknown)):
            return 0
        table.pending.update(changes)
        for other in (self.table, self.georef_table, self.layout_table):
            if other.pending is table.pending:
                other.refresh()
        return len(changes)

    def apply(self):
        if self.keytips.problems():
            return False
        mode = self.space.currentData()
        if mode != self._space_before:
            georef_session.set_space_mode(mode, self._store())
            self._space_before = mode
        self._write_shortcuts()
        if self.keytips_on.isChecked() != self._keytips_before:
            self._keytips_before = self.keytips_on.isChecked()
            self.rw.keytipsToggled.emit(self._keytips_before)
        return self.keytips.apply()


class TablePage(QWidget):
    def __init__(self, rw, parent=None):
        QWidget.__init__(self, parent)
        from . import table_nav_dialog
        self.rw = rw
        lay = _column(self)
        lay.addWidget(_note(table_nav_dialog.TIP))
        self.before = rw.user.table_nav()
        self.nav = table_nav_dialog.TableNavPage(self.before, self)
        lay.addWidget(self.nav)

    def apply(self):
        values = self.nav.values()
        if any(values[key] != self.before.get(key) for key in values):
            for key, value in values.items():
                self.rw.user.set_table_nav(key, value)
            self.rw.tableNavChanged.emit()
        return True


class MapTabsPage(QWidget):
    def __init__(self, rw, parent=None):
        QWidget.__init__(self, parent)
        self.setObjectName("ribbon_settings_map_tabs")
        self.rw = rw
        user = rw.user
        lay = _column(self)
        self.visible = _box(tr("Show the map tab bar above the map"), user.map_tabs_visible(),
                            tip=tr("Show map tabs above the map; each tab keeps a map theme and an extent."))
        self.visible.setObjectName("ribbon_map_tabs_visible")
        self.auto_save = _box(tr("Save Changes to Map Theme When Switching Tabs"), user.map_tabs_auto_save())
        self.filter = _box(tr("Show Only Layers of the Map Theme"), user.map_tabs_filter(),
                           tip=tr("Hide layers that are not part of the tab's map theme in the Layers panel."))
        for box in (self.visible, self.auto_save, self.filter):
            lay.addWidget(box)
        lay.addStretch(1)
        self._before = (self.visible.isChecked(), self.auto_save.isChecked(), self.filter.isChecked())

    def apply(self):
        visible, auto_save, only = self.visible.isChecked(), self.auto_save.isChecked(), self.filter.isChecked()
        if auto_save != self._before[1]:
            self.rw.user.set_map_tabs_auto_save(auto_save)
        if only != self._before[2]:
            self.rw.user.set_map_tabs_filter(only)
            self.rw.mapTabsFilterChanged.emit()
        if visible != self._before[0]:
            self.rw.mapTabsToggled.emit(visible)
        return True


class LayoutPage(QWidget):
    def __init__(self, rw, parent=None):
        QWidget.__init__(self, parent)
        self.setObjectName("ribbon_settings_layout")
        self.rw = rw
        self.project = QgsProject.instance()
        lay = _column(self)
        self.tabs = _box(tr("Layouts as Tabs in One Window"), rw.user.layout_tabs(), rw.layout_tabs_available,
                         tr("Show open layouts as tabs in one layout window."))
        self.tabs.setObjectName("ribbon_layout_tabs_on")
        self.ask = _box(tr("Ask before overwriting a file in Quick Export"),
                        layout_output.asks_before_overwrite(self.project))
        self.ask.setObjectName("ribbon_quick_export_ask")
        lay.addWidget(self.tabs)
        lay.addSpacing(8)
        lay.addWidget(self.ask)
        lay.addWidget(_note(tr("Setting of the current project, saved with the project.")))
        lay.addStretch(1)
        self._before = (self.tabs.isChecked(), self.ask.isChecked())

    def apply(self):
        tabs, ask = self.tabs.isChecked(), self.ask.isChecked()
        if self.tabs.isEnabled() and tabs != self._before[0]:
            self.rw.layoutTabsToggled.emit(tabs)
        if ask != self._before[1]:
            layout_output.set_asks_before_overwrite(self.project, ask)
        return True


register("general", tr("General"), GeneralPage, topic="ribbon")
register("design", tr("Appearance"), DesignPage, topic="appearance")
register("keyboard", tr("Keyboard"), KeyboardPage, topic="keyboard")
register("table", tr("Attribute Table"), TablePage, lambda rw: rw.table_nav_available)
register("map_tabs", tr("Map Tabs"), MapTabsPage, lambda rw: rw.map_tabs_available)
register("layout", tr("Layout Window"), LayoutPage, topic="layout")


# Dialog

class SettingsDialog(QDialog):
    def __init__(self, rw, page=None, parent=None):
        QDialog.__init__(self, parent or rw.window())
        self.setObjectName("ribbon_settings_dialog")
        theme.style_dialog(self)
        self.setWindowTitle(TITLE)
        self.resize(820, 580)
        self.rw = rw
        self.specs = []
        self.pages = {}
        self.available = {}
        self.classic_requested = False
        lay = QVBoxLayout(self)
        body = QHBoxLayout()
        self.list = QListWidget(self)
        self.list.setObjectName("ribbon_settings_pages")
        self.list.setFixedWidth(170)
        self.stack = QStackedWidget(self)
        body.addWidget(self.list)
        body.addWidget(self.stack, 1)
        lay.addLayout(body, 1)
        first = None
        for spec, available in available_pages(rw):
            self.stack.addWidget(QWidget(self.stack))       # Platzhalter; die Seite entsteht beim ersten Zeigen
            item = QListWidgetItem(spec.title, self.list)
            item.setData(Qt.ItemDataRole.UserRole, spec.id)
            if not available:
                item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEnabled)
                item.setToolTip(tr("Not available here"))
            elif first is None:
                first = spec.id
            self.specs.append(spec)
            self.available[spec.id] = available
        self.list.currentRowChanged.connect(self._row_changed)
        self.buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok
                                        | QDialogButtonBox.StandardButton.Cancel, self)
        help_button = self.buttons.addButton(QDialogButtonBox.StandardButton.Help)
        help_button.setText(tr("Help"))
        self.buttons.helpRequested.connect(self._help)
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)
        lay.addWidget(self.buttons)
        self.show_page(page if page in self.available and self.available[page] else first)
        self._update_ok()
        # Vorschau der Darstellung: der Dialog selbst folgt Modus und Akzent
        self._themes = getattr(rw, "themes", None)
        if self._themes is not None:
            self._themes.changed.connect(self._restyle)

    def _restyle(self):
        theme.style_dialog(self)

    def done(self, result):
        if self._themes is not None:
            try:
                self._themes.changed.disconnect(self._restyle)
            except (TypeError, RuntimeError):
                pass
            self._themes = None
        QDialog.done(self, result)

    def is_available(self, page_id):
        return self.available[page_id]

    def page(self, page_id):
        """Seite (beim ersten Aufruf gebaut: die Seite Tastatur baut z. B. alle Tabs des Ribbons)."""
        widget = self.pages.get(page_id)
        if widget is None:
            index = [s.id for s in self.specs].index(page_id)
            widget = self.specs[index].factory(self.rw, self.stack)
            widget.setEnabled(self.available[page_id])
            placeholder = self.stack.widget(index)
            current = self.stack.currentIndex()
            self.stack.insertWidget(index, widget)
            self.stack.removeWidget(placeholder)
            lifetime.dispose(placeholder)
            self.stack.setCurrentIndex(current)
            self.pages[page_id] = widget
            if hasattr(widget, "changed"):
                widget.changed.connect(self._update_ok)
            if hasattr(widget, "classicRequested"):
                widget.classicRequested.connect(self._classic)
            if hasattr(self, "buttons"):
                self._update_ok()
        return widget

    def _row_changed(self, row):
        if 0 <= row < len(self.specs):
            self.page(self.specs[row].id)
            self.stack.setCurrentIndex(row)

    def current(self):
        item = self.list.currentItem()
        return item.data(Qt.ItemDataRole.UserRole) if item is not None else None

    def show_page(self, page_id):
        ids = [s.id for s in self.specs]
        if page_id in ids:
            self.list.setCurrentRow(ids.index(page_id))

    def ok_button(self):
        return self.buttons.button(QDialogButtonBox.StandardButton.Ok)

    def problems(self):
        out = []
        for page_id, widget in self.pages.items():
            if widget.isEnabled() and hasattr(widget, "problems"):
                out.extend(widget.problems())
        return out

    def _update_ok(self):
        self.ok_button().setEnabled(not self.problems())

    def _help(self):
        spec = next((s for s in self.specs if s.id == self.current()), None)
        guide.show_help(spec.topic if spec is not None else "index", self)

    def _classic(self):
        """Erst übernehmen und schließen; umgeschaltet wird danach (``RibbonWidget.open_settings``).
        Geht OK nicht (Konflikt bei den Kürzeln), bleibt der Dialog offen und es wird nicht umgeschaltet."""
        self.accept()
        self.classic_requested = self.result() == QDialog.DialogCode.Accepted

    def accept(self):
        if self.problems():
            return
        for widget in self.pages.values():
            if widget.isEnabled():
                widget.apply()
        QDialog.accept(self)

    def reject(self):
        for widget in self.pages.values():
            if hasattr(widget, "revert"):
                widget.revert()
        QDialog.reject(self)
