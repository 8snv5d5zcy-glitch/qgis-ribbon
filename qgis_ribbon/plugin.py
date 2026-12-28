"""Einstieg des Plugins: Ribbon aufbauen (initGui) und spurlos entfernen (unload).

Der Aufbau ist wiederholbar: Nach einer Anpassung (Dialog „Ribbon
anpassen“, Galerie, geladene Anordnung) wird der Ribbon abgebaut und mit der
neuen Anordnung wieder aufgebaut. Die klassische QGIS-Oberfläche baut ihn nur
ab; zurück geht es über „Ansicht › Ribbon-Oberfläche“ (eigene Aktion im
QGIS-Menü, beim Entladen entfernt).

Design: ein ``ThemeManager`` je Aufbau liefert Modus und Akzent;
„Kontur für ganz QGIS“ (``WholeTheme``) legt bei Bedarf ein Stylesheet über
das Hauptfenster und nimmt es beim Abbau exakt zurück; im dunklen Modus hellt
``IndicatorTint`` dazu die Hinweis-Symbole der Layerliste auf.

Erweiterungen: Jeder Aufbau sucht die Aktionen anderer Plugins und die
benötigten Werkzeuge (``ExtensionCatalog``), erweitert damit die Definition
und blendet die Plugin-Werkzeugleisten aus. Ändert sich etwas (Plugin geladen
oder entladen, Skript dazugekommen), wird neu aufgebaut, aber nie, solange ein
modaler Dialog offen ist (z. B. die Erweiterungsverwaltung, die aus dem Ribbon
heraus geöffnet wurde): dann erst nach dessen Schließen.

Menüleiste: Auf Wunsch blendet der Ribbon die QGIS-Menüleiste aus (Höhe 0,
``MenuBarHider``); ihre Menüs bleiben über den Knopf „QGIS-Menüs“ im Kopf des
Ribbons erreichbar. Abbau, klassische Oberfläche und ``unload`` stellen sie
wieder her; die Einstellung bleibt für den nächsten Aufbau.

Layout-Fenster: ``DesignerRibbons`` (``designer_ribbon.py``) baut dort den Ribbon
auf, solange der Schalter „Ribbon im Layout-Fenster“ an ist (Standard). Er lebt neben
dem Ribbon des Hauptfensters: Ein Neuaufbau nach einer Anpassung lässt ihn stehen, die
klassische Oberfläche und ``unload`` bauen ihn ab. Design, Gesamtbild und Menüleiste
gelten in beiden Fenstern gleich; Änderungen laufen in beide Richtungen über dieses
Modul. Gespeicherte Anordnungen und Dateien enthalten beide Fenster.

Anleitung: eigene Aktion im QGIS-Menü Hilfe › Plugins (auch in der
klassischen Oberfläche), beim Entladen entfernt; ein offenes Fenster der
Anleitung schließt ``unload`` ebenfalls.
"""

import os
import sys
import time

from qgis.core import Qgis, QgsApplication, QgsMessageLog, QgsProject, QgsSettings
from qgis.PyQt.QtCore import QTimer
from qgis.PyQt.QtGui import QIcon, QPalette
from qgis.PyQt.QtWidgets import QAction, QApplication, QToolBar

from .core import config_loader
from .kit import yaml_cache
from .core import extensions as ext
from .core.context import ContextLogic
from .designer_ribbon import DesignerRibbons
from .qgis_integration import builtin_commands, crash_log
from .features.georef.feature import GeorefFeature
from .kit import claims, lifetime, log, motifs
from .qgis_integration.action_resolver import ActionResolver
from .kit.after_modal import AfterModal
from .qgis_integration.arrangements import Arrangements
from .qgis_integration.command_shortcuts import CommandShortcuts
from .qgis_integration.context_state import ContextState
from .qgis_integration.custom_commands import CommandEnv
from .qgis_integration.extensions import ExtensionCatalog
from .qgis_integration.layer_watch import LayerWatch
from .features.layout_tabs.feature import LayoutTabsFeature
from .features.map_tabs.feature import MapTabsFeature
from .qgis_integration.menu_bar import MenuBarHider, can_hide
from .kit.signals import SignalHub, keep_foreign_wrappers
from .qgis_integration.table_watch import TableWatch
from .qgis_integration.toolbar_manager import ToolbarManager
from .qgis_integration.user_settings import UserSettings
from .qgis_integration.view_tools import ViewToolController
from .kit import activation_guard, theme
from .ui import dialog_commands, guide, icons, shortcut_io
from .ui.controls import custom as custom_controls
from .ui.controls import layout_item as layout_item_controls
from .ui.keytips import KeyTipController
from .ui.layer_tree_indicators import IndicatorTint
from .ui.layer_tree_style import LayerTreeRadios, layer_tree_exclusive
from .ui.backstage_page import BackstageController
from .ui.ribbon_widget import RibbonWidget
from .ui.whole_theme import WholeTheme
from .kit.i18n import tr

LOG_TAG = "QGIS Ribbon"
TOOLBAR_NAME = "QgisRibbonToolbar"
VIEW_ACTION_NAME = "mActionQgisRibbonToggle"
HELP_ACTION_NAME = "mActionQgisRibbonGuide"
VIEW_ACTION_TEXT = tr("Ribbon Interface")
VIEW_ACTION_TIP = tr("Off: classic QGIS interface with toolbars")
CLASSIC_MESSAGE = tr("Classic QGIS interface. Back to the ribbon: View › Ribbon Interface.")


REBUILD_GAP_MS = 2000      # Mindestabstand zwischen Neuaufbauten, die Plugin-Änderungen auslösen
REBUILD_GAP_MAX_MS = 10000
START_VIEW_DELAY_MS = 600   # nach dem Fensterzustand und einem Projekt von der Befehlszeile


OWNER = "qgis_ribbon"   # Besitzer der Ansprüche auf Funktionen (kit/claims.py)


class RibbonPlugin:
    def __init__(self, iface, config_path=None, settings=None, cache_dir=None):
        self.iface = iface
        self.config_path = config_path or config_loader.DEFAULT_CONFIG
        self.settings = settings  # None: QGIS-Einstellungen (Tests übergeben eine eigene Datei)
        # Zwischenspeicher der YAML-Dateien: im QGIS-Profil, in Tests nur auf Wunsch
        if cache_dir is None and settings is None:
            cache_dir = os.path.join(QgsApplication.qgisSettingsDirPath(), "cache", "qgis_ribbon")
        self.cache_dir = cache_dir
        self.store = None         # eine Einstellungs-Instanz für alle Teile (QgsSettings() kostet je ~1,5 ms)
        self.hub = SignalHub()
        self.base = None          # Ribbon-Definition
        self.user = None
        self.arrangements = None
        self.view_action = None
        self.help_action = None
        self.shortcuts = None     # Kürzel eigener Befehle in der QGIS-Kürzelverwaltung (P, W …)
        self.resolver = None
        self.toolbars = None
        self.menubar = None       # ausgeblendete QGIS-Menüleiste (MenuBarHider)
        self.toolbar = None
        self.widget = None
        self.ribbon = None        # wirksamer Ribbon (Definition mit Anordnung des Nutzers)
        self.logic = None
        self.state = None
        self.layers = None
        self.keytips = None
        self.tables = None        # Navigation in der Attributtabelle (TableWatch)
        self.themes = None
        self.whole = None
        self.catalog = None       # Aktionen anderer Plugins, Werkzeuge
        self.radios = None        # Kreise statt Haken in exklusiven Gruppen der Layerliste
        self.indicators = None    # helle Hinweis-Symbole der Layerliste (Kontur für ganz QGIS, dunkel)
        self.designers = None     # Ribbons der Layout-Fenster (DesignerRibbons)
        self.georef_feature = None   # Georeferenzieren in der Karte (GeorefFeature)
        self.map_feature = None   # Kartenreiter (MapTabsFeature), überdauert einen Neuaufbau
        self.backstage = None     # Projektansicht (Reiter „Project“)
        self._start_view = False  # Projektansicht nach dem Start von QGIS zeigen (nur beim ersten Aufbau)
        self.view_tools = None    # Werkzeuge in zusätzlichen Kartenansichten (ViewToolController)
        self.layout_feature = None   # Layouts als Reiter in einem Fenster (LayoutTabsFeature)
        self.layer_icons = None   # Kontur-Icons in der Leiste des Layer-Bedienfelds (LayerPanelIcons)
        self._after_modal = None
        self.registered = False
        self.startup_ms = None
        self.rebuild_ms = None    # Messpunkt: Neuaufbau nach einer Anpassung
        self._rebuilt_at = None   # Ende des letzten Neuaufbaus (perf_counter)
        self._throttle = None     # QTimer: nachgeholter Neuaufbau nach Plugin-Änderungen
        self.timings = {}         # Messpunkte: Teilschritte von Laden und Aufbau (ms)
        self._pending = False
        self._loading = False     # ein Projekt wird gerade gelesen (Neuaufbau zurückgestellt)
        self._deferred = False    # während des Lesens wurde ein Neuaufbau angefordert

    def initGui(self):
        start = time.perf_counter()
        yaml_cache.set_dir(self.cache_dir)
        self._start_crash_log()
        lifetime.set_busy_hook(activation_guard.busy, activation_guard.when_idle)
        try:
            self.base = config_loader.load(self.config_path, qgis_version=Qgis.QGIS_VERSION_INT)
        except config_loader.ConfigError as exc:
            QgsMessageLog.logMessage(str(exc), LOG_TAG, Qgis.MessageLevel.Critical)
            self.iface.messageBar().pushMessage(
                LOG_TAG, tr("Ribbon definition has errors, ribbon not loaded. Details in the log."),
                level=Qgis.MessageLevel.Critical, duration=10)
            return
        self.timings["definition"] = (time.perf_counter() - start) * 1000.0
        self.store = self.settings if self.settings is not None else QgsSettings()
        self.user = UserSettings(self.store)
        self.arrangements = Arrangements(self.base, self.user)
        self.arrangements.shortcut_provider = shortcut_io.snapshot    # geänderte Kürzel gehören zur Anordnung
        self.arrangements.changed.connect(self.request_rebuild)
        self.designers = DesignerRibbons(self.iface, self.store, self)
        self._add_view_action()
        self._add_help_action()
        if self.user.classic():
            return
        if self.iface.mainWindow().isVisible():
            self._build()  # nachträglich geladen (Erweiterungsverwaltung, Plugin Reloader)
        else:
            # Beim QGIS-Start erst bauen, wenn alle Plugins geladen und der
            # Fensterzustand wiederhergestellt ist.
            self._start_view = True
            self.hub.connect(self.iface, "initializationCompleted", self._build)
        if os.environ.get("QGIS_RIBBON_PROFILE"):
            QTimer.singleShot(0, self._start_profile)   # Mitschnitt auf Wunsch (Umgebungsvariable), sonst nie geladen

    def _start_crash_log(self):
        """Absturzprotokoll im Profil (nur im echten QGIS, nicht in Tests mit eigener Einstellungsdatei)."""
        if self.settings is not None:
            return
        previous = crash_log.start(os.path.join(QgsApplication.qgisSettingsDirPath(), "qgis_ribbon"))
        if previous:
            QgsMessageLog.logMessage(
                tr("The last session did not end cleanly. Python stack saved in: %s") % previous,
                LOG_TAG, Qgis.MessageLevel.Warning)

    def _start_profile(self):
        from .qgis_integration import profiler
        profiler.maybe_autostart(self.iface, plugin=self)

    # Umschalter im QGIS-Menü „Ansicht“
    def _view_menu(self):
        try:
            return self.iface.viewMenu()
        except AttributeError:
            return None

    def _add_view_action(self):
        menu = self._view_menu()
        if menu is None:
            return
        act = QAction(VIEW_ACTION_TEXT, self.iface.mainWindow())
        act.setObjectName(VIEW_ACTION_NAME)
        act.setCheckable(True)
        act.setChecked(not self.user.classic())
        act.setToolTip(VIEW_ACTION_TIP)
        act.setStatusTip(VIEW_ACTION_TIP)
        act.triggered.connect(lambda on: self.set_classic(not on))
        menu.addAction(act)
        self.view_action = act

    # Anleitung im QGIS-Menü „Hilfe › Plugins“
    def _help_menu(self):
        try:
            return self.iface.pluginHelpMenu()
        except AttributeError:
            return None

    def _add_help_action(self):
        menu = self._help_menu()
        if menu is None:
            return
        act = QAction(icons.ui_icon("hilfe"), guide.TITLE, self.iface.mainWindow())
        act.setObjectName(HELP_ACTION_NAME)
        act.setToolTip(guide.TIP)
        act.setStatusTip(guide.TIP)
        act.triggered.connect(lambda: guide.show_help("index", self.iface.mainWindow()))
        menu.addAction(act)
        self.help_action = act

    def _remove_help_action(self):
        if self.help_action is None:
            return
        menu = self._help_menu()
        if menu is not None:
            menu.removeAction(self.help_action)
        self.help_action.setParent(None)
        lifetime.dispose(self.help_action)
        self.help_action = None

    def _remove_view_action(self):
        if self.view_action is None:
            return
        menu = self._view_menu()
        if menu is not None:
            menu.removeAction(self.view_action)
        self.view_action.setParent(None)  # sofort aus dem Hauptfenster, nicht erst beim Löschen
        lifetime.dispose(self.view_action)
        self.view_action = None

    def set_classic(self, on):
        """Klassische QGIS-Oberfläche (Ribbon abgebaut, Werkzeugleisten zurück) oder Ribbon."""
        on = bool(on)
        if self.user is None:
            return
        self.user.set_classic(on)
        if self.view_action is not None:
            self.view_action.setChecked(not on)
        if on:
            # Abbauen erst nach dem auslösenden Menü (es kann im Ribbon selbst sitzen)
            QTimer.singleShot(0, self._enter_classic)
        else:
            self._build()

    def _enter_classic(self):
        if not self.user or not self.user.classic() or self.widget is None:
            return
        # Der Kontext-Tab der Sitzung fehlt in der klassischen Oberfläche: Sitzung abbrechen
        self._stop_georef()
        self._remove_map_tabs()
        self._stop_view_tools()
        self._teardown()
        self._sync_designers()
        self.iface.messageBar().pushMessage(LOG_TAG, CLASSIC_MESSAGE, level=Qgis.MessageLevel.Info, duration=8)

    # Aufbau und Abbau
    def _build(self):
        if self.widget is not None or self.base is None:
            return
        start = time.perf_counter()
        mw = self.iface.mainWindow()
        known = [c.source.get("object_name") for c in self.base.commands.values()]
        self.catalog = ExtensionCatalog(self.iface, self.base.extensions, self.hub,
                                        exclude=TOOLBAR_NAME, known=known)
        self._extend()
        self.ribbon = ext.visible(self.arrangements.effective())
        lap = self._lap(start, "erweiterungen")
        # Eigene Befehle (Steuerelemente, Galerien) und ihr Layer-Beobachter
        builtin_commands.register_all()
        custom_controls.register_all()
        layout_item_controls.register_all()
        dialog_commands.register_all()
        self.registered = True
        # Georeferenzieren in der Karte: Die Sitzung überdauert einen Neuaufbau des Ribbons
        self._start_georef()
        self.layers = LayerWatch(self.iface, self.hub)
        self.layers.start()
        self.resolver = ActionResolver(
            self.iface, CommandEnv(self.iface, self.layers, self.store, self.hub,
                                   host=self.arrangements))
        self.resolver.extensions = self.catalog
        icons.set_runtime_icons(self._runtime_icon)
        motifs.set_provider(icons.motif_icon)
        self.toolbars = ToolbarManager(mw, self.store)

        self.toolbar = QToolBar("Ribbon", mw)
        self.toolbar.setObjectName(TOOLBAR_NAME)
        self.toolbar.setMovable(False)
        self.toolbar.setFloatable(False)
        self.toolbar.toggleViewAction().setVisible(False)
        self.themes = theme.ThemeManager(self.user, watch=mw)
        if self.whole is None:   # beim Neuaufbau bleibt es stehen (siehe _teardown)
            self.whole = WholeTheme(mw)
        # Gesamtbild setzt eine eigene Palette: „Automatisch“ folgt weiter der von QGIS
        self.themes.lightness_override = self.whole.base_lightness
        self.themes.changed.connect(self._apply_whole)
        self.themes.paletteChanged.connect(self._refresh_layer_icons)   # fester Modus, QGIS wechselt das Theme
        self.toolbar.setStyleSheet(theme.toolbar_qss(theme.current()))
        lap = self._lap(lap, "vorbereitung")
        # Kontext zuerst bestimmen, damit der Ribbon gleich im richtigen Zustand entsteht.
        self.logic = ContextLogic(self.ribbon)
        # Attributtabelle: Navigation und Kontext-Tab „Attributtabelle“ (Befehle der zuletzt aktiven Tabelle)
        self.tables = TableWatch(self.iface, self.user.table_nav())
        self.tables.start()
        self.resolver.tables = self.tables
        # Kartenreiter vor dem Kontext: die Gruppe Kartenthemen folgt dem aktiven Reiter
        self._start_map_tabs()
        self._start_view_tools()
        self.state = ContextState(self.iface, self.hub, self._on_context, tables=self.tables,
                                  map_tabs=self.map_tabs)
        self.state.start()
        # Kürzel eigener Befehle vor dem Aufbau: die Tooltips nennen das wirksame Kürzel
        self.shortcuts = CommandShortcuts(mw)
        self.resolver.shortcuts = self.shortcuts
        commands = dict(self.base.commands)
        commands.update(self.ribbon.commands)      # auch eigene Befehle der Anordnung
        self.shortcuts.install(commands.values(), self.resolver.resolve, self.hub,
                               extra=self.user.shortcut_commands(), trigger=self.resolver.trigger)
        self.widget = RibbonWidget(self.ribbon, self.resolver, self.hub, self.toolbar,
                                   logic=self.logic, user=self.user,
                                   arrangements=self.arrangements, theme_manager=self.themes,
                                   backstage=self.base.backstage if self.user.project_view() else None)
        self.widget.whole_available = True
        self.widget.project_view_available = self.base.backstage is not None
        self.widget.projectViewToggled.connect(self.project_view_toggled)
        self.widget.menubar_available = can_hide(mw)   # nicht bei nativer Menüleiste (macOS)
        self.widget.classicRequested.connect(lambda: self.set_classic(True))
        self.widget.menuBarToggled.connect(self.menubar_toggled)
        self.widget.designer_available = True
        self.widget.designerToggled.connect(self.switch_toggled)
        self.widget.labelsChanged.connect(self.labels_changed)
        self.widget.table_nav_available = True
        self.widget.tableNavChanged.connect(self._table_nav_changed)
        self.widget.map_tabs_available = True
        self.widget.mapTabsToggled.connect(self._map_tabs_toggled)
        self.widget.layoutTabsToggled.connect(self._layout_tabs_toggled)
        self.widget.layout_tabs_available = True
        self.widget.mapTabsFilterChanged.connect(self._map_tabs_filter_changed)
        self.toolbar.addWidget(self.widget)
        if self.widget.project_switch is not None:
            self.backstage = BackstageController(self.widget, self.iface, self.base.backstage, self.resolver)
            self.backstage.install()
        self.widget.keytipsToggled.connect(self.keytips_toggled)
        self.widget.shortcutsChanged.connect(self.labels_changed)
        self._install_keytips()
        self.tables.activeChanged.connect(self._table_changed)
        lap = self._lap(lap, "ribbon")

        self.toolbars.place_ribbon(self.toolbar)
        self.toolbars.hide(self.ribbon.hide_toolbars)
        self.menubar = MenuBarHider(mw)
        if self.user.menubar_hidden():
            self.menubar.hide()
            self.widget.set_menubar_hidden(self.menubar.hidden)
        if self.base.extensions.hide:
            self.toolbars.hide_bars(self.catalog.toolbars)
        self.catalog.changed.connect(self.widget.search.invalidate)   # bis zum Neuaufbau (evtl. nach Dialog)
        self.widget.search.tools = self.catalog.algorithms
        self.catalog.toolboxChanged.connect(self.widget.search.invalidate)
        self.catalog.changed.connect(self._catalog_changed)
        self.catalog.replaced.connect(self._replaced)
        self.catalog.start()
        self._apply_whole()
        self._install_radios()
        self._watch_project_load()
        self._install_map_tabs()
        self._sync_designers()
        self._lap(lap, "einsetzen")
        self.startup_ms = (time.perf_counter() - start) * 1000.0
        log.info_later(tr("Ribbon built in %.1f ms") % self.startup_ms)
        if self._start_view:
            self._start_view = False
            builtin_commands.close_styling_dock(self.iface.mainWindow())
            QTimer.singleShot(START_VIEW_DELAY_MS, self._show_start_view)

    def _show_start_view(self):
        """Seite „Start“ der Projektansicht nach dem QGIS-Start, wenn kein Projekt geladen wird (Einstellung)."""
        if self.backstage is None or self.user is None or not self.user.backstage_start():
            return
        project = QgsProject.instance()
        if project.fileName() or project.mapLayers() or project.isDirty():
            return   # ein Projekt kam von der Befehlszeile oder aus der Sitzung
        self.backstage.open("start")

    def _runtime_icon(self, command):
        icon = self.catalog.icon(command) if self.catalog is not None else QIcon()
        return icon if not icon.isNull() or self.designers is None else self.designers.icon(command)

    def _table_changed(self, _view):
        """Andere Tabelle zuletzt aktiv: Tabellenbefehle lösen auf deren Fenster neu auf."""
        if self.widget is None or self.resolver is None:
            return
        self.resolver.table_changed()
        ids = [cid for cid, cmd in self.ribbon.commands.items() if cmd.source.type == "table_action"]
        for cid in ids:
            self.widget.ctx.refresh(cid)

    def _table_nav_changed(self):
        if self.tables is not None:
            self.tables.apply(self.user.table_nav())

    def menubar_toggled(self, on):
        """QGIS-Menüleiste in allen Fenstern aus- oder einblenden (Menü ▾ und Rechtsklick im Ribbon)."""
        self.user.set_menubar_hidden(on)
        if self.menubar is not None:
            self.menubar.set_hidden(on)
        if self.widget is not None:
            self.widget.set_menubar_hidden(on)
        if self.designers is not None:
            self.designers.set_menubar_hidden(on)

    def labels_changed(self):
        """Einstellung „Beschriftung“ geändert: Hauptfenster und Layout-Fenster neu aufbauen."""
        self.request_rebuild()
        if self.designers is not None:
            self.designers.request_rebuild()

    # Layout-Fenster
    def _install_keytips(self):
        if self.widget is not None and self.keytips is None and self.user.keytips_on():
            self.keytips = KeyTipController(self.widget, self.iface.mainWindow())
            self.keytips.install()

    def keytips_toggled(self, on):
        """Einstellung „KeyTips mit Alt“ (alle Fenster): im Hauptfenster sofort, Layout-Fenster neu aufgebaut."""
        if self.user is None or on == self.user.keytips_on():
            return
        self.user.set_keytips_on(on)
        if on:
            self._install_keytips()
        elif self.keytips is not None:
            self.keytips.uninstall()
            self.keytips = None
        if self.designers is not None:
            self.designers.request_rebuild()

    def project_view_toggled(self, on):
        """Einstellung „Reiter Project“: gespeichert, Ribbon nach dem Dialog neu aufgebaut."""
        if self.user is None or on == self.user.project_view():
            return
        self.user.set_project_view(on)
        self.request_rebuild()

    def switch_toggled(self, on):
        """Schalter „Ribbon im Layout-Fenster“; umgebaut wird nach dem auslösenden Menü."""
        self.user.set_designer_ribbon(on)
        QTimer.singleShot(0, self._sync_designers)

    def _sync_designers(self):
        if self.designers is None:
            return
        if self.widget is not None and self.user.designer_ribbon():
            self.designers.start()
        else:
            self.designers.stop()

    def theme_changed(self):
        """Design im Layout-Fenster geändert: Hauptfenster nachziehen (von dort die übrigen Fenster)."""
        if self.themes is not None:
            self.themes.refresh()

    def lightness(self):
        """Helligkeit von QGIS ohne die Palette des Gesamtbilds (Modus „Automatisch“)."""
        if self.whole is not None:
            return self.whole.base_lightness()
        return QApplication.instance().palette().color(QPalette.ColorRole.Window).lightness()

    def _install_radios(self):
        try:
            view = self.iface.layerTreeView()
        except AttributeError:
            view = None
        if view is None:
            return
        self.radios = LayerTreeRadios(view, layer_tree_exclusive(view), self.hub)
        self.radios.install()
        self.radios.watch_project(QgsProject.instance())
        self.indicators = IndicatorTint(view)
        self._tint_indicators()

    # Georeferenzieren in der Karte
    def _start_georef(self):
        if self.georef_feature is None and self._claim(GeorefFeature.ID):
            self.georef_feature = GeorefFeature(self.iface, self.store)
        if self.georef_feature is not None:
            self.georef_feature.start()

    def _stop_georef(self):
        if self.georef_feature is not None:
            self.georef_feature.stop()
            self.georef_feature = None
            claims.release(GeorefFeature.ID, OWNER)

    # Kartenreiter
    @property
    def map_tabs(self):
        """Steuerung der Kartenreiter (oder None)."""
        return self.map_feature.controller if self.map_feature is not None else None

    @property
    def map_tabs_ui(self):
        """Reiterleiste über der Karte (oder None)."""
        return self.map_feature.ui if self.map_feature is not None else None

    @property
    def layout_tabs(self):
        """Steuerung der Layout-Reiter (oder None)."""
        return self.layout_feature.controller if self.layout_feature is not None else None

    def _claim(self, feature_id):
        """Anspruch auf eine Funktion; das Gesamtplugin hat Vorrang vor gleichnamigen Einzel-Plugins."""
        return claims.claim(feature_id, OWNER, claims.GESAMT)

    def _start_map_tabs(self):
        if self.map_feature is None and self._claim(MapTabsFeature.ID):
            self.map_feature = MapTabsFeature(self.iface, self.user)
        if self.map_feature is not None:
            self.map_feature.start()

    # Werkzeuge in zusätzlichen Kartenansichten
    def _start_view_tools(self):
        if self.view_tools is None:
            self.view_tools = ViewToolController(self.iface, menu_style=lambda: theme.widgets_qss(theme.current()))
            self.view_tools.start()
        if self.layout_feature is None and self._claim(LayoutTabsFeature.ID):
            self.layout_feature = LayoutTabsFeature(self.iface, self.user)
        if self.layout_feature is not None:
            self.layout_feature.start()
        if self.layer_icons is None:
            from .ui.layer_panel_icons import LayerPanelIcons
            self.layer_icons = LayerPanelIcons(self.iface)
            self.layer_icons.start()
            self._refresh_layer_icons()

    def _stop_view_tools(self):
        if self.view_tools is not None:
            self.view_tools.stop()
            lifetime.dispose(self.view_tools)
            self.view_tools = None
        if self.layout_feature is not None:
            self.layout_feature.stop()
            self.layout_feature = None
            claims.release(LayoutTabsFeature.ID, OWNER)
        if self.layer_icons is not None:
            self.layer_icons.stop()
            self.layer_icons = None

    def _install_map_tabs(self):
        if self.map_feature is None or self.map_feature.ui is not None:
            return
        if not self.map_feature.install():   # Mittelteil unbekannt: ohne Kartenreiter
            self._remove_map_tabs()
        if self.widget is not None:
            self.widget.map_tabs_available = self.map_tabs is not None

    def _remove_map_tabs(self):
        if self.map_feature is not None:
            self.map_feature.stop()
            self.map_feature = None
            claims.release(MapTabsFeature.ID, OWNER)

    def _layout_tabs_toggled(self, on):
        if self.layout_tabs is not None:
            self.layout_tabs.set_enabled(on)
        elif self.user is not None:
            self.user.set_layout_tabs(on)

    def _map_tabs_filter_changed(self):
        if self.map_tabs is not None:
            self.map_tabs.apply_filter()

    def _map_tabs_toggled(self, on):
        if self.map_tabs_ui is not None:
            self.map_tabs_ui.set_visible(on)

    def _lap(self, since, name):
        now = time.perf_counter()
        self.timings[name] = (now - since) * 1000.0
        return now

    def _extend(self):
        """Definition um Plugin-Aktionen und benötigte Werkzeuge erweitern (Anordnungen)."""
        self.catalog.scan()
        self.user.migrate_keys(self.catalog.aliases(), self.catalog.keys(), QgsApplication.locale())
        referenced = ext.referenced_ids(self.user.layout(), self.user.quick_access() or "",
                                        self.user.saved())
        needed = {c for c in referenced if ext.is_toolbox(c)}
        needed.update(ext.toolbox_id(f.algorithm) for f in self.catalog.found if f.algorithm)
        self.catalog.needed = needed
        base = ext.extend(self.base, self.catalog.found, self.catalog.algorithms(needed), referenced)
        self.arrangements.set_base(base)
        catalog = self.catalog
        self.arrangements.full_base = lambda: ext.with_algorithms(self.arrangements.base,
                                                                  catalog.algorithms())

    def _apply_whole(self):
        if self.whole is not None and self.themes is not None:
            self.whole.update(bool(self.themes.settings()["whole"]), theme.current())
        if self.map_tabs_ui is not None:
            self.map_tabs_ui.restyle()
        if self.layout_tabs is not None:
            self.layout_tabs.restyle()
        self._refresh_layer_icons()
        if self.designers is not None:
            self.designers.refresh_themes()
        self._tint_indicators()

    def _refresh_layer_icons(self):
        """Kontur-Icons im Layer-Bedienfeld nur, wenn ihre Farben zum Grund passen (Gesamtbild an oder
        Modus des Ribbons wie QGIS)."""
        if self.layer_icons is None or self.themes is None:
            return
        whole = bool(self.themes.settings()["whole"])
        self.layer_icons.refresh(whole or theme.is_dark() == (self.themes.base_lightness() < 128))

    def _tint_indicators(self):
        if self.indicators is not None and self.themes is not None:
            self.indicators.update(bool(self.themes.settings()["whole"]) and theme.is_dark())

    def _on_context(self, snapshot, events):
        changes = self.logic.update(snapshot, events)
        if changes and self.widget is not None:
            self.widget.apply_context(changes)

    def _watch_project_load(self):
        """Neuaufbau zurückstellen, solange ein Projekt gelesen wird.

        QGIS liest ein Projekt aus dem Menü (Zuletzt verwendet) synchron im Slot der Menüaktion, also noch
        innerhalb von ``QToolButton::showMenu``/``QMenu::exec`` des Ribbon-Knopfes. Ein Neuaufbau mitten im
        Lesen (ein Plugin meldet neue Aktionen) löscht diesen Knopf unter dem laufenden Aufruf: Absturz.
        """
        project = QgsProject.instance()
        self.hub.connect(project, "layerLoaded", self._on_layer_loaded)
        self.hub.connect(project, "readProject", self._project_read)
        self.hub.connect(project, "cleared", self._project_read)

    def _on_layer_loaded(self, index, _count):
        if index == 0:
            self._loading = True

    def _project_read(self, *_args):
        if not self._loading:
            return
        self._loading = False
        if self._deferred:
            self._deferred = False
            self.request_rebuild()   # singleShot(0): erst, wenn der Stapel des Lesens abgewickelt ist

    def request_rebuild(self):
        """Ribbon mit der neuen Anordnung neu aufbauen (nach der Ereignisschleife)."""
        if self.widget is None or self._pending:
            return
        self._pending = True
        QTimer.singleShot(0, self._rebuild)

    def _rebuild(self):
        self._pending = False
        if self.widget is None:
            return
        if self._loading:
            self._deferred = True    # nach dem Lesen des Projekts (_project_read)
            return
        if activation_guard.busy():
            # Ein Element des Ribbons löst gerade etwas aus (Menüeintrag, Knopf, KeyTip, Suche), auch mit
            # verschachtelter Ereignisschleife darin: nicht darunter abbauen (Absturz 2026-12-15)
            activation_guard.when_idle(self.request_rebuild)
            return
        modal = QApplication.activeModalWidget() or QApplication.activePopupWidget()
        if modal is not None:
            # Nicht unter einem offenen Dialog oder Menü abbauen (es kann aus dem Ribbon stammen)
            if self._after_modal is None:
                self._after_modal = AfterModal(modal, self._after_modal_closed)
            return
        start = time.perf_counter()
        tab = self.widget.current_tab()
        view = self.backstage.panel.state.current if self.backstage is not None and self.backstage.is_open else None
        self._teardown(keep_look=True)
        self._build()
        if self.widget is not None and tab in self.widget.tab_ids():
            self.widget.select_tab(tab)
        if view is not None and self.backstage is not None:
            self.backstage.open(view)      # Projektansicht bleibt offen (Bugliste 14)
        self._rebuilt_at = time.perf_counter()
        self.rebuild_ms = (self._rebuilt_at - start) * 1000.0
        log.info_later(tr("Ribbon rebuilt in %.1f ms") % self.rebuild_ms)

    def rebuild_gap_ms(self):
        """Mindestabstand nach dem letzten Neuaufbau: ``REBUILD_GAP_MS``, bei langsamen Neuaufbauten ihr Doppeltes."""
        return min(REBUILD_GAP_MAX_MS, max(REBUILD_GAP_MS, 2.0 * (self.rebuild_ms or 0.0)))

    def _catalog_changed(self):
        """Plugin-Aktionen geändert: neu aufbauen, aber nicht dicht hinter dem letzten Neuaufbau.

        Ändert ein Plugin seine Aktionen kurz nach einem Neuaufbau wieder (Mitschnitt 2026-12-11: Ketten
        von drei bis sechs Neuaufbauten), läuft der nächste erst nach ``rebuild_gap_ms``. Keine Änderung
        geht verloren: der Neuaufbau sucht dann alles neu. Anpassungen des Nutzers bauen sofort neu auf.
        """
        if self.widget is None or self._pending:
            return
        wait = 0.0
        if self._rebuilt_at is not None:
            wait = self.rebuild_gap_ms() - (time.perf_counter() - self._rebuilt_at) * 1000.0
        if wait <= 0:
            self.request_rebuild()
            return
        if self._throttle is None:
            self._throttle = QTimer()
            self._throttle.setSingleShot(True)
            self._throttle.timeout.connect(self.request_rebuild)
        if not self._throttle.isActive():
            self._throttle.start(int(wait) + 1)

    def _after_modal_closed(self):
        self._after_modal = None
        self.request_rebuild()

    def _replaced(self, keys):
        """Plugin hat Aktionen durch gleichnamige ersetzt: kein Neuaufbau, Einträge lösen neu auf."""
        if self.resolver is not None:
            self.resolver.forget_extensions(keys)
        if self.widget is not None:
            self.widget.search.invalidate()

    def _teardown(self, save_state=False, keep_look=False):
        """Ribbon abbauen. ``keep_look``: Gesamtbild stehen lassen (Neuaufbau, gleich danach wieder gesetzt).

        Stylesheet und Palette der Anwendung zurück- und wieder einzusetzen poliert alle Widgets aller
        Fenster zweimal neu (Mitschnitt 2026-12-11: zwei Drittel eines Neuaufbaus). Zurückgenommen wird
        nur beim Entladen, bei der klassischen Oberfläche und beim Abschalten (``_apply_whole``).
        """
        # Zuerst: Die Reste dieses Ribbons dürfen keine fremden Slots mitreißen (signals.py)
        keep_foreign_wrappers()
        if self._after_modal is not None:
            self._after_modal.cancel()
            self._after_modal = None
        if self._throttle is not None:
            self._throttle.stop()      # der nächste Aufbau sucht ohnehin alles neu
        if self.catalog is not None:
            self.catalog.changed.disconnect(self._catalog_changed)
            self.catalog.replaced.disconnect(self._replaced)
            if self.widget is not None:
                self.catalog.changed.disconnect(self.widget.search.invalidate)
                self.catalog.toolboxChanged.disconnect(self.widget.search.invalidate)
                self.widget.search.tools = None
            self.catalog.stop()
        if self.keytips is not None:
            self.keytips.uninstall()
            self.keytips = None
        if self.tables is not None:
            self.tables.stop()
            self.tables = None
        if self.widget is not None:
            self.widget.hide_popup()
        if self.radios is not None:
            self.radios.restore()
            self.radios = None
        if self.indicators is not None:
            self.indicators.restore()
            self.indicators = None
        if self.themes is not None:
            # Zuerst trennen: das Zurücksetzen der Palette soll nichts mehr auslösen
            self.themes.changed.disconnect(self._apply_whole)
            self.themes.paletteChanged.disconnect(self._refresh_layer_icons)
            self.themes.stop()
            self.themes.lightness_override = None
        if self.whole is not None and not keep_look:
            self.whole.restore()
            self.whole = None
        if self.themes is not None:
            lifetime.dispose(self.themes)
            self.themes = None
        if self.backstage is not None:
            self.backstage.uninstall()
            lifetime.dispose(self.backstage)
            self.backstage = None
        if self.state is not None:
            self.state.stop()
            self.state = None
        if self.layers is not None:
            self.layers.stop()
            self.layers = None
        if self.shortcuts is not None:
            self.shortcuts.uninstall()
            self.shortcuts = None
        self.hub.disconnect_all()
        if self.menubar is not None:
            self.menubar.restore()
            self.menubar = None
        if self.toolbars is not None:
            self.toolbars.restore()
            self.toolbars.remove_ribbon()
            if save_state:
                # Beim Beenden hat QGIS den Zustand schon gespeichert (aboutToQuit, vor dem
                # Entladen), mit ausgeblendeten Leisten: so schreiben, wie ohne Ribbon
                self.toolbars.save_window_state()
            lifetime.dispose(self.toolbars)
            self.toolbars = None
        if self.toolbar is not None:
            self.toolbar.setParent(None)
            lifetime.dispose(self.toolbar)
            self.toolbar = None
        self.widget = None
        self.logic = None
        if self.resolver is not None:
            self.resolver.clear()
            self.resolver.extensions = None
            self.resolver = None
        if self.catalog is not None:
            icons.set_runtime_icons(None)
            motifs.set_provider(None)
            lifetime.dispose(self.catalog)
            self.catalog = None
        if self.arrangements is not None:
            self.arrangements.full_base = None
        if self.registered:
            builtin_commands.unregister_all()
            custom_controls.unregister_all()
            layout_item_controls.unregister_all()
            dialog_commands.unregister_all()
            self.registered = False

    def unload(self):
        profiler = sys.modules.get(__package__ + ".qgis_integration.profiler")
        if profiler is not None and profiler.running():
            profiler.stop()    # stellt die Hüllen um Ribbon-Funktionen wieder her
        self._stop_georef()
        self._remove_map_tabs()
        self._stop_view_tools()
        if self.designers is not None:
            self.designers.close()
            self.designers = None
        self._teardown(save_state=True)
        activation_guard.stop()
        if self._throttle is not None:
            self._throttle.timeout.disconnect(self.request_rebuild)
            lifetime.dispose(self._throttle)
            self._throttle = None
        self._rebuilt_at = None
        yaml_cache.set_dir(None)
        self._remove_view_action()
        self._remove_help_action()
        guide.close_help()
        crash_log.stop()
        if self.arrangements is not None:
            self.arrangements.changed.disconnect(self.request_rebuild)
            lifetime.dispose(self.arrangements)
            self.arrangements = None
        claims.release_all(OWNER)
        lifetime.reset()      # Phase 2 für alles Ausstehende, danach hält lifetime nichts mehr
