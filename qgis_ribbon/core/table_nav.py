"""Tabellennavigation: Zielausschnitt der Karte für ein Objekt und Zeilenwechsel (ohne QGIS).

Ausdehnungen sind Tupel ``(xmin, ymin, xmax, ymax)`` im Bezugssystem der Karte. Maßstäbe als
Nenner (1:500 → 500). ``plan`` sagt der Integration, was zu tun ist:

- ``("scale", (x, y), scale)``: auf den Punkt zentrieren und den Maßstab setzen.
- ``("extent", (xmin, ymin, xmax, ymax), min_scale)``: Ausschnitt zeigen; ist der Maßstab danach
  kleiner als ``min_scale`` (näher dran), auf ``min_scale`` zurückgehen. 0 heißt ohne Grenze.
"""
from dataclasses import dataclass

MARGIN_DEFAULT = 10        # Prozent der Objektausdehnung je Seite
MIN_SCALE_DEFAULT = 500    # nicht näher heran als 1:500
FIXED_SCALE_DEFAULT = 0    # 0: kein fester Maßstab


@dataclass(frozen=True)
class ZoomSettings:
    margin: int = MARGIN_DEFAULT
    min_scale: int = MIN_SCALE_DEFAULT
    fixed_scale: int = FIXED_SCALE_DEFAULT


def center(extent):
    xmin, ymin, xmax, ymax = extent
    return ((xmin + xmax) / 2.0, (ymin + ymax) / 2.0)


def with_margin(extent, percent):
    """Ausdehnung je Seite um ``percent`` Prozent ihrer Breite bzw. Höhe vergrößert."""
    xmin, ymin, xmax, ymax = extent
    dx = (xmax - xmin) * max(0, percent) / 100.0
    dy = (ymax - ymin) * max(0, percent) / 100.0
    return (xmin - dx, ymin - dy, xmax + dx, ymax + dy)


def plan(extent, settings, current_scale):
    """Was die Karte für ``extent`` tun soll (siehe Modulbeschreibung)."""
    if settings.fixed_scale > 0:
        return ("scale", center(extent), float(settings.fixed_scale))
    xmin, ymin, xmax, ymax = extent
    if xmax - xmin <= 0 and ymax - ymin <= 0:
        # Punkt: hinschieben, Maßstab behalten, aber nicht näher als die Grenze
        return ("scale", center(extent), max(float(current_scale), float(max(0, settings.min_scale))))
    if xmax - xmin <= 0 or ymax - ymin <= 0:
        # senkrechte oder waagrechte Linie: fehlende Seite aus der vorhandenen
        side = max(xmax - xmin, ymax - ymin) / 2.0
        cx, cy = center(extent)
        extent = (cx - side, cy - side, cx + side, cy + side)
    return ("extent", with_margin(extent, settings.margin), float(max(0, settings.min_scale)))


def step_row(current, count, step):
    """Zeile nach ``step`` Schritten oder ``None`` am Rand bzw. in leerer Tabelle."""
    if count <= 0:
        return None
    if current is None or current < 0:
        return 0 if step > 0 else count - 1
    target = current + step
    return target if 0 <= target < count else None
