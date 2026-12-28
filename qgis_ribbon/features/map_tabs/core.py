"""Kartenreiter: Modell ohne QGIS.

Ein Reiter merkt sich Name, Kartenthema (oder keins), Ausdehnung und Drehung der Hauptkarte.
Alle Reiter teilen sich die eine Hauptkarte; ein Wechsel wendet das Thema des neuen Reiters auf
den Layerbaum an und stellt seine Ausdehnung her (die Integration in ``qgis_integration``).

Gespeichert wird im Projekt als JSON (``to_json``/``from_json``)::

    {"version": 1, "active": 0, "tabs": [{"name": "Map", "theme": null,
                                          "extent": [xmin, ymin, xmax, ymax], "rotation": 0.0}]}

Ausdehnungen sind Tupel ``(xmin, ymin, xmax, ymax)`` im Bezugssystem der Karte oder ``None``.
"""
import json
import re
from dataclasses import dataclass, replace

VERSION = 1
DEFAULT_NAME = "Map"


def free_name(base, taken):
    """``base``, wenn frei, sonst ``base 2``, ``base 3`` … (``taken``: vergebene Namen)."""
    taken = set(taken)
    if base not in taken:
        return base
    n = 2
    while "%s %d" % (base, n) in taken:
        n += 1
    return "%s %d" % (base, n)


_CHECKS = re.compile(r'\s(?:render|checkstate)="[^"]*"')


def style_without_checks(xml):
    """Stil-XML ohne die Haken der Legende (``render`` bei Kategorien/Klassen, ``checkstate`` bei Regeln)."""
    return _CHECKS.sub("", xml or "")


def shares_style(theme, style, styles):
    """Steht der benannte Stil ``style`` eines Layers außer in ``theme`` noch in einem anderen Thema?

    ``styles``: Thema -> Stilname dieses Layers im Thema (None: Thema legt keinen Stil fest). Nur dann
    braucht eine Änderung im Reiter des Themas einen eigenen Stil (sonst ändert sie die anderen Themen mit).
    """
    if not style or styles.get(theme) != style:
        return False
    return any(name != theme and value == style for name, value in styles.items())


@dataclass(frozen=True)
class MapTab:
    name: str
    theme: object = None          # Name des Kartenthemas oder None
    extent: object = None         # (xmin, ymin, xmax, ymax) oder None
    rotation: float = 0.0


def _extent(value):
    try:
        values = tuple(float(v) for v in value)
    except (TypeError, ValueError):
        return None
    if len(values) != 4 or values[2] < values[0] or values[3] < values[1]:
        return None
    return values


def _tab(data):
    if not isinstance(data, dict):
        return None
    name = str(data.get("name") or "").strip()
    if not name:
        return None
    theme = data.get("theme")
    theme = str(theme) if theme not in (None, "") else None
    try:
        rotation = float(data.get("rotation") or 0.0)
    except (TypeError, ValueError):
        rotation = 0.0
    return MapTab(name, theme, _extent(data.get("extent")), rotation)


class MapTabs(object):
    """Liste der Reiter mit aktivem Index; mindestens ein Reiter."""

    def __init__(self, tabs=None, active=0, default_name=DEFAULT_NAME):
        self.default_name = default_name
        self.tabs = list(tabs or []) or [MapTab(default_name)]
        self.active = min(max(0, int(active)), len(self.tabs) - 1)

    # Lesen und Schreiben
    @classmethod
    def from_json(cls, text, default_name=DEFAULT_NAME):
        """Reiter aus dem Projekt; Unlesbares ergibt einen Standardreiter."""
        try:
            data = json.loads(text) if text else None
        except ValueError:
            data = None
        if not isinstance(data, dict):
            return cls(default_name=default_name)
        tabs = [t for t in (_tab(d) for d in data.get("tabs") or []) if t is not None]
        try:
            active = int(data.get("active") or 0)
        except (TypeError, ValueError):
            active = 0
        return cls(tabs, active, default_name)

    def to_json(self):
        return json.dumps({"version": VERSION, "active": self.active,
                           "tabs": [{"name": t.name, "theme": t.theme,
                                     "extent": list(t.extent) if t.extent is not None else None,
                                     "rotation": t.rotation} for t in self.tabs]},
                          ensure_ascii=False, sort_keys=True)

    def is_default(self):
        """Nur ein Reiter ohne Thema: nichts, was im Projekt stehen müsste."""
        return len(self.tabs) == 1 and self.tabs[0].theme is None and self.tabs[0].name == self.default_name

    # Zugriff
    def __len__(self):
        return len(self.tabs)

    def current(self):
        return self.tabs[self.active]

    def names(self):
        return [t.name for t in self.tabs]

    def new_name(self, base=None):
        """Freier Reitername: ``base``, sonst ``base 2``, ``base 3`` …"""
        return free_name((base or self.default_name).strip() or self.default_name, self.names())

    # Ändern
    def capture(self, extent, rotation):
        """Ausdehnung und Drehung des aktiven Reiters merken (vor dem Wechsel, vor dem Speichern)."""
        self.tabs[self.active] = replace(self.current(), extent=_extent(extent) if extent is not None else None,
                                         rotation=float(rotation or 0.0))

    def select(self, index):
        """Aktiven Reiter setzen -> der neue Reiter oder None (ungültig oder schon aktiv)."""
        if not 0 <= index < len(self.tabs) or index == self.active:
            return None
        self.active = index
        return self.current()

    def add(self, tab, select=True):
        """Reiter hinten anfügen (Name eindeutig gemacht) -> Index."""
        tab = replace(tab, name=self.new_name(tab.name))
        self.tabs.append(tab)
        index = len(self.tabs) - 1
        if select:
            self.active = index
        return index

    def duplicate(self, index):
        """Kopie hinter ``index`` -> Index der Kopie."""
        if not 0 <= index < len(self.tabs):
            return None
        tab = self.tabs[index]
        copy = replace(tab, name=self.new_name(tab.name))
        self.tabs.insert(index + 1, copy)
        if self.active > index:
            self.active += 1
        return index + 1

    def remove(self, index):
        """Reiter schließen (der letzte bleibt) -> True, wenn sich der aktive Reiter geändert hat."""
        if len(self.tabs) <= 1 or not 0 <= index < len(self.tabs):
            return False
        del self.tabs[index]
        if index < self.active:
            self.active -= 1
            return False
        if index == self.active:
            self.active = min(index, len(self.tabs) - 1)
            return True
        return False

    def move(self, src, dst):
        """Reiter verschieben (Ziehen in der Leiste); der aktive Reiter bleibt derselbe."""
        if src == dst or not 0 <= src < len(self.tabs) or not 0 <= dst < len(self.tabs):
            return False
        current = self.tabs[self.active]
        self.tabs.insert(dst, self.tabs.pop(src))
        self.active = self.tabs.index(current)
        return True

    def rename(self, index, name):
        name = (name or "").strip()
        if not name or not 0 <= index < len(self.tabs) or self.tabs[index].name == name:
            return False
        if name in self.names():
            name = self.new_name(name)
        self.tabs[index] = replace(self.tabs[index], name=name)
        return True

    def set_theme(self, index, theme):
        if not 0 <= index < len(self.tabs):
            return False
        theme = theme or None
        if self.tabs[index].theme == theme:
            return False
        self.tabs[index] = replace(self.tabs[index], theme=theme)
        return True

    # Themen ändern sich im Projekt
    def theme_renamed(self, old, new):
        """Thema umbenannt: Reiter ziehen nach; Reiter, die wie das Thema hießen, auch -> geändert?"""
        changed = False
        for i, tab in enumerate(self.tabs):
            if tab.theme == old:
                name = tab.name
                if name == old and new not in self.names():
                    name = new
                self.tabs[i] = replace(tab, theme=new, name=name)
                changed = True
        return changed

    def themes_changed(self, existing):
        """Gelöschte Themen: Reiter behalten Namen, verlieren das Thema -> geändert?"""
        existing = set(existing)
        changed = False
        for i, tab in enumerate(self.tabs):
            if tab.theme is not None and tab.theme not in existing:
                self.tabs[i] = replace(tab, theme=None)
                changed = True
        return changed


def theme_signature(layer_states, group_states=()):
    """Vergleichbarer Stand eines Themas: nur Sichtbarkeit, Stil und Legendenhaken, kein Aufklappen.

    ``layer_states``: Iterable von ``(layer_id, visible, style, checked_legend_items or None)``;
    ``group_states``: Iterable von geprüften Gruppen-Schlüsseln.
    """
    layers = frozenset((lid, bool(vis), style or "", frozenset(items) if items is not None else None)
                       for lid, vis, style, items in layer_states)
    return layers, frozenset(group_states)
