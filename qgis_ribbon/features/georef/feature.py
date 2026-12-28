"""Georeferenzieren in der Karte als Funktion: Sitzungsverwaltung und Bedienfeld der Passpunkte.

Die Sitzung überdauert einen Neuaufbau des Ribbons; ``start`` ist deshalb wiederholbar. ``settings`` ist der
Einstellungsspeicher (``QgsSettings`` oder None für die von QGIS).
"""
from ...kit.feature import Feature
from . import panel, session


class GeorefFeature(Feature):
    ID = "georef"

    def start(self):
        if self.controller is None:
            self.controller = session.install(self.iface, self.settings)
        self.ui = panel.install(self.iface, self.controller)
        return True

    def stop(self):
        panel.uninstall()
        session.uninstall()
        self.ui = None
        self.controller = None
