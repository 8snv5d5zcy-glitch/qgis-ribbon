"""Befehlsquellen auflösen: Command -> QGIS-Aktion, Menü, Dock, Methode, Algorithmus.

Grundsatz: vorhandene QActions werden nicht nachgebaut, sondern
gespiegelt. Der Ribbon-Button löst die QGIS-Aktion aus und übernimmt deren
Zustand (aktiv, abgehakt). Fehlt eine Quelle, liefert der Resolver einen
nicht verfügbaren Eintrag mit Begründung; der Button wird ausgegraut statt
abzustürzen.

Quellen können verschwinden, während der Ribbon steht (Plugin entladen oder neu
geladen, Skript gelöscht). Ein gemerktes Ergebnis mit gelöschter Quelle wird
verworfen und neu aufgelöst; bleibt die Quelle weg, ist der Befehl nicht verfügbar.
Ein Klick darauf ist kein Fehler: kein Hinweis in der Meldungsleiste, nur ein
Eintrag im Protokoll und eine neue Suche im Katalog der Erweiterungen.

Layout-Fenster: Mit ``window`` sucht der Resolver Aktionen, Menüs und Docks dort
statt im Hauptfenster. ``designer_action`` ist eine Aktion dieses Fensters,
``designer_item`` ein Element-Werkzeug (``_item_action``), ``designer_edit`` eine
der fünf Bearbeiten-Aktionen ohne objectName (``_edit_action``).

Formwerkzeuge (``qgis_shape``): Ihre Aktionen haben keinen objectName, tragen aber die
Werkzeug-ID in ``data()`` und sitzen in Gruppenknöpfen der Leiste ``mShapeDigitizeToolBar``
(``shape_action``). Ausgelöst wird über den Knopf (``fire_shape``): ``trigger()`` der Aktion
wechselt die Form nur bei der Standardaktion des Knopfs.
"""

import re

from qgis.core import Qgis, QgsApplication, QgsLayoutItemRegistry, QgsMessageLog
from qgis.gui import QgsGui
from qgis.PyQt.QtCore import QObject, Qt
from qgis.PyQt.QtGui import QCursor, QIcon, QKeySequence
from qgis.PyQt.QtWidgets import QAction, QDockWidget, QMenu, QToolBar, QToolButton

from . import custom_commands
from ..core import extensions as ext
from ..kit.signals import alive
from ..kit.i18n import tr
from ..core.inventory import CRASHING_ACTIONS, DESIGNER_EDIT_ROLES

LOG_TAG = "QGIS Ribbon"
ACTIVE_LAYER = "@aktiver_layer"
ITEM_MENU = "mItemMenu"   # Menü „Element hinzufügen“ des Layout-Fensters
EDIT_MENU = "menuEdit"    # Menü „Bearbeiten“ des Layout-Fensters
SHAPE_TOOLBAR = "mShapeDigitizeToolBar"   # Leiste der Formwerkzeuge (Quelltyp ``qgis_shape``)
EDIT_KEYS = {"undo": QKeySequence.StandardKey.Undo, "redo": QKeySequence.StandardKey.Redo,
             "cut": QKeySequence.StandardKey.Cut, "copy": QKeySequence.StandardKey.Copy,
             "paste": QKeySequence.StandardKey.Paste}


MNEMONIC_SUFFIX = re.compile(r"\s*\(&[^&)]\)")


def clean_text(text):
    """Mnemonik (&) und Auslassungspunkte aus QGIS-Texten entfernen."""
    if not text:
        return ""
    text = text.replace("&&", "\0").replace("&", "").replace("\0", "&")
    return text.replace("…", "").replace("...", "").strip()


def display_text(text):
    """Wie ``clean_text``, zusätzlich ohne angehängtes Kürzel: „Neues Drucklayout… (&P)“.

    Nur zum Anzeigen: ``clean_text`` geht in gespeicherte Schlüssel der Plugin-Befehle ein.
    """
    return clean_text(MNEMONIC_SUFFIX.sub("", text or ""))


class Resolved(object):
    """Ergebnis der Auflösung eines Befehls."""

    __slots__ = ("available", "reason", "action", "callback", "menu", "icon",
                 "qgis_text", "shortcut", "source")

    def __init__(self, available=True, reason=None, action=None, callback=None, menu=None,
                 icon=None, qgis_text=None, shortcut=None, source=None):
        self.available = available
        self.reason = reason
        self.action = action          # QAction, deren Zustand gespiegelt wird
        self.callback = callback      # sonst: Funktion beim Klick
        self.menu = menu              # qgis_menu: vorhandenes QGIS-Menü
        self.icon = icon if icon is not None else QIcon()
        self.qgis_text = qgis_text
        self.shortcut = shortcut
        self.source = source          # Objekt hinter ``callback`` (z. B. Panel); gelöscht = neu auflösen


def unavailable(reason, icon=None):
    return Resolved(available=False, reason=reason, icon=icon)


class ActionResolver(object):
    def __init__(self, iface, env=None, window=None):
        self.iface = iface
        self._window = window     # Layout-Fenster; None: Hauptfenster
        # Umgebung der eigenen Befehle (iface, Layer-Beobachter)
        self.env = env if env is not None else custom_commands.CommandEnv(iface)
        self.shortcuts = None       # command_shortcuts.CommandShortcuts (Kürzel eigener Befehle) oder None
        # Aktionen anderer Plugins (qgis_integration.extensions.ExtensionCatalog)
        self.extensions = None
        # Zuletzt aktive Attributtabelle (qgis_integration.table_watch.TableWatch)
        self.tables = None
        self._actions = None
        self._missing = set()   # rekursiv gesucht und nicht gefunden (bis refresh)
        self._nested = {}       # {QAction/QMenu: (Namen, doppelte Namen)} im ganzen Fenster (bis refresh)
        self._cache = {}
        self.epoch = 0            # zählt ``forget``: Einträge mit älterem Stand lösen neu auf
        self.table_epoch = 0      # zählt Wechsel der aktiven Attributtabelle (Quelltyp table_action)
        self._icons = {}

    @property
    def window(self):
        return self._window if self._window is not None else self.iface.mainWindow()

    # Index der QActions des Fensters
    def refresh(self):
        """Fehlgriffe vergessen, damit inzwischen entstandene Aktionen (Plugins) gefunden werden."""
        self._missing.clear()
        self._nested.clear()

    def _build_index(self):
        # Die meisten Aktionen sind direkte Kinder des Hauptfensters.
        index = {}
        for act in self.window.findChildren(QAction, options=Qt.FindChildOption.FindDirectChildrenOnly):
            name = act.objectName()
            if name and name not in index:
                index[name] = act
        self._actions = index

    def find_action(self, name):
        if self._actions is None:
            self._build_index()
        act = self._actions.get(name)
        if act is not None and not alive(act):
            del self._actions[name]
            act = None
        if act is None and name not in self._missing:
            act = self._find_nested(QAction, name)
            if act is None:
                self._missing.add(name)
            else:
                self._actions[name] = act
        return act

    def _find_nested(self, cls, name):
        """Aktion oder Menü ``name``, das kein direktes Kind des Fensters ist.

        Solche Aktionen sitzen meist in Widgets der Werkzeugleisten (Einrasten, Topologisch
        bearbeiten) oder in Menüs. Dort zuerst suchen (kleine Teilbäume). Für den Rest des Fensters
        gilt ein Verzeichnis aller Namen, einmal je ``refresh`` angelegt (neu, wenn ein Eintrag gelöscht
        oder aus dem Fenster genommen ist): Jede erfolglose rekursive
        Suche nach einem einzelnen Namen durchlief das ganze Fenster (QGIS 3.34 mit 70 Layern 20 bis
        35 ms je Name; fehlende Aktionen anderer QGIS-Versionen oder nicht geladener Plugins kosteten
        so beim Öffnen des Editors über 200 ms). Das Verzeichnis kostet einen Durchlauf.
        """
        mw = self.window
        scopes = mw.findChildren(QToolBar, options=Qt.FindChildOption.FindDirectChildrenOnly) if cls is QAction else []
        if hasattr(mw, "menuBar"):
            scopes.append(mw.menuBar())
        for scope in scopes:
            obj = scope.findChild(cls, name)
            if obj is not None:
                return obj
        index, twice = self._nested.get(cls) or ({}, ())
        if not self._nested or (name in index and not _inside(index[name], mw)):
            self._nested = self._scan(mw)
            index, twice = self._nested[cls]
        if name in twice:
            # Gleicher Name mehrfach: wie die Einzelsuche entscheiden (direkte Kinder zuerst)
            return mw.findChild(cls, name)
        obj = index.get(name)
        if obj is None:
            # Nach dem Verzeichnis entstanden: direkte Kinder des Fensters kosten wenig (Menüs, die
            # ``menuBar().addMenu`` nicht umhängt, Aktionen am Fenster); tiefer erst nach ``refresh``
            obj = mw.findChild(cls, name, Qt.FindChildOption.FindDirectChildrenOnly)
        return obj

    @staticmethod
    def _scan(window):
        """{QAction/QMenu: ({objectName: Objekt}, {Namen, die mehrfach vorkommen})} im ganzen Fenster.

        Ein Durchlauf für beide Klassen: Der Durchlauf kostet, nicht die Zahl der Treffer. Die Wrapper
        hängen nur an diesem Verzeichnis und sterben mit ``refresh`` über den Verweiszähler (unschädlich,
        Konventionen „Fremde Wrapper festhalten“).
        """
        out = {QAction: ({}, set()), QMenu: ({}, set())}
        for obj in window.findChildren(QObject):
            cls = QAction if isinstance(obj, QAction) else QMenu if isinstance(obj, QMenu) else None
            name = obj.objectName() if cls is not None else None
            if not name:
                continue
            index, twice = out[cls]
            if name in index:
                twice.add(name)
            else:
                index[name] = obj
        return out

    def theme_icon(self, name):
        if not name:
            return QIcon()
        icon = self._icons.get(name)
        if icon is None:
            icon = QgsApplication.getThemeIcon(name)
            self._icons[name] = icon
        return icon

    # Auflösen
    def resolve(self, command):
        """Command -> Resolved. Verfügbare Ergebnisse werden zwischengespeichert."""
        cached = self._cache.get(command.id)
        if cached is not None:
            if not self._stale(command, cached):
                return cached
            del self._cache[command.id]
        handler = getattr(self, "_resolve_" + command.source.type)
        try:
            res = handler(command)
        except Exception as exc:  # Resolver darf den Aufbau nie abbrechen
            QgsMessageLog.logMessage(tr("Command %s cannot be resolved: %s") % (command.id, exc),
                                     LOG_TAG, Qgis.MessageLevel.Warning)
            res = unavailable(tr("Error while resolving: %s") % exc)
        if command.icon:
            res.icon = self.theme_icon(command.icon)
        if res.shortcut is None and self.shortcuts is not None:
            res.shortcut = self.shortcuts.text(command.id)    # vom Nutzer vergebenes Kürzel (Stellvertreter)
        if res.available:
            self._cache[command.id] = res
        return res

    def _stale(self, command, res):
        """Gemerktes Ergebnis, dessen Quelle inzwischen gelöscht ist (oder nicht mehr die aktive Tabelle)."""
        if res.action is not None and not alive(res.action):
            return True
        if res.menu is not None and not alive(res.menu):
            return True
        if res.source is not None and not alive(res.source):
            return True
        if command.source.type == "table_action":
            from .table_watch import table_dialog
            view = self.tables.active if self.tables is not None else None
            return view is None or not alive(view) or table_dialog(view) is not res.source
        if command.source.type == "processing":
            return QgsApplication.processingRegistry().algorithmById(command.source.get("algorithm")) is None
        return False

    def vanished(self, command):
        """Ist die Quelle des Befehls inzwischen weg? (Gemerktes Ergebnis wird dann verworfen.)"""
        cached = self._cache.get(command.id)
        if cached is None or not self._stale(command, cached):
            return False
        del self._cache[command.id]
        return True

    def version(self, command):
        """Stand, mit dem ein Eintrag sein Ergebnis gemerkt hat; ändert er sich, löst der Eintrag neu auf."""
        return self.epoch, (self.table_epoch if command.source.type == "table_action" else 0)

    def table_changed(self):
        """Andere Attributtabelle aktiv: Tabellenbefehle lösen beim nächsten Abgleich neu auf."""
        self.table_epoch += 1

    def forget(self, command_ids):
        """Gemerkte Ergebnisse verwerfen (Plugin hat Aktionen durch gleichnamige ersetzt).

        Einträge im Ribbon lösen beim nächsten Abgleich oder Klick neu auf (``epoch``).
        """
        for cid in command_ids:
            self._cache.pop(cid, None)
        self.epoch += 1

    def forget_extensions(self, keys):
        self.forget([ext.plugin_id(k) for k in keys])

    def clear(self):
        self._cache.clear()
        self._actions = None
        self._nested.clear()
        self.env.close()

    def _from_action(self, act):
        seq = act.shortcut()
        return Resolved(action=act, icon=act.icon(), qgis_text=display_text(act.text()),
                        shortcut=seq.toString(QKeySequence.SequenceFormat.NativeText) if not seq.isEmpty() else None)

    def _resolve_qgis_action(self, command):
        name = command.source.get("object_name")
        if name in CRASHING_ACTIONS:
            return unavailable(tr("QGIS action %s is blocked: triggering it crashes QGIS") % name)
        act = self.find_action(name)
        if act is None:
            return unavailable(tr("QGIS action %s not found") % name)
        return self._from_action(act)

    _resolve_designer_action = _resolve_qgis_action

    def _resolve_designer_item(self, command):
        found = _item_action(self.window, command.source)
        if found is None:
            return unavailable(tr("Layout item %s not available") % command.source.get("item"))
        menu, act = found
        if not command.source.get("submenu"):
            return self._from_action(act)
        # Untermenü direkt hinter dem Werkzeug (Dynamischer Text hinter Beschriftung)
        actions = menu.actions()
        following = actions[actions.index(act) + 1] if act is not actions[-1] else None
        if following is None or following.menu() is None:
            return unavailable(tr("Layout item %s not available") % command.source.get("item"))
        sub = following.menu()
        return Resolved(menu=sub, icon=sub.icon(), qgis_text=display_text(sub.title()))

    def _resolve_designer_edit(self, command):
        act = _edit_action(self.window, command.source.get("role"))
        if act is None:
            return unavailable(tr("QGIS action %s not found") % command.source.get("role"))
        return self._from_action(act)

    def _resolve_table_action(self, command):
        """Aktion im Fenster der zuletzt aktiven Attributtabelle; wirkt auf deren Layer.

        Wechselt die Tabelle, erkennt ``_stale`` gemerkte Ergebnisse als veraltet; Einträge im Ribbon
        lösen über ``version`` neu auf (``table_changed``, vom Plugin bei ``TableWatch.activeChanged``).
        """
        from .table_watch import table_dialog
        view = self.tables.active if self.tables is not None else None
        dialog = table_dialog(view) if view is not None and alive(view) else None
        if dialog is None:
            return unavailable(tr("No attribute table active"))
        name = command.source.get("object_name")
        act = dialog.findChild(QAction, name, Qt.FindChildOption.FindDirectChildrenOnly) or dialog.findChild(
            QAction, name)
        if act is None:
            return unavailable(tr("QGIS action %s not found") % name)
        res = self._from_action(act)
        res.source = dialog
        return res

    def _resolve_qgis_shape(self, command):
        """Formwerkzeug: Aktion mit ``data() == id`` in der Formen-Leiste, ausgelöst über ihren Knopf.

        ``source`` ist der Knopf: Baut QGIS die Leiste neu auf, ist er gelöscht und ``_stale`` löst neu auf.
        """
        shape_id = command.source.get("id")
        found = shape_action(self.window, shape_id)
        if found is None:
            return unavailable(tr("Shape tool %s not found") % shape_id)
        button, act = found
        res = self._from_action(act)
        res.callback = lambda: fire_shape(button, act)
        res.source = button
        return res

    def _resolve_plugin_action(self, command):
        name = command.source.get("object_name")
        plugin = command.source.get("plugin")
        if name in CRASHING_ACTIONS:
            return unavailable(tr("QGIS action %s is blocked: triggering it crashes QGIS") % name)
        act = self.find_action(name)
        if act is None:
            act = _plugin_attribute_action(plugin, name)
        if act is None:
            return unavailable(tr("Action %s not found (plugin %s not loaded?)") % (name, plugin))
        return self._from_action(act)

    def _resolve_extension(self, command):
        act = self.extensions.action(command.source.get("key")) if self.extensions is not None else None
        if act is None:
            return unavailable(tr("Extension not loaded or item removed"))
        # Ein Menü der Aktion wird zum Split-Button (core.extensions), nicht zum reinen Dropdown
        return self._from_action(act)

    def _resolve_qgis_menu(self, command):
        name = command.source.get("object_name")
        # Verzeichnis statt Einzelsuche: rekursiv über das ganze Hauptfenster kostete im echten QGIS
        # 6 ms je Menü, und ein fehlendes Menü wurde bei jedem Auflösen erneut gesucht
        menu = self._find_nested(QMenu, name)
        if menu is None:
            return unavailable(tr("QGIS menu %s not found") % name)
        return Resolved(menu=menu, icon=menu.icon(), qgis_text=display_text(menu.title()))

    def _resolve_dock(self, command):
        name = command.source.get("object_name")
        mw = self.window
        dock = (mw.findChild(QDockWidget, name, options=Qt.FindChildOption.FindDirectChildrenOnly)
                or mw.findChild(QDockWidget, name))
        if dock is None:
            return unavailable(tr("Panel %s not found") % name)
        title = display_text(dock.windowTitle())
        if command.source.get("modus") == "zeigen":
            # Nur öffnen und nach vorn holen; ein zweiter Klick schließt nicht.
            def show():
                if hasattr(dock, "setUserVisible"):  # QgsDockWidget
                    dock.setUserVisible(True)
                else:
                    dock.show()
                dock.raise_()

            return Resolved(callback=show, icon=dock.toggleViewAction().icon(), qgis_text=title, source=dock)
        act = dock.toggleViewAction()
        return Resolved(action=act, icon=act.icon(), qgis_text=title)

    def _resolve_iface_method(self, command):
        method = command.source.get("method")
        args = list(command.source.get("args") or [])
        parts = method.split(".")
        obj = self.iface
        for i, part in enumerate(parts):
            if not hasattr(obj, part):
                return unavailable(tr("iface method %s not available") % method)
            if i < len(parts) - 1:
                attr = getattr(obj, part)
                obj = attr() if callable(attr) else attr
        if not callable(getattr(obj, parts[-1])):
            return unavailable(tr("iface method %s not callable") % method)
        iface = self.iface

        def call():
            target = iface
            for part in parts[:-1]:
                attr = getattr(target, part)
                target = attr() if callable(attr) else attr
            values = []
            for a in args:
                if a == ACTIVE_LAYER:
                    layer = iface.activeLayer()
                    if layer is None:
                        iface.messageBar().pushMessage(
                            LOG_TAG, tr("No active layer selected."), level=Qgis.MessageLevel.Warning, duration=4)
                        return
                    a = layer
                values.append(a)
            getattr(target, parts[-1])(*values)

        return Resolved(callback=call)

    def _resolve_iface_action(self, command):
        """QAction, die ``iface`` über einen Methodenpfad liefert.

        Für Aktionen ohne eindeutigen objectName, die nicht am Hauptfenster
        hängen, z. B. ``cadDockWidget.enableAction`` (Schalter der erweiterten
        Digitalisierung, sitzt im Panel und hat keinen Text).
        """
        method = command.source.get("method")
        obj = self.iface
        for part in method.split("."):
            attr = getattr(obj, part, None)
            if attr is None:
                return unavailable(tr("iface method %s not available") % method)
            obj = attr() if callable(attr) else attr
        if not isinstance(obj, QAction):
            return unavailable(tr("QGIS action %s not found") % method)
        return self._from_action(obj)

    def _resolve_processing(self, command):
        alg_id = command.source.get("algorithm")
        alg = QgsApplication.processingRegistry().algorithmById(alg_id)
        if alg is None:
            return unavailable(tr("Processing algorithm %s not found") % alg_id)

        def call():
            import processing
            processing.execAlgorithmDialog(alg_id)

        return Resolved(callback=call, icon=alg.icon(), qgis_text=alg.displayName())

    def _resolve_custom(self, command):
        cid = command.source.get("id")
        factory = custom_commands.get(cid)
        if factory is None:
            if command.gallery is not None and command.gallery.items:
                return Resolved()  # Galerie nur mit festen Einträgen
            if command.kind == "control":
                return unavailable(tr("Control not available yet"))
            return unavailable(tr("Command not available yet"))
        kind = custom_commands.kind_of(cid)
        if kind != "button":
            # Steuerelemente und Galerien baut die Oberfläche (ui.controls)
            return Resolved()
        result = factory(self.env, command)
        if isinstance(result, custom_commands.Unavailable):
            return unavailable(result.reason)
        if isinstance(result, QMenu):
            # Eigenes Menü: wird wie ein QGIS-Menü eingehängt
            return Resolved(menu=result, icon=result.icon())
        shortcut = self.shortcuts.text(command.id) if self.shortcuts is not None else None
        if isinstance(result, QAction):
            # Eigene Aktion mit Zustand: wird wie eine QGIS-Aktion gespiegelt
            return Resolved(action=result, icon=result.icon(), shortcut=shortcut)
        return Resolved(callback=result, shortcut=shortcut)

    # Ausführen
    def trigger(self, command):
        res = self.resolve(command)
        if not res.available:
            if self.extensions is not None and command.source.type == "extension":
                self.extensions.schedule()
            return False
        if res.action is not None and res.callback is None:
            return self.call(command, res.action.trigger)
        if res.callback is not None:
            return self.call(command, res.callback)
        if res.menu is not None:
            return self.call(command, lambda: res.menu.popup(QCursor.pos()))
        return True

    def call(self, command, fn):
        """``fn`` für ``command`` ausführen; Fehler melden statt den Ribbon abzubrechen.

        Ist die Quelle währenddessen verschwunden, ist das kein Fehler (``gone``).
        """
        try:
            fn()
        except Exception as exc:
            if self.vanished(command):
                self.gone(command)
            else:
                self.report(command, exc)
            return False
        return True

    def gone(self, command):
        """Quelle verschwunden: Protokoll und neue Suche im Katalog, keine Fehlermeldung."""
        QgsMessageLog.logMessage(tr("Command %s: source no longer exists") % command.id,
                                 LOG_TAG, Qgis.MessageLevel.Info)
        if self.extensions is not None:
            self.extensions.schedule()

    def report(self, command, exc):
        QgsMessageLog.logMessage(tr("Command %s failed: %s") % (command.id, exc),
                                 LOG_TAG, Qgis.MessageLevel.Critical)
        self.iface.messageBar().pushMessage(
            LOG_TAG, tr("“%s” failed: %s") % (command.label, exc),
            level=Qgis.MessageLevel.Critical, duration=6)


def _inside(obj, window):
    """Lebt ``obj`` noch und hängt es (über seine Eltern) noch am Fenster?"""
    if not alive(obj):
        return False
    parent = obj.parent()
    while parent is not None:
        if parent is window:
            return True
        parent = parent.parent()
    return False


def _item_registry():
    return QgsGui.layoutItemGuiRegistry()


def _item_ids(source):
    """IDs der Registry zu einem Element-Werkzeug, in der Reihenfolge von QGIS.

    Die Texte der Registry sind übersetzt, und manche Elemente teilen sich Typ und
    Gruppe (Bild und Nordpfeil). Eindeutig sind nur Typ, Gruppe und Nummer darin.
    """
    value = getattr(QgsLayoutItemRegistry.ItemType, source.get("item") or "", None)
    if value is None:
        return []
    wanted = int(getattr(value, "value", value))
    group = source.get("group") or ""
    registry = _item_registry()
    return [i for i in registry.itemMetadataIds()
            if registry.itemMetadata(i).type() == wanted and registry.itemMetadata(i).groupId() == group]


def core_item_tool(action):
    """Werkzeug eines Elements von QGIS (``action.data()``: ID der Registry, Typ unter ``PluginItem``)."""
    item_id = action.data()
    if not isinstance(item_id, int) or item_id not in _item_registry().itemMetadataIds():
        return False
    first = QgsLayoutItemRegistry.ItemType.PluginItem
    return _item_registry().itemMetadata(item_id).type() < int(getattr(first, "value", first))


def _walk_menu(menu):
    for act in menu.actions():
        yield menu, act
        if act.menu() is not None:
            yield from _walk_menu(act.menu())


def _window_menu(window, name):
    # Über die Menüleiste: findChild über das ganze Fenster kostet je Aufruf einige Millisekunden
    menu = window.menuBar().findChild(QMenu, name)
    return menu if menu is not None else window.findChild(QMenu, name)


def edit_actions(window):
    """Aktionen im Menü „Bearbeiten“ des Layout-Fensters."""
    menu = _window_menu(window, EDIT_MENU)
    return menu.actions() if menu is not None else []


def _item_action(window, source):
    """(Menü, Aktion) des Element-Werkzeugs oder None; ``action.data()`` ist die ID der Registry."""
    ids = _item_ids(source)
    index = source.get("index") or 0
    menu = _window_menu(window, ITEM_MENU)
    if menu is None or index >= len(ids):
        return None
    for owner, act in _walk_menu(menu):
        if act.data() == ids[index]:
            return owner, act
    return None


def _edit_action(window, role):
    """Bearbeiten-Aktion ohne objectName: nach Standard-Kürzel, sonst nach Lage im Menü.

    Der Nutzer kann die Kürzel ändern. Das Menü hat genau fünf Aktionen ohne Namen,
    in der Reihenfolge von ``DESIGNER_EDIT_ROLES``.
    """
    menu = _window_menu(window, EDIT_MENU)
    if menu is None or role not in EDIT_KEYS:
        return None
    unnamed = [a for a in menu.actions() if not a.objectName() and not a.isSeparator() and a.menu() is None]
    bindings = QKeySequence.keyBindings(EDIT_KEYS[role])
    for act in unnamed:
        if any(key in bindings for key in act.shortcuts()):
            return act
    if len(unnamed) == len(DESIGNER_EDIT_ROLES):
        return unnamed[DESIGNER_EDIT_ROLES.index(role)]
    return None


def shape_action(window, shape_id):
    """(Knopf, Aktion) des Formwerkzeugs ``shape_id`` in der Formen-Leiste oder None.

    Die Knöpfe haben keinen objectName; die Aktionen liegen in ihrem Menü oder als Standardaktion.
    """
    bar = window.findChild(QToolBar, SHAPE_TOOLBAR) if shape_id else None
    if bar is None:
        return None
    for button in bar.findChildren(QToolButton):
        acts = list(button.actions())
        if button.menu() is not None:
            acts += button.menu().actions()
        if button.defaultAction() is not None:
            acts.append(button.defaultAction())
        for act in acts:
            if act.data() == shape_id:
                return button, act
    return None


def fire_shape(button, act):
    """Formwerkzeug wählen wie in QGIS: Die Aktion wird Standardaktion ihres Knopfs, dann ein Klick darauf."""
    if not act.isEnabled() or act.isChecked():
        return   # angehakt = schon gewählt; ein Klick darauf hakte die Form in QGIS ab
    button.setDefaultAction(act)
    button.click()


def _plugin_attribute_action(plugin, name):
    """QAction eines geladenen Plugins über dessen Attribute finden (wie im Inventar)."""
    try:
        from qgis import utils
    except ImportError:
        return None
    obj = utils.plugins.get(plugin)
    if obj is None:
        return None
    for value in list(vars(obj).values()):
        if isinstance(value, QAction):
            candidates = [value]
        elif isinstance(value, (list, tuple)):
            candidates = [v for v in value if isinstance(v, QAction)]
        elif isinstance(value, dict):
            candidates = [v for v in value.values() if isinstance(v, QAction)]
        else:
            continue
        for act in candidates:
            if act.objectName() == name:
                return act
    return None
