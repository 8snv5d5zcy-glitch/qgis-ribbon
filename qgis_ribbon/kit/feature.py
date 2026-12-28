"""Vertrag einer Funktion (Feature), die im Gesamtplugin und als Einzel-Plugin läuft.

Eine Funktion liegt in ``features/<name>/`` und hat eine Klasse in ``feature.py`` mit

- ``ID``: Kennung (Anspruch, Einstellungen, Meldungen)
- ``start()``: Steuerung starten (liefert True, wenn die Funktion läuft)
- ``install()``: Oberfläche einhängen (kann nach ``start`` später folgen; False, wenn nicht möglich)
- ``stop()``: alles abbauen, Signale trennen, Besitz über ``lifetime`` abgeben
- ``controller`` und ``ui``: die beiden Teile (None, solange nicht gestartet)

Die Funktion greift nie auf das Ribbon zu (``ui``, ``qgis_integration``, ``core`` des Gesamtplugins); was sie
an Einstellungen braucht, bekommt sie als Objekt mit den benannten Aufrufen (``features/<name>/settings.py``).
Wer sie startet, holt vorher den Anspruch (``kit.claims``).
"""


class Feature(object):
    ID = ""

    def __init__(self, iface, settings):
        self.iface = iface
        self.settings = settings
        self.controller = None
        self.ui = None

    def start(self):
        raise NotImplementedError

    def install(self):
        return self.controller is not None

    def stop(self):
        raise NotImplementedError

    @property
    def running(self):
        return self.controller is not None
