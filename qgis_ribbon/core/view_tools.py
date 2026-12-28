"""Werkzeuge in zusätzlichen Kartenansichten: Zuordnung und Rechnung ohne QGIS.

QGIS bindet seine Kartenwerkzeuge nur an die Hauptkarte. Die Ansichten bekommen deshalb eigene
Werkzeuge für Identifizieren, Auswählen und Messen; welches gilt, folgt dem Werkzeug der Hauptkarte
(``kind_for_action``) oder der Wahl im Dropdown der Ansicht.
"""

IDENTIFY = "identify"
SELECT = "select"
MEASURE_LINE = "measure_line"
MEASURE_AREA = "measure_area"
KINDS = (IDENTIFY, SELECT, MEASURE_LINE, MEASURE_AREA)

# objectName der QGIS-Aktion des Hauptkarten-Werkzeugs -> Werkzeug der Ansichten
_ACTIONS = {
    "mActionIdentify": IDENTIFY,
    "mActionSelectFeatures": SELECT,
    "mActionSelectPolygon": SELECT,
    "mActionSelectFreehand": SELECT,
    "mActionSelectRadius": SELECT,
    "mActionMeasure": MEASURE_LINE,
    "mActionMeasureArea": MEASURE_AREA,
}


def kind_for_action(object_name):
    """Werkzeug der Ansichten zum Werkzeug der Hauptkarte; ``None``: Verschieben (Werkzeug der Ansicht)."""
    return _ACTIONS.get(object_name or "")


def is_click(start, end, tolerance=3):
    """Ziehen kürzer als ``tolerance`` Pixel gilt als Klick (Punktauswahl)."""
    return abs(end[0] - start[0]) <= tolerance and abs(end[1] - start[1]) <= tolerance


def length_parts(meters):
    """Strecke als (Wert, Stellen, Einheit): unter 1 km in m, sonst km. Zahlformat macht die Oberfläche."""
    if abs(meters) < 1000:
        return meters, 2, "m"
    return meters / 1000.0, 3, "km"


def area_parts(square_meters):
    """Fläche als (Wert, Stellen, Einheit): unter 1 km² in m², sonst km²."""
    if abs(square_meters) < 1000000:
        return square_meters, 1, "m²"
    return square_meters / 1000000.0, 3, "km²"
