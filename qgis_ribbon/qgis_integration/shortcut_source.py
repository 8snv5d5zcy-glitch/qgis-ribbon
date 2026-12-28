"""Tastenkürzel live aus der Kürzelverwaltung von QGIS lesen (und zurückschreiben).

QGIS hält alle Kürzel in ``QgsShortcutsManager``: das Hauptfenster in ``QgsGui.shortcutsManager()``
(Einstellungen unter ``shortcuts/``), jedes Layout-Fenster in einem eigenen Manager als Kind des
Fensters (``LayoutDesigner/shortcuts/``, gilt für alle Layout-Fenster). Der Ribbon kopiert nichts:
``entries`` liest bei jedem Aufruf neu, ``assign`` schreibt über ``setObjectKeySequence`` (wie der
QGIS-Dialog). Damit gibt es nur eine Wahrheit.

``RibbonPlaces`` ordnet Aktionen und Befehle ihrem Ort im Ribbon zu („Bearbeiten › Auswahl“).

Befehle des Ribbons ohne Aktion in der Kürzelverwaltung (Verarbeitungswerkzeuge, eigene Befehle, Aktionen
von Plugins, die sich nicht anmelden) erscheinen als *neue* Einträge (``new_entries``) unter dem Schlüssel,
den ihr Stellvertreter (``command_shortcuts``) bekäme. Ein Kürzel für sie schreibt ``assign_new`` direkt in
die Einstellung; nach dem Neuaufbau meldet der Stellvertreter sich an und QGIS liest es dort.
"""

from qgis.core import QgsSettings
from qgis.gui import QgsGui, QgsShortcutsManager
from qgis.PyQt.QtGui import QKeySequence
from qgis.PyQt.QtWidgets import QAction, QShortcut

from ..core import search as search_core
from ..core import shortcut_table as st
from .action_resolver import display_text
from .command_shortcuts import OBJECT_PREFIX, can_have_shortcut
from .extensions import from_python
from ..kit import log
from ..kit.signals import alive

PORTABLE = QKeySequence.SequenceFormat.PortableText
GEOREF_PREFIX = "georef_"     # Befehle des Georeferenzierens: Kontext ``georef``


def main_manager():
    return QgsGui.shortcutsManager()


def layout_manager(window):
    """Kürzelverwaltung eines Layout-Fensters (Kind des Fensters) oder None."""
    if window is None or not alive(window):
        return None
    return window.findChild(QgsShortcutsManager)


def portable(sequence):
    return sequence.toString(PORTABLE) if sequence is not None else ""


def current_sequence(obj):
    if isinstance(obj, QAction):
        return portable(obj.shortcut())
    if isinstance(obj, QShortcut):
        return portable(obj.key())
    return ""


def label_of(obj):
    if isinstance(obj, QAction):
        text = display_text(obj.text()) or display_text(obj.toolTip())
    else:
        text = display_text(obj.whatsThis())
    return text or obj.objectName()


class RibbonPlaces(object):
    """Ort im Ribbon je QGIS-Aktion (über den Auflöser) und je Befehls-ID."""

    def __init__(self, ribbon=None, resolver=None):
        self.by_action = {}     # id(QAction) -> (Ort, Befehls-ID)
        self.by_command = {}    # Befehls-ID -> Ort
        self.triggerable = {}   # Befehls-ID -> (Befehl, id der Aktion oder None): Kandidaten für Stellvertreter
        if ribbon is None:
            return
        for entry in search_core.ribbon_entries(ribbon):
            cmd = entry.ref[0]
            self.by_command.setdefault(cmd.id, entry.path)
            if resolver is None:
                continue
            try:
                res = resolver.resolve(cmd)
            except Exception as exc:  # Auflösen darf die Tabelle nie verhindern
                log.info_later("shortcut table, %s: %s" % (cmd.id, exc))
                continue
            act = res.action
            if act is not None and alive(act):
                self.by_action.setdefault(id(act), (entry.path, cmd.id))
            if can_have_shortcut(cmd) and res.available and (act is not None or res.callback is not None):
                self.triggerable.setdefault(cmd.id, (cmd, id(act) if act is not None else None))

    def of(self, obj):
        name = obj.objectName()
        if name.startswith(OBJECT_PREFIX):
            cid = name[len(OBJECT_PREFIX):]
            return self.by_command.get(cid, ""), cid
        return self.by_action.get(id(obj), ("", ""))


def entries(manager, window=st.WINDOW_MAIN, places=None, owner=None):
    """Alle Einträge der Kürzelverwaltung als ``core.shortcut_table.Entry``.

    ``owner(obj)``: Name des Plugins einer Aktion (Katalog der Erweiterungen) oder None.
    """
    if manager is None:
        return []
    places = places if places is not None else RibbonPlaces()
    out = []
    for obj in manager.listAll():
        if not alive(obj):
            continue
        name = obj.objectName()
        place, cid = places.of(obj)
        if name.startswith(OBJECT_PREFIX):
            origin, plugin = st.ORIGIN_RIBBON, ""
        elif from_python(obj):
            origin, plugin = st.ORIGIN_PLUGIN, (owner(obj) if owner is not None else None) or ""
        else:
            origin, plugin = st.ORIGIN_QGIS, ""
        out.append(st.Entry(key=manager.objectSettingKey(obj) or name, label=label_of(obj),
                            sequence=current_sequence(obj), default=manager.objectDefaultKeySequence(obj) or "",
                            origin=origin, owner=plugin, place=place, window=window,
                            context=st.CONTEXT_GEOREF if cid.startswith(GEOREF_PREFIX) else "", command_id=cid))
    return out


def new_key(manager, command_id):
    """Schlüssel der Einstellung, unter dem QGIS das Kürzel des Stellvertreters von ``command_id`` hält."""
    return manager.settingsPath() + OBJECT_PREFIX + command_id


def new_entries(manager, places, listed):
    """Befehle des Ribbons, die (noch) keine Aktion in der Kürzelverwaltung haben, als leere Einträge.

    ``listed``: die Einträge aus ``entries`` (ihre Befehle und Aktionen sind schon vertreten)."""
    if manager is None or places is None:
        return []
    have_cmd = {e.command_id for e in listed if e.command_id}
    registered = {id(obj) for obj in manager.listAll()}
    out = []
    for cid, (cmd, act_id) in sorted(places.triggerable.items()):
        if cid in have_cmd or (act_id is not None and act_id in registered):
            continue
        out.append(st.Entry(key=new_key(manager, cid), label=cmd.label, place=places.by_command.get(cid, ""),
                            origin=st.ORIGIN_RIBBON, window=st.WINDOW_MAIN, command_id=cid,
                            context=st.CONTEXT_GEOREF if cid.startswith(GEOREF_PREFIX) else ""))
    return out


def assign_new(key, sequence):
    """Kürzel eines Stellvertreters vorab speichern (er meldet sich erst beim Neuaufbau an)."""
    QgsSettings().setValue(key, st.normalize(sequence) or "")
    return True


def find(manager, key):
    """Objekt (Aktion oder Kürzel) zum Schlüssel der Einstellung, oder None."""
    if manager is None or not key:
        return None
    obj = manager.objectForSettingKey(key)
    if obj is None:
        obj = manager.actionByName(key) or manager.shortcutByName(key)
    return obj if obj is not None and alive(obj) else None


def assign(manager, key, sequence):
    """Kürzel setzen (leer = keins) und in den QGIS-Einstellungen speichern. False, wenn unbekannt."""
    obj = find(manager, key)
    if obj is None:
        return False
    return bool(manager.setObjectKeySequence(obj, st.normalize(sequence) or ""))


def reset(manager, key):
    """Auf das Standard-Kürzel von QGIS zurück."""
    obj = find(manager, key)
    if obj is None:
        return False
    return bool(manager.setObjectKeySequence(obj, manager.objectDefaultKeySequence(obj) or ""))
