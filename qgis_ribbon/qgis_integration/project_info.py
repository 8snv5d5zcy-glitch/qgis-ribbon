"""Kurzübersicht über das geladene Projekt für die Projektansicht (Seiten „Speichern“ und „Eigenschaften“)."""

import configparser
import os

from qgis.core import QgsProject


def summary(project=None):
    """Titel, Dateiname, Koordinatenbezugssystem, Layerzahl, ungespeicherte Änderungen und letzter Speicherzeitpunkt
    (ISO-Text oder leer). Werte sind Texte, fehlende Angaben leer."""
    project = project if project is not None else QgsProject.instance()
    crs = project.crs()
    modified = ""
    try:
        stamp = project.lastModified()
        if stamp is not None and stamp.isValid():
            modified = stamp.toString("yyyy-MM-dd HH:mm")
    except (AttributeError, TypeError):
        pass
    return {
        "title": project.title() or "",
        "path": project.fileName() or "",
        "crs": crs.authid() if crs.isValid() else "",
        "crs_name": crs.description() if crs.isValid() else "",
        "layers": len(project.mapLayers()),
        "dirty": project.isDirty(),
        "modified": modified,
    }


def plugin_version():
    """Version aus ``metadata.txt`` des Plugins; leer, wenn die Datei fehlt oder unlesbar ist."""
    path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "metadata.txt")
    parser = configparser.ConfigParser(interpolation=None)
    try:
        parser.read(path, encoding="utf-8")
        return parser.get("general", "version", fallback="")
    except (configparser.Error, OSError):
        return ""
