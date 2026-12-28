"""Tastenkürzel schreiben, austauschen und mit Anordnungen übernehmen (Oberfläche).

- ``write``: vorgemerkte Änderungen ({Schlüssel: Kürzel}) über die Kürzelverwaltung von QGIS schreiben; für
  Ribbon-Befehle ohne Aktion die Einstellung vorab setzen und die Liste der Stellvertreter pflegen.
- ``export_xml``/``read_xml``: Datei im Format des QGIS-Dialogs (Speichern/Laden dort und hier austauschbar).
- ``offer_arrangement_shortcuts``: Nach dem Laden einer Anordnung mit Kürzeln nur fragen, wenn sie von den
  jetzigen abweichen, und sie dann übernehmen.
"""

import io

from qgis.PyQt.QtCore import QLocale
from qgis.PyQt.QtWidgets import QFileDialog, QMessageBox

from ..core import shortcut_table as st
from ..kit.i18n import tr
from ..qgis_integration import shortcut_source, shortcut_xml
from .shortcut_table import display

MAX_LINES = 12
XML_FILTER = tr("Shortcuts (*.xml)")


def main_entries(rw):
    """Alle Kürzel des Hauptfensters samt belegbarer Ribbon-Befehle ohne Aktion (nur im Hauptfenster-Ribbon)."""
    manager = shortcut_source.main_manager()
    ctx = getattr(rw, "ctx", None)
    resolver = getattr(ctx, "resolver", None)
    main = resolver is not None and getattr(resolver, "window", None) is resolver.iface.mainWindow()
    places = shortcut_source.RibbonPlaces(getattr(rw, "ribbon", None), resolver) if main else None
    catalog = getattr(resolver, "extensions", None)
    found = shortcut_source.entries(manager, st.WINDOW_MAIN, places, getattr(catalog, "owner", None))
    if places is not None:
        found += shortcut_source.new_entries(manager, places, found)
    return found


def write(user, manager, pending, entries):
    """Vorgemerkte Kürzel schreiben (erst Freigaben, dann Vergaben). -> etwas geschrieben?"""
    if manager is None or not pending:
        return False
    index = {e.key: e for e in entries}
    stand_ins = set(user.shortcut_commands()) if user is not None else set()
    before = set(stand_ins)
    wrote = False
    for key, seq in sorted(pending.items(), key=lambda kv: bool(kv[1])):
        entry = index.get(key)
        cid = entry.command_id if entry is not None and entry.origin == st.ORIGIN_RIBBON else ""
        if shortcut_source.find(manager, key) is not None:
            wrote = shortcut_source.assign(manager, key, seq) or wrote
        elif cid and seq:
            wrote = shortcut_source.assign_new(key, seq) or wrote      # Stellvertreter beim Neuaufbau
            stand_ins.add(cid)
        if cid and not seq:
            stand_ins.discard(cid)                                   # Kürzel entfernt: kein Stellvertreter mehr
    if user is not None and stand_ins != before:
        user.set_shortcut_commands(stand_ins)
        wrote = True
    return wrote


# Dateien im Format des QGIS-Dialogs
def ask_xml_path(parent, save, title):
    if save:
        path, _ = QFileDialog.getSaveFileName(parent, title, "", XML_FILTER)
        if path and not path.lower().endswith(".xml"):
            path += ".xml"
    else:
        path, _ = QFileDialog.getOpenFileName(parent, title, "", XML_FILTER)
    return path or None


def export_xml(path, entries, changed_only=False):
    with io.open(path, "w", encoding="utf-8") as fh:
        fh.write(shortcut_xml.to_xml(entries, QLocale().name(), changed_only))


def read_xml(path):
    """-> [(Schlüssel, Name, Kürzel)]; löst ``shortcut_xml.XmlError`` aus."""
    try:
        with io.open(path, encoding="utf-8") as fh:
            return shortcut_xml.from_xml(fh.read())
    except OSError as exc:
        raise shortcut_xml.XmlError(tr("File not readable: %s") % exc)


def import_summary(entries, changes, unknown):
    index = {e.key: e for e in entries}
    lines = []
    for key, seq in sorted(changes.items(), key=lambda kv: index[kv[0]].label.lower()):
        e = index[key]
        lines.append("– %s: %s → %s" % (e.label, display(e.sequence) or tr("none"), display(seq) or tr("none")))
    text = tr("%d shortcuts change:") % len(changes) + "\n" + "\n".join(lines[:MAX_LINES])
    if len(lines) > MAX_LINES:
        text += "\n" + tr("… and %d more") % (len(lines) - MAX_LINES)
    if unknown:
        text += "\n\n" + tr("Not found here (plugin missing?): %s") % ", ".join(unknown[:MAX_LINES])
    return text


def ask(parent, title, text):
    answer = QMessageBox.question(parent, title, text, QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                                  QMessageBox.StandardButton.No)
    return answer == QMessageBox.StandardButton.Yes


# Anordnungen
def offer_arrangement_shortcuts(rw):
    """Kürzel der eben geladenen Anordnung anbieten, wenn sie von den jetzigen abweichen. -> übernommen?"""
    arrangements = getattr(rw, "arrangements", None)
    wanted = getattr(arrangements, "last_shortcuts", None)
    if wanted is None:
        return False
    entries = main_entries(rw)
    diff = st.differences(entries, wanted)
    if not diff:
        return False
    lines = ["– %s: %s → %s" % (e.label, display(now) or tr("none"), display(then) or tr("none"))
             for e, now, then in diff[:MAX_LINES]]
    if len(diff) > MAX_LINES:
        lines.append(tr("… and %d more") % (len(diff) - MAX_LINES))
    text = (tr("The keyboard shortcuts of this arrangement differ from the current ones:") + "\n" + "\n".join(lines)
            + "\n\n" + tr("Use the shortcuts of the arrangement? They apply to all of QGIS."))
    if not ask(rw.window(), tr("Keyboard Shortcuts of the Arrangement"), text):
        return False
    pending = {e.key: then for e, _now, then in diff}
    if write(getattr(rw, "user", None), shortcut_source.main_manager(), pending, entries):
        rw.shortcutsChanged.emit()
    return True


def snapshot():
    """Geänderte Kürzel des Hauptfensters für eine Anordnung ({Schlüssel: Kürzel})."""
    manager = shortcut_source.main_manager()
    return st.changed_map(shortcut_source.entries(manager, st.WINDOW_MAIN)) if manager is not None else {}
