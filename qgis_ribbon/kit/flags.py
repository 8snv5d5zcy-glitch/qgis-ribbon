"""Ja/Nein-Einstellungen in ``QgsSettings`` für Funktionen, die ohne das Ribbon laufen.

Gleiche Schlüssel und gleiche Standardwerte wie ``UserSettings`` im Gesamtplugin: Ein Wechsel zwischen
Gesamtplugin und Einzel-Plugin behält die Einstellung. Eine Einstellung auf Standard wird entfernt, nicht geschrieben.
"""
from qgis.core import QgsSettings

PREFIX = "qgis_ribbon/"


class Flags(object):
    def __init__(self, settings=None):
        self._settings = settings

    @property
    def settings(self):
        if self._settings is None:
            self._settings = QgsSettings()
        return self._settings

    def flag(self, key, default):
        return str(self.settings.value(key, "true" if default else "false")).lower() in ("true", "1")

    def set_flag(self, key, on, default):
        if bool(on) == default:
            self.settings.remove(key)
        else:
            self.settings.setValue(key, "true" if on else "false")
