"""Aktionen anderer Plugins und Werkzeuge des Werkzeugkastens finden und beobachten.

``ExtensionCatalog`` sucht, was Plugins in QGIS ablegen, und liefert es an
``core.extensions``:

- Plugin-Menüs (Abschnitt ``extensions.menus`` der Definition): je Plugin ein
  Untermenü (``iface.addPluginToMenu`` & Co.), dessen Aktionen eine Gruppe im
  Tab „Erweiterungen“ bilden. Ein Eintrag direkt im Menü (ohne Untermenü, wie
  die DB-Verwaltung) bildet eine Gruppe für sich. Aktionen von QGIS selbst (``mAction…``) und die
  Menüeinträge der Verarbeitung (``mProcessing…``) gehören nicht dazu.
- Werkzeugleisten: die Sammelleisten (``extensions.toolbars``) und eigene
  Leisten der Plugins (alle direkten Leisten des Hauptfensters, die weder dort
  noch unter ``qgis_toolbars`` stehen). Aktionen, die schon im Menü
  vorkommen, zählen einmal. Buttons der Verarbeitung (``mProcessingAlg_<id>``)
  werden zum Werkzeug. Ein eingebetteter Button (``toolbar.addWidget(QToolButton)``)
  und eine Aktion mit eigenem Menü werden zum Split-Button: Hauptaktion des
  Buttons plus die Einträge seines Dropdowns. Ein eingebetteter Button ohne Aktion
  und ohne Dropdown (Plugin hängt nur an ``clicked``) bekommt eine Stellvertreter-Aktion
  (``ButtonAction``). Eingebettete Felder (``field_kind``): Comboboxen, Layer-Comboboxen
  und Zahlenfelder werden ein Steuerelement, das das Feld spiegelt (``ui/controls/plugin_fields``);
  hat eine Leiste andere Felder (Textfeld, eigenes Widget), bekommt ihre Gruppe einen Knopf
  „Leiste anzeigen“ (``BarAction``), der die Leiste kurz als Popup zeigt.
  Aktionen, die die Definition schon als Befehl enthält
  (``known``: objectNames, z. B. die Werkzeugkiste der Verarbeitung), erscheinen
  nicht noch einmal.
- Plugin-Hauptmenüs: ein Menü der Menüleiste, das in Python erzeugt wurde
  (``sip.ispycreated``), kein Plugin-Menü der Definition ist und nicht unter
  ``extensions.skip_menus`` steht (Verarbeitung). Alles darin zählt; Gruppe ist der
  Menütitel, Schlüsselwurzel ``menubar/<objectName oder Titel>``.
- Untermenüs innerhalb der Gruppe eines Plugins mit mindestens zwei Einträgen werden ein
  Dropdown (``FoundAction.menu``), mit einem Eintrag wird der Eintrag ein Button.
- Menüs und Leisten von QGIS (Layer › Layer hinzufügen, Leiste Layer verwalten …):
  Aktionen, die in Python erzeugt wurden und keinem mit QGIS ausgelieferten Plugin und
  nicht dem Ribbon gehören. Gruppe = Name des besitzenden Plugins, sonst Titel des Menüs
  bzw. der Leiste.
- Ein Name wie von QGIS (``mAction…``) zählt als Plugin-Aktion, wenn die Aktion in Python
  erzeugt wurde und keinem ausgelieferten Plugin gehört (Plugins melden Kürzel so beim
  Tastenkürzel-Manager an).
- Wem eine Aktion gehört, sucht ``_owners`` in den Attributen der geladenen Plugins bis
  Tiefe 3 (Listen, Dicts und Objekte aus dem Paket des Plugins), zyklensicher. Das
  bestimmt nur noch die Beschriftung der Gruppe und nimmt ausgelieferte Plugins aus.
- Gleicher Ort und gleicher Text: der spätere Eintrag bekommt ``#2``, ``#3`` …
- Werkzeugkasten: alle Algorithmen der Processing-Registry.

Menüs werden über ``actions()`` und ``menu()`` abgelaufen (``submenus``): Ein mit
``addMenu(QMenu)`` eingehängtes Untermenü ist kein Kind des Menüs, ``findChildren``
fände es nicht.

Beobachtet wird ereignisgesteuert: Ereignisfilter für ``ActionAdded`` und
``ActionRemoved`` an den Menüs (samt Untermenüs) und Leisten, ``ChildAdded``/``ChildRemoved``
(Widgets) am Hauptfenster für neue Leisten, Signale der Processing-Registry
und ihrer Anbieter über den zentralen Hub. Nach einer Änderung wird nach der
Ereignisschleife neu gesucht; ``changed`` kommt nur, wenn sich der Inhalt
wirklich geändert hat (Plugin geladen oder entladen, benötigtes Werkzeug
dazugekommen oder weggefallen).

``DesignerCatalog`` macht dasselbe für ein Layout-Fenster: Es zählen nur die Leisten
von QGIS, die der Ribbon dort ersetzt. Eigene Leisten fremder Plugins bleiben sichtbar.
Plugins legen ihre Aktionen oft erst in ihrem eigenen Handler von
``layoutDesignerOpened`` ab, also nach dem Aufbau des Ribbons; das meldet der Ereignisfilter.
"""

import dataclasses
import os
import sys
import weakref

from qgis.core import QgsApplication, QgsProcessingAlgorithm
from qgis.PyQt import sip
from qgis.PyQt.QtCore import QEvent, QObject, QPoint, Qt, QTimer, pyqtSignal
from qgis.PyQt.QtGui import QCursor, QIcon
from qgis.PyQt.QtWidgets import (QAction, QComboBox, QDockWidget, QDoubleSpinBox, QLabel, QSpinBox, QToolBar,
                                 QToolButton, QWidgetAction)

from ..core import extensions as ext
from ..core.model import ExtensionSources
from ..core.text import plain_text
from .action_resolver import clean_text, core_item_tool, edit_actions
from ..kit.signals import alive
from ..kit.i18n import tr
from ..kit import lifetime

QGIS_PREFIX = "mAction"
PROCESSING_PREFIX = "mProcessing"
PROCESSING_BUTTON = "mProcessingAlg_"
OWN_PACKAGE = __name__.split(".")[0]   # Paketname des Ribbons, wie QGIS ihn geladen hat
OWN_PREFIX = "mActionQgisRibbon"       # Aktionen des Ribbons in Menüs von QGIS (Ansicht, Hilfe)
OWNER_DEPTH = 3                        # Tiefe der Suche nach dem Besitzer einer Aktion
DEBOUNCE_MS = 300                      # Ruhezeit vor dem Suchlauf: viele Änderungen kurz nacheinander = ein Lauf
_ACTION_EVENTS = (QEvent.Type.ActionAdded, QEvent.Type.ActionRemoved)
_CHILD_EVENTS = (QEvent.Type.ChildAdded, QEvent.Type.ChildRemoved)
_EVENT_NAMES = {QEvent.Type.ActionAdded: "ActionAdded", QEvent.Type.ActionRemoved: "ActionRemoved",
                QEvent.Type.ChildAdded: "ChildAdded", QEvent.Type.ChildRemoved: "ChildRemoved"}
CAUSE_LIMIT = 5                        # gemerkte Ursachen je Suchlauf (Mitschnitt)


def _description(act):
    """Tooltip einer Plugin-Aktion als reiner Text; leer, wenn er nur den Text wiederholt."""
    tip = plain_text(act.toolTip())
    return "" if tip == clean_text(act.text()) or act.toolTip() == act.text() else tip


def _plain_action(act):
    """Echte Aktion mit Text (kein Trenner, kein eingebettetes Widget)?"""
    return not act.isSeparator() and not isinstance(act, QWidgetAction) and bool(clean_text(act.text()))


def _own_action(act, known=()):
    """Aktion eines Plugins (nicht von QGIS selbst, kein Trenner, kein eingebettetes Widget)?"""
    if not _plain_action(act):
        return False
    name = act.objectName()
    return not name.startswith((QGIS_PREFIX, PROCESSING_PREFIX)) and name not in known


_SHIPPED = {}   # Modulpfad -> mit QGIS ausgeliefert?


def _shipped(key):
    """Plugin, das mit QGIS ausgeliefert wird (Verarbeitung, DB-Verwaltung …), oder der Ribbon selbst?"""
    if key == OWN_PACKAGE:
        return True
    path = getattr(sys.modules.get(key), "__file__", None)
    if not path:
        return False
    if path not in _SHIPPED:
        base = os.path.normcase(os.path.abspath(os.path.join(QgsApplication.pkgDataPath(), "python", "plugins")))
        try:
            _SHIPPED[path] = os.path.commonpath([os.path.normcase(os.path.abspath(path)), base]) == base
        except ValueError:   # anderes Laufwerk (Windows)
            _SHIPPED[path] = False
    return _SHIPPED[path]


def from_python(obj):
    """In Python erzeugt (Plugin), nicht von QGIS selbst? Tests ersetzen das für ihr Nachbau-QGIS."""
    try:
        return sip.ispycreated(obj)
    except (TypeError, RuntimeError):
        return False


def submenus(menu):
    """Alle Untermenüs von ``menu`` (über ``actions()`` und ``menu()``, zyklensicher)."""
    out, todo, seen = [], [menu], {id(menu)}
    while todo:
        for act in todo.pop().actions():
            sub = act.menu()
            if sub is not None and id(sub) not in seen:
                seen.add(id(sub))
                out.append(sub)
                todo.append(sub)
    return out


_PLUGIN_NAMES = {}   # Paketname -> Name aus metadata.txt, wie er zuletzt gelesen werden konnte


def _plugin_name(key, utils):
    """Name des Plugins aus seiner metadata.txt.

    Gelingt das Lesen einmal nicht (QGIS baut seinen Metadaten-Zwischenspeicher gerade neu auf),
    gilt der zuletzt gelesene Name: Ein wechselnder Name machte die Gruppe der Plugin-Aktionen
    unbeständig und baute den Ribbon jedes Mal neu auf.
    """
    try:
        name = utils.pluginMetadata(key, "name") or ""
    except Exception:
        name = ""
    if name and name != "__error__":
        _PLUGIN_NAMES[key] = name
        return name
    return _PLUGIN_NAMES.get(key, key)


_SCALARS = (str, bytes, int, float, bool, type(None))


def _walk_owner(value, package, depth, seen, out):
    """QActions in ``value`` (Attribute, Listen, Dicts, Objekte aus ``package``) bis ``OWNER_DEPTH``."""
    # isinstance statt hasattr: hasattr auf ein Widget, das C++ schon gelöscht hat
    # (z. B. eine Combobox eines Plugins), wirft RuntimeError.
    if isinstance(value, QAction):
        if alive(value):
            out.append((value, depth))
        return
    if depth >= OWNER_DEPTH or isinstance(value, _SCALARS) or id(value) in seen:
        return
    if isinstance(value, (list, tuple, set, frozenset)):
        values = list(value)
    elif isinstance(value, dict):
        values = list(value.values())
    else:
        module = getattr(type(value), "__module__", None) or ""
        if depth and module != package and not module.startswith(package + "."):
            return
        try:
            values = list(vars(value).values())
        except TypeError:
            return
    seen.add(id(value))
    for v in values:
        _walk_owner(v, package, depth + 1, seen, out)


def _owners():
    """id(QAction) -> (Name des Plugins, ausgeliefert oder Ribbon?) für alle geladenen Plugins.

    Sucht in den Attributen des Plugin-Objekts bis Tiefe 3: durch Listen, Dicts und
    Objekte aus dem Paket des Plugins (``self.steuerung.aktionen``). Besitzer ist das Plugin, das
    die Aktion am flachsten hält (``self.action`` vor einer Liste aller Aktionen in einem anderen
    Plugin), bei gleicher Tiefe das zuerst geladene.
    """
    try:
        from qgis import utils
    except ImportError:
        return {}
    out, depths = {}, {}
    for key, obj in list(utils.plugins.items()):
        found = []
        _walk_owner(obj, key.split(".")[0], 0, set(), found)
        if not found:
            continue
        name, shipped = _plugin_name(key, utils), _shipped(key)
        for act, depth in found:
            if depth < depths.get(id(act), OWNER_DEPTH + 1):
                depths[id(act)] = depth
                out[id(act)] = (name, shipped)
    return out


def uses_default_icon(alg_id):
    """True, wenn das Werkzeug kein eigenes Icon hat (zeigt das Standardsymbol von QGIS).

    Eigenes Icon = die Python-Klasse überschreibt ``icon()`` oder ``svgIconPath()``
    (Suche in der MRO bis ``QgsProcessingAlgorithm``). Skripte mit ``@alg`` laufen
    über ``AlgWrapper``, das ``icon()`` immer überschreibt; eigenes Icon nur, wenn
    ``@alg(icon=…)`` ein anderes als das Skriptsymbol von QGIS setzt.
    """
    alg = QgsApplication.processingRegistry().algorithmById(alg_id)
    if alg is None:
        return False
    for cls in type(alg).__mro__:
        if cls is QgsProcessingAlgorithm:
            return True
        if "icon" in cls.__dict__ or "svgIconPath" in cls.__dict__:
            if cls.__name__ == "AlgWrapper" and cls.__module__.endswith("processing.algfactory"):
                return getattr(alg, "_icon", None) in (None, "", QgsApplication.iconPath("processingScript.svg"))
            return False
    return True


def _dock_of(act):
    """Panel, dessen Sichtbarkeits-Aktion (``toggleViewAction``) ``act`` ist, sonst None."""
    dock = act.parent()
    if isinstance(dock, QDockWidget) and dock.toggleViewAction() is act:
        return dock
    return None


def _act_name(act):
    """objectName für den Schlüssel; Sichtbarkeits-Aktion eines Panels ohne Namen: der Name des Panels.

    QGIS schreibt beim Öffnen des Kontextmenüs der Leisten den Text dieser Aktionen um
    (Präfix „Panel“); ein Schlüssel aus dem Text verschwände danach.
    """
    name = act.objectName()
    if not name:
        dock = _dock_of(act)
        if dock is not None:
            name = dock.objectName()
    return name


def _act_text(act):
    """Beschriftung; Sichtbarkeits-Aktion eines Panels mit dem Präfix von QGIS (s. ``_act_name``): der Titel.

    Einen eigenen Text des Plugins („Show My Panel“) behält die Aktion, auch als Altschlüssel aus 1.8.
    """
    text = clean_text(act.text())
    dock = _dock_of(act)
    if dock is not None:
        title = clean_text(dock.windowTitle())
        if title and text != title and text.endswith(" " + title):
            return title
    return text


def _part_name(obj):
    """objectName eines Menüs bzw. einer Aktion für die Zählung je Ort (Untermenü: das Menü)."""
    if isinstance(obj, QAction) and obj.menu() is not None:
        return obj.menu().objectName()
    return _act_name(obj) if isinstance(obj, QAction) else obj.objectName()


def field_kind(widget):
    """Art eines eingebetteten Felds: ``layer_combo``, ``combo``, ``spin``, sonst None (``Leiste anzeigen``).

    Klassennamen aus dem Metaobjekt: von QGIS gebaute Widgets kommen in PyQt teils nur als Qt-Basisklasse an.
    """
    names = []
    meta = widget.metaObject()
    while meta is not None:
        names.append(meta.className())
        meta = meta.superClass()
    if "QgsMapLayerComboBox" in names:
        return "layer_combo"
    if isinstance(widget, QComboBox) and not widget.isEditable():
        return "combo"
    if isinstance(widget, (QSpinBox, QDoubleSpinBox)):
        return "spin"
    return None


def field_label(tb, act, widget):
    """Beschriftung eines Felds: Tooltip, Text einer Beschriftung direkt davor, sonst Titel der Leiste."""
    text = plain_text(widget.toolTip()) or widget.accessibleName()
    if text:
        return text.strip()
    actions = tb.actions()
    index = actions.index(act) if act in actions else -1
    if index > 0:
        before = tb.widgetForAction(actions[index - 1])
        if isinstance(before, QLabel) and clean_text(before.text()):
            return clean_text(before.text()).rstrip(": ")
    return clean_text(tb.windowTitle()) or type(widget).__name__


class BarAction(QAction):
    """Knopf „Leiste anzeigen“: zeigt eine ausgeblendete Plugin-Leiste kurz als Popup.

    Die Leiste wird nicht umgehängt: Sie wird für die Dauer des Popups ein eigenes Fenster
    (``Qt.WindowType.Popup``) und danach wieder Leiste des Hauptfensters. Das Hauptfenster behält
    ihren Platz in seiner Anordnung; mit den alten Fensterflags und der alten Sichtbarkeit steht sie
    wieder genau dort (Zustand des ``ToolbarManager`` unverändert). Nur wenn sie dabei ihren Bereich
    verloren hat, stellt ``restoreState`` den Stand vom Öffnen her. Ein Klick außerhalb schließt das
    Popup. Den Ort setzt der Ribbon (``menu_anchor.anchored``: unter dem Knopf), sonst der Mauszeiger.
    """

    def __init__(self, tb, parent):
        QAction.__init__(self, tr("Show toolbar"), parent)
        self.bar = tb
        icon = next((a.icon() for a in tb.actions() if not a.icon().isNull()), None)
        # Leiste nur mit Feldern: Plugin-Symbol von QGIS, sonst wirkt der Knopf wie eine Beschriftung
        self.setIcon(icon if icon is not None else QgsApplication.getThemeIcon("/propertyicons/plugin.svg"))
        self.setToolTip(tr("Show the toolbar “%s” with its fields") % (clean_text(tb.windowTitle()) or ""))
        self._saved = None
        self.triggered.connect(self.open)

    def is_open(self):
        return self._saved is not None

    def open(self, _checked=False, pos=None):
        tb = self.bar
        if self._saved is not None or not alive(tb):
            return False
        mw = tb.parentWidget()
        self._saved = (mw, mw.saveState(), tb.windowFlags(), tb.isHidden())
        tb.setWindowFlags(Qt.WindowType.Popup)
        tb.adjustSize()
        tb.move(pos if pos is not None else QCursor.pos() + QPoint(0, 8))
        tb.installEventFilter(self)
        tb.show()
        return True

    def eventFilter(self, obj, event):  # noqa: N802 (Qt)
        if obj is self.bar and event.type() == QEvent.Type.Hide and self._saved is not None:
            # Nach der Ereignisschleife zurück: im Hide-Ereignis die Fensterart zu ändern, stört Qt
            QTimer.singleShot(0, self.close)
        return False

    def close(self):
        """Leiste zurück an ihren Platz (auch beim Entladen mit offenem Popup)."""
        if self._saved is None:
            return
        mw, state, flags, hidden = self._saved
        self._saved = None
        tb = self.bar
        if not alive(tb) or not alive(mw):
            return
        tb.removeEventFilter(self)
        tb.hide()
        tb.setWindowFlags(flags)
        if mw.toolBarArea(tb) == Qt.ToolBarArea.NoToolBarArea:
            mw.restoreState(state)
        tb.setHidden(hidden)


class ButtonAction(QAction):
    """Stellvertreter für einen eingebetteten Button ohne Aktion (Plugin hängt nur an ``clicked``).

    Text, Tooltip und Icon stehen fest, wie der Button sie beim ersten Fund zeigte: Ändert ein
    Plugin den Text laufend (z. B. das gewählte Kartenthema), baute sonst jede Änderung den
    Ribbon neu. Aktiv und Häkchen folgen dem Button (``sync``, aus dem Ereignisfilter des
    Katalogs bei ``EnabledChange`` und nach jedem Klick). Auslösen klickt den Button.
    ``key_part`` ist der Teil des Schlüssels: objectName bzw. Klassenname des Buttons
    (stabil, auch wenn der Text wechselt), bei mehreren gleichen in einer Leiste mit ``#2`` usw.
    """

    def __init__(self, button, fallback, parent):
        label = clean_text(button.text()) or plain_text(button.toolTip()) or fallback
        QAction.__init__(self, button.icon(), label, parent)
        self.button = button
        self.base_key = button.objectName() or type(button).__name__
        self.key_part = self.base_key
        self.setToolTip(button.toolTip() or label)
        self.setCheckable(button.isCheckable())
        self.sync()
        self.triggered.connect(self._click)

    def sync(self):
        if not alive(self.button):
            self.setEnabled(False)
            return
        self.setEnabled(self.button.isEnabled())
        if self.button.isCheckable():
            self.setChecked(self.button.isChecked())

    def _click(self, _checked=False):
        if alive(self.button) and self.button.isEnabled():
            self.button.click()
        self.sync()


class ExtensionCatalog(QObject):
    changed = pyqtSignal()
    replaced = pyqtSignal(list)     # Schlüssel, deren Aktion ein Plugin durch eine gleichnamige ersetzt hat
    toolboxChanged = pyqtSignal()   # Werkzeuge neu oder weg (Suchindex); ohne Umbau des Ribbons

    def __init__(self, iface, sources, hub, exclude=None, known=(), parent=None):
        QObject.__init__(self, parent)
        self.iface = iface
        self.sources = sources
        self.hub = hub
        self.exclude = exclude          # eigene Leiste des Ribbons (objectName)
        self.known = frozenset(n for n in known if n)   # objectNames, die die Definition schon nutzt
        self.found = []                 # core.extensions.FoundAction
        self.toolbars = []              # Plugin-Leisten (zum Ausblenden)
        self.needed = set()             # Werkzeug-IDs, die der Ribbon zeigt
        self._actions = {}              # Schlüssel -> QAction (Untermenüs: ihre menuAction)
        self._owner_map = None          # id(QAction) -> (Plugin, ausgeliefert?), einmal je Suche
        self._owner_memo = {}           # id(QAction) -> (weakref, Plugin): einmal gefundener Besitzer bleibt
        self._bar_cache = None          # direkte Leisten des Hauptfensters während einer Suche
        self._stand_ins = {}            # id(Button) -> ButtonAction (eingebettete Buttons ohne Aktion)
        self._key_of = {}               # id(QAction) -> Schlüssel (Dropdown-Einträge, die schon vorkommen)
        self._fields = {}               # Schlüssel -> eingebettetes Feld (Combobox, Zahlenfeld)
        self._bar_buttons = {}                 # id(Leiste) -> BarAction (Knopf „Leiste anzeigen“)
        self._legacy = {}               # Schlüssel aus Texten (bis 1.8) -> heutiger Schlüssel
        self._buttons = []              # eingebettete Buttons (beobachtet: Einträge ihres Dropdowns)
        self._signature = None          # (Struktur, Schlüssel -> id der Aktion)
        self._swapped = []              # Schlüssel mit ersetzter Aktion seit dem letzten ``replaced``
        self._needed_state = None
        self.last_diff = None           # was der letzte Suchlauf mit Änderung geändert hat (Mitschnitt)
        self.diff_texts = False         # Texte im Diff mitschreiben (Mitschnitt ohne Anonymisierung)
        self.last_causes = []           # Ereignisse vor dem letzten Suchlauf mit Änderung (Mitschnitt)
        self._causes = None             # None: nicht mitschreiben (``track_causes``)
        self._bar_names = []
        self._watched = []
        self._providers = set()
        self._tools = None              # alle Werkzeuge (Suche), bis sich der Werkzeugkasten ändert
        self._started = False
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(DEBOUNCE_MS)
        self._timer.timeout.connect(self._rescan)

    # Suchen
    def _owners(self):
        if self._owner_map is None:
            self._owner_map = _owners()
        return self._owner_map

    def _owner(self, act):
        """Name des Plugins, dem ``act`` gehört, oder None.

        Ein einmal gefundener Besitzer bleibt, solange es dieselbe Aktion gibt. Die Suche in den
        Attributen der Plugins ist eine Momentaufnahme; sähe sie die Aktion einmal nicht (Plugin
        ersetzt gerade ein Attribut, Metadaten nicht lesbar), wechselte die Gruppe, und das
        baute den Ribbon neu auf. Die Gruppe gehört zur Struktur, flüchtige Werte nicht.
        """
        hit = self._owners().get(id(act))
        name = hit[0] if hit is not None else None
        memo = self._owner_memo.get(id(act))
        if memo is not None and memo[0]() is act:
            return memo[1]
        if name is not None:
            try:
                self._owner_memo[id(act)] = (weakref.ref(act), name)
            except TypeError:
                pass
        return name

    def owner(self, act):
        """Name des Plugins einer Aktion (Kürzeltabelle der Einstellungen) oder None."""
        try:
            return self._owner(act)
        except RuntimeError:
            return None

    def _prune_owner_memo(self):
        for i, (ref, _name) in list(self._owner_memo.items()):
            if ref() is None or not alive(ref()):
                del self._owner_memo[i]

    def _foreign(self, act):
        """In Python erzeugt und keinem ausgelieferten Plugin, nicht dem Ribbon: Aktion eines Plugins."""
        if act.objectName().startswith(OWN_PREFIX) or not from_python(act):
            return False
        hit = self._owners().get(id(act))
        return hit is None or not hit[1]

    def _own(self, act):
        if not _plain_action(act):
            return False
        name = act.objectName()
        if name in self.known or name.startswith((PROCESSING_PREFIX, OWN_PREFIX)):
            return False
        if not name.startswith(QGIS_PREFIX):
            return True
        # Plugins melden Aktionen beim Tastenkürzel-Manager oft mit einem Namen wie von QGIS an
        # (mActionLayoutPanel); maßgeblich ist dann, wer die Aktion erzeugt hat
        return self._foreign(act)

    def _claim(self, k, act, legacy=None):
        """Schlüssel ``k`` für ``act`` belegen; vergeben -> ``k#2`` … -> belegter Schlüssel.

        ``legacy``: Schlüssel, wie ihn 1.8 aus den Texten gebildet hätte (gleiche Zählung ``#2``),
        für das Umschreiben gespeicherter Anordnungen (``aliases``).
        """
        k = ext.unique_key(k, self._actions)
        self._actions[k] = act
        self._key_of[id(act)] = k
        self._legacy[ext.unique_key(legacy or k, self._legacy)] = k
        return k

    def keys(self):
        """Heutige Schlüssel aller gefundenen Aktionen und Dropdowns."""
        return set(self._actions)

    def aliases(self):
        """Alte Schlüssel (aus Texten) -> heutige, nur wo sie sich unterscheiden."""
        return ext.key_aliases(self._legacy, self._actions)

    def _bar_menus(self):
        out = []
        for act in self.iface.mainWindow().menuBar().actions():
            menu = act.menu()
            if menu is not None and menu not in out:
                out.append(menu)
        return out

    def _menus(self):
        # Über die Menüleiste: QGIS hängt Raster, Vektor … erst ein, wenn ein Plugin dort etwas ablegt
        menus = {}
        for menu in self._bar_menus():
            if menu.objectName() in self.sources.menus:
                menus.setdefault(menu.objectName(), menu)
        return [menus[n] for n in self.sources.menus if n in menus]

    def _plugin_main_menu(self, menu):
        name = menu.objectName()
        return (name not in self.sources.menus and name not in self.sources.skip_menus
                and not name.startswith(OWN_PREFIX) and from_python(menu))

    def _main_menus(self):
        """Eigene Hauptmenüs von Plugins in der Menüleiste (in Python erzeugt, nicht ausgenommen)."""
        return [m for m in self._bar_menus() if self._plugin_main_menu(m)]

    def _main_bars(self):
        """Direkte Leisten des Hauptfensters; während einer Suche nur einmal gesucht (findChildren ~1,5 ms)."""
        if self._bar_cache is not None:
            return self._bar_cache
        return self.iface.mainWindow().findChildren(QToolBar, options=Qt.FindChildOption.FindDirectChildrenOnly)

    def _bars(self):
        out = []
        for tb in self._main_bars():
            name = tb.objectName()
            if self.exclude and name == self.exclude:
                continue
            if name in self.sources.toolbars or self.sources.plugin_toolbar(name):
                out.append(tb)
        return out

    def _collect_menu(self, menu, top, path, group, found, seen, everything=False, parent=None, old=None):
        """Einträge von ``menu`` -> Schlüssel der Einträge dieser Ebene (für das umgebende Dropdown).

        ``top``: Teile der Schlüsselwurzel; ``group``: Gruppe (None: oberste Ebene eines
        Plugin-Menüs, dort ist jedes Untermenü ein Plugin); ``everything``: jede Aktion zählt
        (Plugin-Hauptmenü); ``parent``: Schlüssel des umgebenden Dropdowns; ``old``: ``path`` aus
        den Titeln (Schlüssel bis 1.8), ``path`` selbst nimmt den objectName, wo er eindeutig ist.
        """
        old = path if old is None else old
        keys = []
        actions = menu.actions()
        names = ext.name_counts(_part_name(a) for a in actions)
        for act in actions:
            sub = act.menu()
            if sub is not None:
                title = clean_text(sub.title())
                if not title:
                    continue
                part = ext.stable_part(sub.objectName(), title, names)
                if group is None:
                    self._collect_menu(sub, top, path + (part,), title, found, seen, everything,
                                       old=old + (title,))
                else:
                    keys.extend(self._collect_submenu(sub, act, top, path + (part,), group, found, seen,
                                                      everything, parent, old + (title,)))
                continue
            if id(act) in seen:
                continue
            if not (_plain_action(act) and act.objectName() not in self.known if everything else self._own(act)):
                continue
            text = _act_text(act)
            seen.add(id(act))
            k = self._claim(ext.key(*(top + path + (ext.stable_part(_act_name(act), text, names),))), act,
                            ext.key(*(top + old + (text,))))
            keys.append(k)
            # Eintrag direkt im Plugin-Menü (ohne Untermenü, z. B. DB-Verwaltung): eigene Gruppe
            found.append(ext.FoundAction(key=k, label=text, group=group or text,
                                         description=_description(act), parent=parent))
        return keys

    def _collect_submenu(self, sub, act, top, path, group, found, seen, everything, parent, old):
        """Untermenü in der Gruppe eines Plugins: ab zwei Einträgen ein Dropdown, sonst der Eintrag selbst."""
        mk = ext.unique_key(ext.key(*(top + path)), self._actions)
        self._actions[mk] = act          # Platz halten, damit Einträge den Schlüssel nicht belegen
        lk = ext.unique_key(ext.key(*(top + old)), self._legacy)
        self._legacy[lk] = mk
        inner = []
        keys = self._collect_menu(sub, top, path, group, inner, seen, everything, mk, old)
        if len(keys) < 2:
            del self._actions[mk]
            del self._legacy[lk]
            # Ein Eintrag: kein Dropdown, der Eintrag rückt eine Ebene hoch
            found.extend(dataclasses.replace(f, parent=parent) if f.key in keys else f for f in inner)
            return keys
        self._key_of[id(act)] = mk
        found.append(ext.FoundAction(key=mk, label=clean_text(sub.title()), group=group, items=tuple(keys),
                                     parent=parent, menu=True))
        found.extend(inner)
        return [mk]

    def _collect_bar(self, tb, found, seen):
        name = tb.objectName() or clean_text(tb.windowTitle())
        collecting = tb.objectName() in self.sources.toolbars
        parts = {}
        actions = tb.actions()
        names = ext.name_counts(_part_name(a) for a in actions)
        widget_names = ext.name_counts(w.objectName() for w in map(tb.widgetForAction, actions) if w is not None)
        other_fields = False
        for act in actions:
            if act.isSeparator() or id(act) in seen:
                continue
            if isinstance(act, QWidgetAction) and not isinstance(tb.widgetForAction(act), (QToolButton, QLabel)):
                seen.add(id(act))
                other_fields |= not self._add_field(tb, name, collecting, act, found, parts, widget_names)
                continue
            obj = act.objectName()
            if obj.startswith(PROCESSING_BUTTON):
                seen.add(id(act))
                alg = obj[len(PROCESSING_BUTTON):]
                found.append(ext.FoundAction(key=ext.key("toolbar", name, alg), label=clean_text(act.text()) or alg,
                                             group=clean_text(tb.windowTitle()) or tr("Tools"), algorithm=alg))
                continue
            seen.add(id(act))
            if isinstance(act, QWidgetAction):
                main, extra = self._embedded_button(tb, act)
                if isinstance(main, ButtonAction):
                    # Schlüssel aus dem Button; gleiche Buttons einer Leiste durchzählen
                    n = parts.get(main.base_key, 0) + 1
                    parts[main.base_key] = n
                    main.key_part = main.base_key if n == 1 else "%s#%d" % (main.base_key, n)
            else:
                main = act
                extra = act.menu().actions() if act.menu() is not None else []
            if main is None:
                # Button ohne Hauptaktion: die Einträge seines Dropdowns als einzelne Buttons
                sub_names = ext.name_counts(_part_name(a) for a in extra)
                for sub in extra:
                    self._add_bar_action(tb, name, collecting, sub, [], found, seen, sub_names)
                continue
            self._add_bar_action(tb, name, collecting, main, extra, found, seen, names)
        if other_fields:
            self._add_bar_button(tb, name, collecting, found)

    def _group_of(self, tb, name, collecting, act=None):
        if collecting:
            return (self._owner(act) if act is not None else None) or ext.OTHER_GROUP
        return clean_text(tb.windowTitle()) or name or ext.OTHER_GROUP

    def _add_field(self, tb, name, collecting, act, found, parts, names):
        """Eingebettetes Feld als Spiegel-Befehl. -> False, wenn es sich nicht spiegeln lässt."""
        widget = tb.widgetForAction(act)
        if widget is None or not from_python(widget):
            return True             # kein Feld eines Plugins (QGIS selbst): weder Spiegel noch Popup
        kind = field_kind(widget)
        if kind is None:
            return False
        part = ext.stable_part(widget.objectName(), "", names)
        if not part:
            base = type(widget).__name__
            n = parts.get(base, 0) + 1
            parts[base] = n
            part = base if n == 1 else "%s#%d" % (base, n)
        k = ext.unique_key(ext.key("toolbar", name, part), self._actions)
        self._actions[k] = act
        self._key_of[id(act)] = k
        self._legacy[k] = k
        self._fields[k] = widget
        found.append(ext.FoundAction(key=k, label=field_label(tb, act, widget),
                                     group=self._group_of(tb, name, collecting, act),
                                     description=plain_text(widget.toolTip()), field=kind))
        return True

    def _add_bar_button(self, tb, name, collecting, found):
        ba = self._bar_buttons.get(id(tb))
        if ba is None or ba.bar is not tb or not alive(ba):
            ba = BarAction(tb, self)
            self._bar_buttons[id(tb)] = ba
        k = self._claim(ext.key("toolbar", name, ext.BAR_PART), ba)
        found.append(ext.FoundAction(key=k, label=ba.text(), group=self._group_of(tb, name, collecting),
                                     description=ba.toolTip(), field=ext.BAR))

    def field(self, key):
        """Eingebettetes Feld zu ``key`` (lebend) oder None."""
        widget = self._fields.get(key)
        return widget if alive(widget) else None

    def _embedded_button(self, tb, act):
        """Eingebetteter Button: (Hauptaktion oder None, Einträge des Dropdowns); sonst (None, [])."""
        widget = tb.widgetForAction(act)
        if not isinstance(widget, QToolButton):
            return None, []
        self._buttons.append(widget)
        main = widget.defaultAction()
        menu = widget.menu()
        extra = menu.actions() if menu is not None else widget.actions()
        extra = [a for a in extra if a is not main]
        if main is None and not extra:
            # Nur ``clicked`` (z. B. Auswahl des Kartenthemas): Stellvertreter-Aktion
            main = self._stand_in(tb, widget)
        return main, extra

    def _stand_in(self, tb, widget):
        sa = self._stand_ins.get(id(widget))
        if sa is None or sa.button is not widget or not alive(sa):
            sa = ButtonAction(widget, clean_text(tb.windowTitle()), self)
            self._stand_ins[id(widget)] = sa
        sa.sync()
        return sa

    def _add_bar_action(self, tb, name, collecting, act, extra, found, seen, names):
        if id(act) in self._key_of or not self._own(act):
            return
        group = self._group_of(tb, name, collecting, act)
        text = _act_text(act)
        seen.add(id(act))
        if isinstance(act, ButtonAction):
            k = self._claim(ext.key("toolbar", name, act.key_part), act)
        else:
            k = self._claim(ext.key("toolbar", name, ext.stable_part(_act_name(act), text, names)), act,
                            ext.key("toolbar", name, text))
        main_part = ext.unescape(k.rsplit("/", 1)[-1])
        items, subs = [], []
        sub_names = ext.name_counts(_part_name(a) for a in extra)
        for sub in extra:
            if sub.menu() is not None or not self._own(sub):
                continue
            if id(sub) in self._key_of:          # kommt schon anderswo vor (Menü)
                items.append(self._key_of[id(sub)])
                continue
            sub_text = clean_text(sub.text())
            seen.add(id(sub))
            part = ext.stable_part(sub.objectName(), sub_text, sub_names)
            sk = self._claim(ext.key("toolbar", name, main_part, part),
                             sub, ext.key("toolbar", name, text, sub_text))
            items.append(sk)
            subs.append(ext.FoundAction(key=sk, label=sub_text, group=group, parent=k,
                                        description=tr("In the menu of “%s”") % text))
        found.append(ext.FoundAction(key=k, label=text, group=group, items=tuple(items),
                                     description=_description(act)))
        found.extend(subs)

    def _qgis_places(self):
        """Menüs der Menüleiste außer den Plugin-Menüs und die Leisten von QGIS.

        Manche Plugins legen ihre Aktion dorthin statt ins Plugin-Menü, z. B. unter
        Layer › Layer hinzufügen und in die Leiste Layer verwalten.
        """
        menus = [m for m in self._bar_menus() if m.objectName() not in self.sources.menus
                 and m.objectName() not in self.sources.skip_menus and not self._plugin_main_menu(m)]
        bars = [tb for tb in self._main_bars() if tb.objectName() in self.sources.qgis_toolbars]
        return menus, bars

    def _collect_qgis_places(self, found, seen):
        """Aktionen von Plugins in Menüs und Leisten von QGIS. Menü vor Leiste.

        Zählt, was in Python erzeugt wurde und keinem ausgelieferten Plugin und nicht dem
        Ribbon gehört (``_foreign``); ``sip.ispycreated`` kostet je Aktion fast nichts.
        """
        menus, bars = self._qgis_places()
        # Jedes Menü einmal ablaufen (actions() kostet), Untermenüs dabei einsammeln
        todo, known_menus = list(menus), {id(m) for m in menus}
        while todo:
            menu = todo.pop(0)
            place = None
            actions = menu.actions()
            names = ext.name_counts(_part_name(a) for a in actions)
            for act in actions:
                sub = act.menu()
                if sub is not None:
                    if id(sub) not in known_menus:
                        known_menus.add(id(sub))
                        todo.append(sub)
                    continue
                if id(act) in seen or not from_python(act):
                    continue
                if place is None:
                    title = clean_text(menu.title())
                    # objectName des Menüs (sprachunabhängig), sonst sein Titel
                    place = (menu.objectName() or title,)
                self._add_owned(act, place, title, found, seen, names)
        for tb in bars:
            actions = tb.actions()
            names = ext.name_counts(_part_name(a) for a in actions)
            for act in actions:
                if id(act) not in seen and from_python(act):
                    self._add_owned(act, ("toolbar", tb.objectName()), clean_text(tb.windowTitle()), found, seen,
                                    names)

    def _add_owned(self, act, place, title, found, seen, names):
        if not _plain_action(act):
            return
        name = act.objectName()
        if name in self.known or name.startswith(PROCESSING_PREFIX) or not self._foreign(act):
            return
        text = _act_text(act)
        seen.add(id(act))
        k = self._claim(ext.key(*(place + (ext.stable_part(_act_name(act), text, names),))), act,
                        ext.key(*(place + (text,))))
        found.append(ext.FoundAction(key=k, label=text, group=self._owner(act) or title or ext.OTHER_GROUP,
                                     description=_description(act)))

    def _drop_stand_ins(self):
        """Stellvertreter für Buttons, die es nicht mehr gibt, abbauen."""
        used = {id(a) for a in self._actions.values()}
        for wid, sa in list(self._stand_ins.items()):
            if id(sa) not in used:
                del self._stand_ins[wid]
                if alive(sa):
                    lifetime.dispose(sa)
        for bid, ba in list(self._bar_buttons.items()):
            if id(ba) not in used:
                del self._bar_buttons[bid]
                if alive(ba):
                    ba.close()
                    lifetime.dispose(ba)

    def close_bars(self):
        """Offene Popups „Leiste anzeigen“ schließen (Entladen, Neuaufbau)."""
        for ba in self._bar_buttons.values():
            if alive(ba):
                ba.close()

    def scan(self):
        """Plugin-Aktionen und Plugin-Leisten neu suchen. -> True, wenn sich etwas geändert hat."""
        found, seen = [], set()
        self._actions = {}
        self._key_of = {}
        self._legacy = {}
        self._fields = {}
        self._buttons = []
        self._owner_map = None   # Zuordnung Aktion -> Plugin, nur bei Bedarf
        self._bar_cache = None
        self._bar_cache = self._main_bars()
        for menu in self._menus():
            self._collect_menu(menu, (menu.objectName(),), (), None, found, seen)
        for menu in self._main_menus():
            title = clean_text(menu.title())
            if title:
                self._collect_menu(menu, ("menubar", menu.objectName() or title), (), title, found, seen,
                                   everything=True)
        bars = self._bars()
        for tb in bars:
            self._collect_bar(tb, found, seen)
        self._collect_qgis_places(found, seen)
        self._owner_map = None
        self._bar_cache = None
        self._prune_owner_memo()
        self._drop_stand_ins()
        self.found = found
        self.toolbars = bars
        # Struktur (Schlüssel, Texte, Gruppen, Leisten) getrennt von der Identität der Aktionen:
        # Füllt ein Plugin sein Menü bei jedem Öffnen neu, ändert sich nur die Identität. Dann
        # kein Neuaufbau, nur ``replaced`` (der Auflöser verwirft die gemerkten Ergebnisse)
        structure = (tuple(found), tuple(id(tb) for tb in bars))
        identity = {k: id(a) for k, a in self._actions.items()}
        old = self._signature
        self._signature = (structure, identity)
        old_names, self._bar_names = self._bar_names, [tb.objectName() or clean_text(tb.windowTitle()) for tb in bars]
        if old is None:
            self.last_diff = None
            return True
        if old[0] != structure:
            self.last_diff = self._diff(old[0], structure, old_names)
            return True
        swapped = [k for k, i in identity.items() if old[1].get(k) != i]
        if swapped:
            self._swapped.extend(k for k in swapped if k not in self._swapped)
        return False

    def _diff(self, old, new, old_names):
        """Strukturdiff zwischen zwei Suchläufen; Leisten mit Namen statt Kennung (neu angelegt: ``same``)."""
        diff = ext.structure_diff(old[0], new[0], old[1], new[1], texts=self.diff_texts)
        if diff.pop("bars", False):
            names = self._bar_names
            diff["bars"] = {"added": [n for n in names if n not in old_names],
                            "removed": [n for n in old_names if n not in names]}
            if not diff["bars"]["added"] and not diff["bars"]["removed"]:
                diff["bars"] = "same names, new objects"
        return diff

    def action(self, action_key):
        act = self._actions.get(action_key)
        if act is not None and not alive(act):
            # Plugin entladen oder neu geladen: gleich benannte neue Aktion suchen. Die
            # Signatur bleibt die alte, damit der geplante Durchlauf den Unterschied meldet
            # (Umbau oder nur ``replaced``).
            sig, swapped = self._signature, list(self._swapped)
            self.scan()
            self._signature, self._swapped = sig, swapped
            self.schedule()
            act = self._actions.get(action_key)
        return act if alive(act) else None

    # Werkzeugkasten
    @staticmethod
    def _algorithm(alg, names=None):
        """``names``: Anbieter-ID -> Name (spart je Werkzeug drei Aufrufe, Suchindex mit allen Werkzeugen)."""
        aid = alg.id()
        pid = aid.split(":", 1)[0]
        if names is not None and pid in names:
            label = names[pid]
        else:
            provider = alg.provider()
            pid, label = (provider.id(), provider.name()) if provider is not None else ("", "")
        return ext.Algorithm(id=aid, label=alg.displayName(), provider=pid, provider_label=label,
                             group=alg.group() or "", description=plain_text(alg.shortDescription()),
                             keywords=" ".join(list(alg.tags()) + [alg.name()]))

    def algorithms(self, ids=None):
        """Werkzeuge als ``core.extensions.Algorithm``; ``ids`` (Befehls-IDs) schränkt ein."""
        reg = QgsApplication.processingRegistry()
        if ids is None:
            if self._tools is None or not self._started:
                names = {p.id(): p.name() for p in reg.providers()}
                self._tools = [self._algorithm(a, names) for a in reg.algorithms()]
            return list(self._tools)
        out = []
        for cid in sorted(ids):
            if not ext.is_toolbox(cid):
                continue
            alg = reg.algorithmById(cid[len(ext.TOOLBOX_PREFIX):])
            if alg is not None:
                out.append(self._algorithm(alg))
        return out

    def _needed_available(self):
        reg = QgsApplication.processingRegistry()
        return frozenset(cid for cid in self.needed
                         if reg.algorithmById(cid[len(ext.TOOLBOX_PREFIX):]) is not None)

    def icon(self, command):
        """QGIS-Icon eines Laufzeitbefehls (Rückfall, wo das eigene Icon-Set kein Motiv hat)."""
        if ext.is_plugin(command.id):
            act = self.action(command.source.get("key"))
            return act.icon() if act is not None else QIcon()
        if ext.is_toolbox(command.id):
            alg = QgsApplication.processingRegistry().algorithmById(command.source.get("algorithm"))
            return alg.icon() if alg is not None else QIcon()
        return QIcon()

    # Beobachten
    def start(self):
        if self._started:
            return
        self._started = True
        self._needed_state = self._needed_available()
        self._watch()
        reg = QgsApplication.processingRegistry()
        self.hub.connect(reg, "providerAdded", self._provider_added)
        self.hub.connect(reg, "providerRemoved", self._toolbox_changed)
        for provider in reg.providers():
            self._connect_provider(provider)

    def _connect_provider(self, provider):
        if provider is None or provider.id() in self._providers:
            return
        self._providers.add(provider.id())
        self.hub.connect(provider, "algorithmsLoaded", self._toolbox_changed)

    def _provider_added(self, pid):
        self._connect_provider(QgsApplication.processingRegistry().providerById(pid))
        self._toolbox_changed()

    def _toolbox_changed(self, *_args):
        self._tools = None
        self.toolboxChanged.emit()
        self.schedule()

    def _watch(self):
        self._unwatch()
        mw = self.iface.mainWindow()
        objs = [mw, mw.menuBar()]
        # Plugin-Menüs, Plugin-Hauptmenüs und Menüs von QGIS (Plugins legen auch dort etwas ab)
        menus, bars = self._qgis_places()
        for menu in self._menus() + self._main_menus() + menus:
            objs.append(menu)
            objs.extend(submenus(menu))
        objs.extend(self.toolbars)
        objs.extend(self._buttons)
        objs.extend(bars)
        for obj in objs:
            obj.installEventFilter(self)
            self._watched.append(obj)

    def _unwatch(self):
        while self._watched:
            obj = self._watched.pop()
            try:
                obj.removeEventFilter(self)
            except RuntimeError:
                pass

    def stop(self):
        self._timer.stop()
        self.close_bars()
        self._unwatch()
        self._providers.clear()
        self._tools = None
        self._started = False

    def eventFilter(self, obj, event):  # noqa: N802 (Qt)
        t = event.type()
        if t in _ACTION_EVENTS:
            self._note_cause(t, obj)
            self.schedule()
        elif t == QEvent.Type.EnabledChange:
            sa = self._stand_ins.get(id(obj))
            if sa is not None and sa.button is obj:
                sa.sync()
        elif t in _CHILD_EVENTS and obj is self.iface.mainWindow():
            child = event.child()
            if child is not None and child.isWidgetType():
                self._note_cause(t, child)
                self.schedule()
        return False

    def _note_cause(self, kind, obj):
        """Erste Ursache seit dem letzten Suchlauf merken (Mitschnitt; nur Klasse und objectName)."""
        if self._causes is not None and len(self._causes) < CAUSE_LIMIT:
            try:
                name = "%s %s#%s" % (_EVENT_NAMES.get(kind, str(kind)), obj.metaObject().className(),
                                     obj.objectName())
            except RuntimeError:
                return
            if name not in self._causes:
                self._causes.append(name)

    def track_causes(self, on=True):
        """Ursachen der Suchläufe mitschreiben (nur während eines Mitschnitts)."""
        self._causes = [] if on else None

    def schedule(self, *_args):
        if self._started:
            self._timer.start()

    def _rescan(self):
        causes, self._causes = self._causes, ([] if self._causes is not None else None)
        changed = self.scan()
        if changed:
            self.last_causes = causes or []
        needed = self._needed_available()
        if needed != self._needed_state:
            self._needed_state = needed
            if not changed:
                self.last_diff = {"tools": True}
                self.last_causes = causes or []
            changed = True
        self._watch()
        swapped, self._swapped = self._swapped, []
        if changed:
            self.changed.emit()
        elif swapped:
            self.replaced.emit(swapped)


class DesignerCatalog(ExtensionCatalog):
    """Aktionen, die Plugins in die Leisten eines Layout-Fensters legen."""

    def __init__(self, iface, window, bars, hub, known=(), parent=None):
        ExtensionCatalog.__init__(self, iface, ExtensionSources(toolbars=tuple(bars)), hub, known=known, parent=parent)
        self.window = window

    def _own(self, act):
        # Rückgängig und Wiederholen haben keinen Namen und liegen auch in der Leiste
        return _own_action(act, self.known) and not core_item_tool(act) and act not in edit_actions(self.window)

    def _menus(self):
        return []

    def _main_menus(self):
        return []

    def _qgis_places(self):
        return [], []

    def _bars(self):
        return [tb for tb in self.window.findChildren(QToolBar, options=Qt.FindChildOption.FindDirectChildrenOnly)
                if tb.objectName() in self.sources.toolbars]

    def start(self):
        if not self._started:
            self._started = True
            self._needed_state = frozenset()
            self._watch()

    def _watch(self):
        self._unwatch()
        for obj in self.toolbars + self._buttons:
            obj.installEventFilter(self)
            self._watched.append(obj)
