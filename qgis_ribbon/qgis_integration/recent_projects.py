"""Zuletzt-Liste von QGIS lesen und ein Projekt daraus öffnen.

QGIS legt die Liste unter ``UI/recentProjects/<n>`` ab (Felder ``title``, ``path``, ``crs``, ``pin``,
``previewImage``); 3.44 und 4 verwenden dieselben Schlüssel (geprüft in beiden). Das ist
keine stabile Schnittstelle: ein unbekanntes Format ergibt eine leere Liste, keinen Fehler.
"""

import glob
import json
import os
import threading

from qgis.core import Qgis, QgsApplication, QgsProject, QgsSettings
from qgis.PyQt.QtCore import QObject, pyqtSignal

from ..core import backstage as core
from ..kit.i18n import tr
from ..core.backstage import RecentEntry

GROUP = "UI/recentProjects"
# Eigene Merkliste: QGIS schreibt die Gruppe ``GROUP`` bei jedem Öffnen und Speichern aus seiner Liste im Speicher
# neu und verliert dabei Anheften und Entfernen, die das Ribbon dort vermerkt hat. Darum zusätzlich hier.
OWN_PINS = "qgis_ribbon/projektansicht/angeheftet"      # JSON {Pfad: True/False}, überstimmt ``pin`` von QGIS
OWN_REMOVED = "qgis_ribbon/projektansicht/entfernt"     # JSON [Pfad, ...], ausgeblendet bis zum nächsten Öffnen


def _flag(value):
    return str(value).lower() in ("true", "1")


def _norm(path):
    return str(path).replace("\\", "/")


def _own(settings, key, kind):
    try:
        data = json.loads(str(settings.value(key, "") or ""))
    except ValueError:
        return kind()
    return data if isinstance(data, kind) else kind()


def _store(settings, key, data):
    if data:
        settings.setValue(key, json.dumps(data, ensure_ascii=False, sort_keys=True))
    else:
        settings.remove(key)


def read(settings=None):
    """Einträge in der Reihenfolge von QGIS (Schlüssel 1, 2, 3 …), ohne Prüfung der Dateien; Anheften und
    Entfernen aus der eigenen Merkliste darübergelegt."""
    settings = settings if settings is not None else QgsSettings()
    entries = _read_group(settings)
    pins = _own(settings, OWN_PINS, dict)
    removed = {_norm(p) for p in _own(settings, OWN_REMOVED, list)}
    return [RecentEntry(e.path, e.title, bool(pins.get(e.path, e.pinned)), e.preview)
            for e in entries if e.path not in removed]


def _read_group(settings):
    settings.beginGroup(GROUP)
    try:
        names = sorted(settings.childGroups(), key=lambda n: (0, int(n)) if str(n).isdigit() else (1, str(n)))
        entries = []
        for name in names:
            path = settings.value("%s/path" % name, "")
            if not path or not isinstance(path, str):
                continue
            title = settings.value("%s/title" % name, "")
            preview = settings.value("%s/previewImage" % name, "")
            entries.append(RecentEntry(path=path.replace("\\", "/"),
                                       title=title if isinstance(title, str) else "",
                                       pinned=_flag(settings.value("%s/pin" % name, False)),
                                       preview=preview if isinstance(preview, str) and preview != "None" else ""))
        return entries
    finally:
        settings.endGroup()


def open_project(iface, path):
    """Projekt öffnen. ``addProject`` fragt bei ungespeicherten Änderungen nicht nach, ``newProject(True)`` schon
    (Speichern, Verwerfen oder Abbrechen); bei Abbruch bleibt das Projekt unberührt."""
    if QgsProject.instance().isDirty() and not iface.newProject(True):
        return False
    unhide(path)
    return bool(iface.addProject(path))


def unhide(path, settings=None):
    """Eintrag wieder zeigen (beim Öffnen über die Liste: QGIS führt ihn dann ohnehin neu)."""
    settings = settings if settings is not None else QgsSettings()
    removed = [p for p in _own(settings, OWN_REMOVED, list) if _norm(p) != _norm(path)]
    _store(settings, OWN_REMOVED, removed)


def _group_of(settings, path):
    """Name der Untergruppe (innerhalb von GROUP) mit diesem Pfad, sonst None."""
    key = path.replace("\\", "/")
    for name in settings.childGroups():
        value = settings.value("%s/path" % name, "")
        if isinstance(value, str) and value.replace("\\", "/") == key:
            return name
    return None


def set_pinned(path, pinned, settings=None):
    """Eintrag anheften oder lösen: eigene Merkliste und, soweit vorhanden, die QGIS-Einstellung ``pin``;
    False, wenn der Pfad in der Liste von QGIS nicht steht."""
    settings = settings if settings is not None else QgsSettings()
    pins = _own(settings, OWN_PINS, dict)
    pins[_norm(path)] = bool(pinned)
    _store(settings, OWN_PINS, pins)
    settings.beginGroup(GROUP)
    try:
        name = _group_of(settings, path)
        if name is None:
            return False
        settings.setValue("%s/pin" % name, bool(pinned))
        return True
    finally:
        settings.endGroup()


def remove(path, settings=None):
    """Eintrag aus der Liste nehmen (die Datei bleibt): eigene Merkliste und die Gruppe von QGIS; False, wenn
    der Pfad in der Liste von QGIS nicht steht."""
    settings = settings if settings is not None else QgsSettings()
    removed = [_norm(p) for p in _own(settings, OWN_REMOVED, list)]
    if _norm(path) not in removed:
        removed.append(_norm(path))
    _store(settings, OWN_REMOVED, removed)
    settings.beginGroup(GROUP)
    try:
        name = _group_of(settings, path)
        if name is None:
            return False
        settings.remove(name)
        return True
    finally:
        settings.endGroup()


class FileChecker(QObject):
    """Prüft Dateien im Hintergrund (ein Thread je Pfad, Netzpfade können blockieren) und meldet je Pfad
    ``checked(path, exists, mtime)`` im GUI-Thread. Nach ``stop()`` kommt nichts mehr."""

    checked = pyqtSignal(str, bool, float)

    def __init__(self, parent=None):
        QObject.__init__(self, parent)
        self._generation = 0
        self._stopped = False

    def start(self, paths):
        self._generation += 1
        generation = self._generation
        for path in paths:
            threading.Thread(target=self._work, args=(generation, path), daemon=True).start()

    def _work(self, generation, path):
        exists, mtime = core.file_info(path)
        if self._stopped or generation != self._generation:
            return
        try:
            self.checked.emit(path, exists, mtime if mtime is not None else -1.0)
        except RuntimeError:   # Objekt inzwischen gelöscht
            pass

    def stop(self):
        self._stopped = True
        self._generation += 1


def templates_dir():
    """Ordner der Projektvorlagen von QGIS (``<Profil>/project_templates``)."""
    return os.path.join(QgsApplication.qgisSettingsDirPath(), "project_templates")


def templates(folder=None):
    """Vorlagen (.qgz, .qgs) im Ordner, nach Namen sortiert; fehlender Ordner ergibt eine leere Liste."""
    folder = folder or templates_dir()
    found = []
    for pattern in ("*.qgz", "*.qgs"):
        found.extend(glob.glob(os.path.join(folder, pattern)))
    return sorted((p.replace("\\", "/") for p in found), key=lambda p: core.template_name(p).lower())


def open_template(iface, path):
    """Neues Projekt aus einer Vorlage: Nachfrage bei ungespeicherten Änderungen (``newProject(True)``), dann
    Vorlage lesen und den Dateinamen löschen, damit „Speichern“ nach einem Namen fragt."""
    if not iface.newProject(True):
        return False
    project = QgsProject.instance()
    if not project.read(path):
        iface.messageBar().pushMessage("QGIS Ribbon", tr("The template could not be read: %s") % path,
                                       level=Qgis.MessageLevel.Warning, duration=8)
        return False
    project.setFileName("")
    project.setDirty(True)
    return True
