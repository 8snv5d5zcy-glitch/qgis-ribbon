"""Nutzeranpassungen des Ribbons und gespeicherte Anordnungen (ohne qgis-Imports).

Eine *Anordnung* (``Arrangement``) beschreibt, wie der Nutzer den Ribbon
gegenüber der Definition (``ribbon_arcgis.yaml``) umgestellt hat:

- Reihenfolge und Sichtbarkeit der Tabs, eigene Tabs;
- je Tab Reihenfolge und Sichtbarkeit der Gruppen, eigene Gruppen mit
  Befehlen (Größe groß/mittel/klein) und Gruppen der Definition aus anderen
  Tabs;
- persönliche Fassungen von Gruppen der Definition: eigene
  Beschriftung, Befehle und Einheiten der Definition in eigener Reihenfolge
  und Größe; einzeln auf den Standard zurücksetzbar;
- Inhalt und Reihenfolge der Galerien (z. B. Editor- und Analysewerkzeuge).

Tabs und Gruppen lassen sich ausblenden oder löschen, auch die der Definition
(im Tab Erweiterungen also auch die Gruppen der Plugins). Ausnahmen:
Kontext-Tabs der Definition lassen sich nur ausblenden (sie hängen an
Bedingungen), und mindestens ein Haupt-Tab bleibt. Gelöschte Tabs und Gruppen
der Definition stehen in ``removed`` (Tab-IDs bzw. Verweise "tab/gruppe");
sonst kämen sie beim nächsten Lesen als „neu in der Definition“ wieder.
Wiederherstellen: eine gelöschte Gruppe wieder in ihren Tab einfügen,
einen gelöschten Tab über ``restore_tab``, alles über ``standard``.
Kontext-Tabs behalten ihren Platz hinter den Haupt-Tabs.

Gespeichert wird nur, was vom Standard abweicht (``to_dict``): ein
unveränderter Tab steht nur mit seiner ID in der Liste und folgt damit
Änderungen der Definition, ebenso eine Gruppe ohne persönliche Fassung. Tabs
und Gruppen, die die Definition später neu bekommt, erscheinen auch bei
angepasster Anordnung (am Ende). Unbekannte IDs (z. B. nach einer Änderung der
Definition oder aus einer fremden Datei) werden übergangen und als Hinweis
gemeldet, nie als Fehler.

Format 4 (JSON, Schlüssel wie in der Ribbon-Definition)::

    {"tabs": [
        {"tab": "karte"},
        {"tab": "einfuegen", "visible": false},
        {"tab": "bearbeiten", "groups": [
            {"group": "bearbeiten/auswahl", "visible": false},
            {"group": "bearbeiten/werkzeuge", "label": "Meine Werkzeuge", "items": [
                {"element": "split:rechteck", "size": "large"},
                {"command": "puffer", "size": "medium"}]},
            {"id": "eigene_gruppe_1", "label": "Häufig", "items": [
                {"command": "puffer", "size": "large"}]},
            {"group": "karte/navigieren"}]},
        {"id": "eigener_tab_1", "label": "Mein Tab", "groups": [...]}],
     "galleries": {"editor_galerie": ["verschieben", "drehen"]},
     "menus": {"split:erkunden": ["abfrage_oberster_layer", "puffer"]},
     "removed": ["teilen", "karte/zwischenablage"]}

Eine Gruppe der Definition mit ``items`` ist die persönliche Fassung, ohne
``items`` folgt sie der Definition. Einträge sind einzelne Befehle
(``command`` mit ``size``) oder ganze Einheiten der Definition (``element``:
Split, Menü, Galerie-Menü, Zeile) mit stabilem Schlüssel (``element_key``);
Splits und Menüs tragen eine Größe, Zeilen nicht. Format 1 (ohne
persönliche Fassungen), Format 2 (ohne ``removed``) und Format 3 (ohne
``menus``) werden unverändert gelesen. ``menus`` legt den Inhalt des
Dropdowns eines Splits oder Menüs der Definition fest (Schlüssel wie
``element_key``), überall, wo das Element steht. Gelöschte Einträge,
die die Definition nicht (mehr) kennt (z. B. die Gruppe eines gerade nicht
geladenen Plugins), bleiben stehen, damit sie gelöscht bleiben, wenn es
wieder da ist.

Eine Datei zum Teilen (``make_bundle``/``read_bundle``) enthält zusätzlich die
Schnellzugriffsleiste und die eigenen Kürzel, ab Format 5 auch dasselbe für das
Layout-Fenster.
"""

import copy
import dataclasses
import re
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Set

from .model import (SIZES, Command, CommandRef, Gallery, Group, Menu, Ribbon, Row, Source, Split, SubMenu,
                    Tab)
from ..kit.i18n import tr

FORMAT = "qgis_ribbon_anordnung"
VERSION = 5
READ_VERSIONS = (1, 2, 3, 4, 5)
LAYOUT_WINDOW = "layout_window"   # Teil einer Anordnung für das Layout-Fenster (ab Format 5)
SHORTCUTS = "shortcuts"   # Tastenkürzel des Hauptfensters, die vom Standard abweichen {Schlüssel: Kürzel} (optional)
CUSTOM_TAB_PREFIX = "eigener_tab_"
CUSTOM_GROUP_PREFIX = "eigene_gruppe_"
NEW_TAB_LABEL = tr("New Tab")
NEW_GROUP_LABEL = tr("New Group")
ID_PATTERN = re.compile(r"^[a-z][a-z0-9_]*$")
SIZE_LABELS = {"large": tr("large"), "medium": tr("medium"), "small": tr("small")}


# Eigene Dropdowns aus dem Editor (``OwnDropdown``)
OWN_FORMS = ("split", "menu", "gallery")
OWN_KEY_PREFIX = "own:"
OWN_GALLERY_PREFIX = "eigene_galerie_"   # ID des Galerie-Befehls eines eigenen Dropdowns
OWN_GALLERY_SOURCE = "ribbon.eigene_galerie"
OWN_ICON_PREFIX = "cmd:"                 # Menu.icon eines eigenen Menüs: Icon dieses Eintrags
OWN_COLUMNS = (2, 3, 4, 5, 6)


class BundleError(Exception):
    """Datei ist keine lesbare Anordnung (falsches Format, falsche Version)."""


@dataclass
class OwnDropdown:
    """Eigenes Dropdown aus dem Editor; es steht im Gruppeneintrag selbst (``ItemEntry.own``).

    ``form``: ``split`` (``command`` ist der Hauptbefehl, ``items`` die Liste darunter), ``menu``
    (eigene Beschriftung und eigenes Icon, nur die Liste) oder ``gallery`` (Kacheln im Dropdown mit
    ``columns`` Spalten). ``icon``: Eintrag, dessen Icon Menü oder Galerie zeigen (None = erster Eintrag).
    ``id`` ist in der Anordnung eindeutig (``new_own_id``).
    """

    id: str
    form: str = "split"
    items: List[str] = field(default_factory=list)
    command: Optional[str] = None
    label: str = ""
    icon: Optional[str] = None
    columns: int = 4


@dataclass
class ItemEntry:
    """Eintrag einer Gruppe: ein Befehl, eine Einheit der Definition (``element``) oder ein eigenes Dropdown."""

    command: Optional[str] = None
    size: Optional[str] = "large"   # None bei Zeilen (keine Größe)
    element: Optional[str] = None   # Schlüssel (``element_key``) statt eines Befehls
    own: Optional[OwnDropdown] = None

    @property
    def key(self):
        if self.own is not None:
            return OWN_KEY_PREFIX + self.own.id
        return self.element if self.element is not None else "command:%s" % self.command


@dataclass
class GroupEntry:
    id: str
    label: str
    ref: Optional[str] = None   # Gruppe der Definition ("tab/gruppe"); None = eigene Gruppe
    visible: bool = True
    # Eigene Gruppen: immer eine Liste. Gruppen der Definition: None = wie in der
    # Definition, Liste = persönliche Fassung.
    items: Optional[List[ItemEntry]] = None

    def __post_init__(self):
        if self.ref is None and self.items is None:
            self.items = []

    @property
    def custom(self):
        return self.ref is None

    @property
    def home_tab(self):
        return self.ref.split("/", 1)[0] if self.ref else None


@dataclass
class TabEntry:
    id: str
    label: str
    standard: bool = False      # Tab der Definition
    contextual: bool = False
    visible: bool = True
    groups: List[GroupEntry] = field(default_factory=list)

    def is_home(self, group):
        """Gruppe der Definition an ihrem eigenen Platz (beim Löschen in ``removed`` vermerkt)."""
        return self.standard and group.ref is not None and group.home_tab == self.id


@dataclass
class Arrangement:
    tabs: List[TabEntry] = field(default_factory=list)
    galleries: Dict[str, List[str]] = field(default_factory=dict)
    # Dropdowns von Splits und Menüs der Definition: Elementschlüssel -> Befehls-IDs
    menus: Dict[str, List[str]] = field(default_factory=dict)
    # Gelöschte Tabs (ID) und Gruppen (Verweis "tab/gruppe") der Definition
    removed: Set[str] = field(default_factory=set)

    def copy(self):
        return copy.deepcopy(self)

    def tab(self, tab_id):
        for t in self.tabs:
            if t.id == tab_id:
                return t
        raise KeyError(tab_id)

    def ids(self):
        out = set()
        for t in self.tabs:
            out.add(t.id)
            out.update(g.id for g in t.groups)
        return out


def group_ref(tab_id, group_id):
    return "%s/%s" % (tab_id, group_id)


_GROUPS_CACHE = {}


def standard_groups(base):
    """Gruppen der Definition: Verweis ("tab/gruppe") -> (Tab, Group).

    Je Definition einmal gebaut (der Editor fragt sehr oft). Nicht verändern.
    """
    cached = _GROUPS_CACHE.get(id(base))
    if cached is not None and cached[0] is base:
        return cached[1]
    groups = {group_ref(t.id, g.id): (t, g) for t in base.tabs for g in t.groups}
    if len(_GROUPS_CACHE) > 8:
        _GROUPS_CACHE.clear()
    _GROUPS_CACHE[id(base)] = (base, groups)
    return groups


def gallery_item_allowed(command):
    """Galerie-Einträge sind Buttons (keine Steuerelemente, keine Galerien)."""
    return command.kind == "button" and command.gallery is None


def galleries(base):
    """Galerien, deren feste Einträge sich anpassen lassen.

    Das sind Galerien mit festen Einträgen und alle Dropdown-Galerien: Bei
    denen, die ihren Inhalt zur Laufzeit von QGIS holen (Lesezeichen,
    Darstellungsarten …), stehen eigene Einträge als Raster über dem
    QGIS-Inhalt.
    """
    return {cid: c for cid, c in base.commands.items()
            if c.gallery is not None and (c.gallery.items or c.gallery.display == "dropdown")}


def gallery_of(element):
    """ID der anpassbaren Galerie eines Elements (Galerie-Button, Menü mit Galerie) oder None."""
    if isinstance(element, CommandRef) and element.command.gallery is not None:
        return element.command.id
    if isinstance(element, Menu) and element.gallery is not None and element.gallery.gallery is not None:
        return element.gallery.id
    return None


def standard_gallery_ids(base, gallery_id):
    return [c.id for c in galleries(base)[gallery_id].gallery.items]


def gallery_ids(arr, base, gallery_id):
    """Einträge einer Galerie: Anpassung oder Standard der Definition."""
    ids = arr.galleries.get(gallery_id)
    return list(ids) if ids is not None else standard_gallery_ids(base, gallery_id)


def set_gallery_ids(arr, base, gallery_id, ids):
    """Einträge einer Galerie setzen; gleich dem Standard (oder ``None``) = keine Anpassung."""
    if ids is None or list(ids) == standard_gallery_ids(base, gallery_id):
        arr.galleries.pop(gallery_id, None)
    else:
        arr.galleries[gallery_id] = list(ids)


def gallery_needs_items(base, gallery_id):
    """Galerien im Ribbon brauchen mindestens einen Eintrag (Dropdowns dürfen leer sein)."""
    return galleries(base)[gallery_id].gallery.display == "ribbon"


def menus(base):
    """Splits und Menüs der Definition, deren Dropdown sich anpassen lässt: Schlüssel -> Element.

    Nicht dabei: Menüs mit Galerie (angepasst wird die Galerie), Menüs mit
    Untermenüs und Splits/Menüs von Plugins (Tab Erweiterungen, Inhalt
    bestimmt das Plugin).
    """
    cached = _MENUS_CACHE.get(id(base))
    if cached is not None and cached[0] is base:
        return cached[1]
    from .extensions import is_runtime
    out = {}
    for key, e in element_index(base)[0].items():
        if isinstance(e, Split):
            if is_runtime(e.command.id):
                continue
        elif not isinstance(e, Menu) or e.gallery is not None:
            continue
        if not e.items or not all(isinstance(i, Command) and not is_runtime(i.id) for i in e.items):
            continue
        out[key] = e
    if len(_MENUS_CACHE) > 8:
        _MENUS_CACHE.clear()
    _MENUS_CACHE[id(base)] = (base, out)
    return out


_MENUS_CACHE = {}


def standard_menu_ids(base, key):
    return [c.id for c in menus(base)[key].items]


def menu_ids(arr, base, key):
    """Einträge eines Dropdowns: Anpassung oder Standard der Definition."""
    ids = arr.menus.get(key)
    return list(ids) if ids is not None else standard_menu_ids(base, key)


def menu_item_allowed(base, key, command):
    """Buttons wie in Galerien, dazu alles, was der Standard des Dropdowns schon enthält."""
    return gallery_item_allowed(command) or command.id in standard_menu_ids(base, key)


def set_menu_ids(arr, base, key, ids):
    """Einträge eines Dropdowns setzen; gleich dem Standard (oder ``None``) = keine Anpassung."""
    if ids is None or list(ids) == standard_menu_ids(base, key):
        arr.menus.pop(key, None)
    else:
        arr.menus[key] = list(ids)


def dropdown_of(base, item):
    """Anpassbares Dropdown eines Eintrags: ("gallery", ID), ("menu", Schlüssel), ("own", ID) oder None."""
    if item.own is not None:
        return ("own", item.own.id)
    element = item_element(base, item)
    gid = gallery_of(element)
    if gid is not None:
        return ("gallery", gid) if gid in galleries(base) else None
    if item.element is not None and item.element in menus(base):
        return ("menu", item.element)
    return None


def dropdown_ids(arr, base, target):
    kind, key = target
    if kind == "own":
        found = find_own(arr, key)
        return list(found[1].own.items) if found is not None else []
    return gallery_ids(arr, base, key) if kind == "gallery" else menu_ids(arr, base, key)


def dropdown_allowed(base, target, command):
    kind, key = target
    if kind in ("gallery", "own"):
        return gallery_item_allowed(command)
    return menu_item_allowed(base, key, command)


def set_dropdown_ids(arr, base, target, ids):
    """Einträge eines Dropdowns setzen (Galerie, Split/Menü der Definition oder eigenes Dropdown)."""
    kind, key = target
    if kind == "own":
        found = find_own(arr, key)
        if found is None:
            raise KeyError(key)
        own = found[1].own
        own.items = [c for c in (ids or []) if c != own.command]
    elif kind == "gallery":
        set_gallery_ids(arr, base, key, ids)
    else:
        set_menu_ids(arr, base, key, ids)


# Eigene Dropdowns
def iter_own(arr):
    """(Tab, Gruppe, Eintrag) für jedes eigene Dropdown der Anordnung."""
    for t in arr.tabs:
        for g in t.groups:
            for item in g.items or ():
                if item.own is not None:
                    yield t, g, item


def find_own(arr, own_id):
    """(Gruppe, Eintrag) des eigenen Dropdowns ``own_id`` oder None."""
    for _t, g, item in iter_own(arr):
        if item.own.id == own_id:
            return g, item
    return None


def new_own_id(arr, taken=None):
    taken = set(taken or ()) | {item.own.id for _t, _g, item in iter_own(arr)}
    n = 1
    while str(n) in taken:
        n += 1
    return str(n)


def own_label(base, own):
    """Beschriftung eines eigenen Dropdowns (Split: Hauptbefehl, sonst eigene oder erster Eintrag)."""
    if own.form == "split":
        cmd = base.commands.get(own.command)
        return cmd.label if cmd is not None else own.command or ""
    if own.label:
        return own.label
    first = next((base.commands[c] for c in own.items if c in base.commands), None)
    return first.label if first is not None else ""


def own_icon(base, own):
    """Befehl, dessen Icon Menü oder Galerie zeigen: gewählter Eintrag, sonst der erste."""
    ids = [c for c in own.items if c in base.commands]
    if own.icon in ids:
        return own.icon
    return ids[0] if ids else None


def own_element(base, own, size):
    """Element des Ribbons für ein eigenes Dropdown; None, wenn nichts davon mehr da ist.

    Ein Split ohne Einträge ist ein einfacher Button, Menü und Galerie ohne Einträge fallen weg.
    """
    size = size if size in SIZES else "large"
    items = tuple(base.commands[c] for c in own.items if c in base.commands and c != own.command)
    if own.form == "split":
        main = base.commands.get(own.command)
        if main is None:
            return None
        return Split(command=main, items=items, size=size) if items else CommandRef(main, size)
    if not items:
        return None
    icon = own_icon(base, own)
    label = own_label(base, own)
    if own.form == "gallery":
        cmd = Command(id=OWN_GALLERY_PREFIX + own.id, label=label,
                      source=Source("custom", {"id": OWN_GALLERY_SOURCE, "icon_from": icon}),
                      kind="control", gallery=Gallery(items=items, display="dropdown", columns=max(1, own.columns)))
        return CommandRef(cmd, size)
    return Menu(label=label, items=items, size=size, icon=OWN_ICON_PREFIX + icon, key=OWN_KEY_PREFIX + own.id)


def _read_own(raw, base, taken, warn=None):
    """Eigenes Dropdown aus der gespeicherten Form; None, wenn es unbrauchbar ist.

    ``warn``: meldet Einträge, die es nicht mehr gibt.
    """
    if not isinstance(raw, dict) or raw.get("form") not in OWN_FORMS:
        return None
    own_id = raw.get("id")
    if not isinstance(own_id, str) or not own_id or own_id in taken:
        n = 1
        while str(n) in taken:
            n += 1
        own_id = str(n)
    taken.add(own_id)
    items = []
    for cid in raw.get("items") or []:
        cmd = base.commands.get(cid) if isinstance(cid, str) else None
        if cmd is None or not gallery_item_allowed(cmd):
            if warn is not None:
                warn(tr("Dropdown item %r no longer exists") % (cid,))
        elif cid not in items:
            items.append(cid)
    command = raw.get("command") if isinstance(raw.get("command"), str) else None
    if raw["form"] == "split" and command not in base.commands:
        return None
    label = raw.get("label").strip() if isinstance(raw.get("label"), str) else ""
    icon = raw.get("icon") if isinstance(raw.get("icon"), str) else None
    columns = raw.get("columns") if isinstance(raw.get("columns"), int) else 4
    own = OwnDropdown(id=own_id, form=raw["form"], items=[c for c in items if c != command],
                      command=command if raw["form"] == "split" else None, label=label, icon=icon,
                      columns=max(1, min(columns, 12)))
    if own.form != "split" and not own.items:
        return None
    return own


def _own_dict(own):
    out = {"id": own.id, "form": own.form, "items": list(own.items)}
    if own.form == "split":
        out["command"] = own.command
    else:
        if own.label:
            out["label"] = own.label
        if own.icon:
            out["icon"] = own.icon
        if own.form == "gallery":
            out["columns"] = own.columns
    return out


def own_commands(base, arr):
    """Galerie-Befehle der eigenen Galerien: ID -> Command (für Suche und Auflösen)."""
    out = {}
    for _t, _g, item in iter_own(arr):
        if item.own.form == "gallery":
            element = own_element(base, item.own, item.size)
            if element is not None:
                out[element.command.id] = element.command
    return out


def effective_element(base, arr, element, key=None):
    """Element mit den Anpassungen der Anordnung (Galerien; Dropdown, wenn ``key`` sein Schlüssel ist)."""
    if element is None:
        return element
    if key is not None and key in arr.menus:
        element = _with_menu(base, element, arr.menus[key])
    commands = _gallery_commands(base, arr) if arr.galleries else None
    return _subst(element, commands) if commands else element


def _with_menu(base, element, ids):
    items = tuple(base.commands[c] for c in ids if c in base.commands)
    if not items or not isinstance(element, (Split, Menu)):
        return element
    return dataclasses.replace(element, items=items)


# Elemente der Definition
def element_key(element, ref):
    """Stabiler Schlüssel eines Gruppenelements aus seinem Inhalt.

    ``ref`` ist die Gruppe der Definition ("tab/gruppe"), in der es steht
    (nur Menüs brauchen sie, weil sie keinen eigenen Befehl haben).
    """
    if isinstance(element, CommandRef):
        return "command:%s" % element.command.id
    if isinstance(element, Split):
        return "split:%s" % element.command.id
    if isinstance(element, Menu):
        return "menu:%s/%s" % (ref, element.key or element.label)
    if isinstance(element, Row):
        return "row:%s" % element.commands[0].id
    raise TypeError(tr("Unknown element: %r") % (element,))


def _element_keys(base):
    """(Verweis der Gruppe, Element, Schlüssel) für alle Elemente der Definition.

    Kommt ein Schlüssel mit anderem Inhalt ein zweites Mal vor, bekommt er
    ``#2``, ``#3`` … (gleicher Inhalt = gleicher Schlüssel).
    """
    seen = {}
    out = []
    for t in base.tabs:
        for g in t.groups:
            ref = group_ref(t.id, g.id)
            for e in g.elements:
                stem = key = element_key(e, ref)
                n = 2
                while key in seen and seen[key] != e:
                    key, n = "%s#%d" % (stem, n), n + 1
                seen.setdefault(key, e)
                out.append((ref, e, key))
    return out


_INDEX_CACHE = {}


def element_index(base):
    """Schlüssel -> Element der Definition (Splits, Menüs, Zeilen und einzelne Befehle)."""
    cached = _INDEX_CACHE.get(id(base))
    if cached is not None and cached[0] is base:
        return cached[1]
    index = {}
    by_group = {}
    for ref, e, key in _element_keys(base):
        index.setdefault(key, e)
        by_group.setdefault(ref, []).append(key)
    if len(_INDEX_CACHE) > 8:
        _INDEX_CACHE.clear()
    _INDEX_CACHE[id(base)] = (base, (index, by_group))
    return index, by_group


def element_of(base, key):
    """Element zu einem Schlüssel; None, wenn es das in der Definition nicht (mehr) gibt."""
    return element_index(base)[0].get(key)


def has_size(element):
    return not isinstance(element, Row)


def standard_items(base, ref):
    """Einträge einer Gruppe der Definition, wie sie dort steht."""
    _tab, group = standard_groups(base)[ref]
    keys = element_index(base)[1].get(ref, [])
    out = []
    for e, key in zip(group.elements, keys):
        if isinstance(e, CommandRef):
            out.append(ItemEntry(e.command.id, e.size))
        else:
            out.append(ItemEntry(size=e.size if has_size(e) else None, element=key))
    return out


def group_items(base, group):
    """Wirksame Einträge einer Gruppe (eigene, persönliche Fassung oder Definition)."""
    if group.items is not None:
        return group.items
    return standard_items(base, group.ref)


def standard_label(base, group):
    return standard_groups(base)[group.ref][1].label if group.ref is not None else group.label


def is_modified(base, group):
    """Gruppe der Definition mit persönlicher Fassung oder eigener Beschriftung."""
    if group.ref is None:
        return False
    return group.items is not None or group.label != standard_label(base, group)


def make_personal(base, group):
    """Gruppe der Definition zur persönlichen Fassung machen (Einträge zum Bearbeiten)."""
    if group.items is None:
        group.items = standard_items(base, group.ref)
    return group.items


def reset_group(base, group):
    """Gruppe der Definition wieder wie in der Definition (Beschriftung und Einträge)."""
    if group.ref is None:
        raise ValueError(tr("Only groups of the definition can be reset"))
    group.items = None
    group.label = standard_label(base, group)


def normalize(base, group):
    """Persönliche Fassung, die der Definition entspricht, wieder als „folgt der Definition“."""
    if group.ref is not None and group.items is not None and \
            _items_key(group.items) == _items_key(standard_items(base, group.ref)):
        group.items = None


def item_element(base, item):
    """Element des wirksamen Ribbons für einen Eintrag; None, wenn es fehlt."""
    if item.own is not None:
        return own_element(base, item.own, item.size)
    if item.element is None:
        cmd = base.commands.get(item.command)
        return CommandRef(cmd, item.size if item.size in SIZES else "large") if cmd else None
    element = element_of(base, item.element)
    if element is None:
        return None
    if has_size(element) and item.size in SIZES and item.size != element.size:
        element = dataclasses.replace(element, size=item.size)
    return element


def item_label(base, item):
    """Beschriftung eines Eintrags für Anzeigen und Meldungen."""
    if item.own is not None:
        return own_label(base, item.own) or item.key
    element = item_element(base, item)
    if isinstance(element, CommandRef):
        return element.command.label
    if isinstance(element, Split):
        return element.display_label
    if isinstance(element, Menu):
        return element.label
    if isinstance(element, Row):
        return ", ".join(c.label for c in element.commands)
    return item.key


# Standard und Lesen
def _std_group(tab, group):
    return GroupEntry(id=group.id, label=group.label, ref=group_ref(tab.id, group.id))


def _std_tab(tab):
    return TabEntry(id=tab.id, label=tab.label, standard=True, contextual=tab.contextual,
                    groups=[_std_group(tab, g) for g in tab.groups])


def standard(base):
    """Anordnung der Definition (keine Anpassung)."""
    return Arrangement(tabs=[_std_tab(t) for t in base.tabs])


class _Reader(object):
    def __init__(self, base):
        self.base = base
        self.warnings = []
        self.std_tabs = {t.id: t for t in base.tabs}
        self.std_groups = standard_groups(base)
        self.custom_ids = set()
        self.removed = set()
        self.own_ids = set()

    def warn(self, text):
        self.warnings.append(text)

    def _custom_id(self, raw_id, what):
        if not isinstance(raw_id, str) or not ID_PATTERN.match(raw_id):
            self.warn(tr("%s with invalid ID %r skipped") % (what, raw_id))
            return None
        if raw_id in self.std_tabs or raw_id in self.custom_ids:
            self.warn(tr("%s %r duplicated, skipped") % (what, raw_id))
            return None
        self.custom_ids.add(raw_id)
        return raw_id

    @staticmethod
    def _label(raw, default):
        label = raw.get("label")
        return label.strip() if isinstance(label, str) and label.strip() else default

    def items(self, raw_items, where):
        out = []
        for raw in raw_items if isinstance(raw_items, list) else []:
            if isinstance(raw, str):
                raw = {"command": raw}
            if not isinstance(raw, dict):
                continue
            size = raw.get("size", "large")
            if "own" in raw:
                own = _read_own(raw["own"], self.base, self.own_ids, self.warn)
                if own is None:
                    self.warn(tr("Own dropdown in %s unreadable, skipped") % where)
                    continue
                out.append(ItemEntry(size=size if size in SIZES else "large", own=own))
                continue
            if "element" in raw:
                key = raw["element"]
                element = element_of(self.base, key) if isinstance(key, str) else None
                main = key[len("split:"):] if element is None and isinstance(key, str) \
                    and key.startswith("split:") else None
                if main in self.base.commands:
                    # Split ist in der Definition zum einzelnen Befehl geworden
                    out.append(ItemEntry(main, size if size in SIZES else "large"))
                    continue
                if element is None:
                    self.warn(tr("Element %r in %s no longer exists") % (key, where))
                    continue
                if not has_size(element):
                    size = None
                elif size not in SIZES:
                    size = element.size
                out.append(ItemEntry(size=size, element=key))
                continue
            cid = raw.get("command")
            if cid not in self.base.commands:
                self.warn(tr("Command %r in %s no longer exists") % (cid, where))
                continue
            out.append(ItemEntry(cid, size if size in SIZES else "large"))
        return out

    def groups(self, raw_groups, tab_id):
        out, refs = [], set()
        for raw in raw_groups if isinstance(raw_groups, list) else []:
            if not isinstance(raw, dict):
                continue
            visible = raw.get("visible", True) is not False
            if "group" in raw:
                ref = raw["group"]
                if ref not in self.std_groups:
                    self.warn(tr("Group %r no longer exists in the ribbon definition") % (ref,))
                    continue
                if ref in refs:
                    continue
                refs.add(ref)
                t, g = self.std_groups[ref]
                entry = _std_group(t, g)
                entry.visible = visible
                entry.label = self._label(raw, g.label)
                if "items" in raw:
                    entry.items = self.items(raw["items"], tr("“%s”") % entry.label)
                    normalize(self.base, entry)
                out.append(entry)
                continue
            gid = self._custom_id(raw.get("id"), tr("Custom group"))
            if gid is None:
                continue
            label = self._label(raw, NEW_GROUP_LABEL)
            out.append(GroupEntry(id=gid, label=label, visible=visible,
                                  items=self.items(raw.get("items"), tr("“%s”") % label)))
        return out

    def tab(self, raw, used):
        visible = raw.get("visible", True) is not False
        if "tab" in raw:
            tid = raw["tab"]
            base_tab = self.std_tabs.get(tid)
            if base_tab is None:
                self.warn(tr("Tab %r no longer exists in the ribbon definition") % (tid,))
                return None
            if tid in used:
                return None
            self.removed.discard(tid)   # aufgeführt: nicht gelöscht
            entry = self.std_tab(base_tab)
            entry.visible = visible
            if "groups" in raw:
                entry.groups = self.groups(raw["groups"], tid)
                present = {g.ref for g in entry.groups if entry.is_home(g)}
                self.removed -= present
                # Gruppen, die die Definition neu bekommen hat, hinten anfügen (gelöschte nicht)
                entry.groups += [_std_group(base_tab, g) for g in base_tab.groups
                                 if group_ref(tid, g.id) not in present | self.removed]
            return entry
        tid = self._custom_id(raw.get("id"), tr("Custom tab"))
        if tid is None:
            return None
        return TabEntry(id=tid, label=self._label(raw, NEW_TAB_LABEL), visible=visible,
                        groups=self.groups(raw.get("groups"), tid))

    def std_tab(self, base_tab):
        """Tab der Definition ohne die gelöschten Gruppen."""
        entry = _std_tab(base_tab)
        entry.groups = [g for g in entry.groups if g.ref not in self.removed]
        return entry

    def read_removed(self, raw):
        if not isinstance(raw, list):
            return
        for r in raw:
            if not isinstance(r, str) or not r:
                continue
            base_tab = self.std_tabs.get(r)
            if base_tab is not None and base_tab.contextual:
                continue   # Kontext-Tabs lassen sich nur ausblenden
            self.removed.add(r)

    def galleries(self, raw):
        out = {}
        known = galleries(self.base)
        for gid, ids in (raw.items() if isinstance(raw, dict) else ()):
            if gid not in known or not isinstance(ids, list):
                self.warn(tr("Gallery %r no longer exists") % (gid,))
                continue
            items = []
            for cid in ids:
                cmd = self.base.commands.get(cid)
                if cmd is None or not gallery_item_allowed(cmd):
                    self.warn(tr("Gallery item %r no longer exists") % (cid,))
                elif cid not in items:
                    items.append(cid)
            if not items and known[gid].gallery.display == "ribbon":
                self.warn(tr("Gallery %r without items, default applies") % gid)
                continue
            out[gid] = items
        return out

    def menus(self, raw):
        out = {}
        known = menus(self.base)
        for key, ids in (raw.items() if isinstance(raw, dict) else ()):
            if key not in known or not isinstance(ids, list):
                self.warn(tr("Dropdown %r no longer exists") % (key,))
                continue
            items = []
            for cid in ids:
                cmd = self.base.commands.get(cid)
                if cmd is None or not menu_item_allowed(self.base, key, cmd):
                    self.warn(tr("Dropdown item %r no longer exists") % (cid,))
                elif cid not in items:
                    items.append(cid)
            if not items:
                self.warn(tr("Dropdown %r without items, default applies") % key)
                continue
            out[key] = items
        return out

    def read(self, data):
        if not data:
            return standard(self.base)
        if not isinstance(data, dict):
            self.warn(tr("Arrangement unreadable, default applies"))
            return standard(self.base)
        self.read_removed(data.get("removed"))
        tabs, used = [], set()
        for raw in data.get("tabs") or []:
            if not isinstance(raw, dict):
                continue
            entry = self.tab(raw, used)
            if entry is not None:
                tabs.append(entry)
                used.add(entry.id)
        if not data.get("tabs"):
            tabs, used = [], set()   # alle Tabs der Definition (ohne gelöschte), wie unten
        # Tabs, die die Definition neu bekommen hat: Haupt-Tabs hinter den letzten Haupt-Tab
        for base_tab in self.base.tabs:
            if base_tab.id in used or base_tab.id in self.removed:
                continue
            entry = self.std_tab(base_tab)
            if base_tab.contextual:
                tabs.append(entry)
            else:
                last = max([i for i, t in enumerate(tabs) if not t.contextual] or [-1])
                tabs.insert(last + 1, entry)
        arr = Arrangement(tabs=_ordered(tabs), galleries=self.galleries(data.get("galleries")),
                          menus=self.menus(data.get("menus")), removed=set(self.removed))
        prune_removed(arr)
        return arr


def _ordered(tabs):
    """Haupt-Tabs vor Kontext-Tabs, sonst in der gegebenen Reihenfolge."""
    return [t for t in tabs if not t.contextual] + [t for t in tabs if t.contextual]


def from_dict(data, base):
    """Gespeicherte Anpassung -> (``Arrangement``, Hinweise). ``None``/leer = Standard.

    Liest Format 1 bis 3; ältere Formate sind Teilmengen.
    """
    reader = _Reader(base)
    arr = reader.read(data)
    return arr, reader.warnings


# Schreiben
def _item_dict(item):
    if item.own is not None:
        return {"own": _own_dict(item.own), "size": item.size}
    if item.element is not None:
        out = {"element": item.element}
        if item.size is not None:
            out["size"] = item.size
        return out
    return {"command": item.command, "size": item.size}


def _items_key(items):
    return [_item_dict(i) for i in items]


def _group_dict(g, base=None):
    if g.ref is not None:
        out = {"group": g.ref}
        if base is not None:
            if g.label != standard_label(base, g):
                out["label"] = g.label
            if g.items is not None and _items_key(g.items) != _items_key(standard_items(base, g.ref)):
                out["items"] = _items_key(g.items)
    else:
        out = {"id": g.id, "label": g.label, "items": _items_key(g.items)}
    if not g.visible:
        out["visible"] = False
    return out


def _groups_key(groups, base=None):
    return [_group_dict(g, base) for g in groups]


def to_dict(arr, base):
    """Anordnung -> JSON-fähiges dict; ``None``, wenn sie dem Standard entspricht."""
    std = {t.id: t for t in standard(base).tabs}
    tabs = []
    for t in arr.tabs:
        if t.standard:
            out = {"tab": t.id}
            if not t.visible:
                out["visible"] = False
            if t.id in std and _groups_key(t.groups, base) != _groups_key(std[t.id].groups, base):
                out["groups"] = _groups_key(t.groups, base)
        else:
            out = {"id": t.id, "label": t.label, "groups": _groups_key(t.groups, base)}
            if not t.visible:
                out["visible"] = False
        tabs.append(out)
    data = {}
    if tabs != [{"tab": t.id} for t in base.tabs]:
        data["tabs"] = tabs
    known = galleries(base)
    gals = {gid: list(ids) for gid, ids in sorted(arr.galleries.items())
            if gid in known and list(ids) != [c.id for c in known[gid].gallery.items]}
    if gals:
        data["galleries"] = gals
    known_menus = menus(base)
    drops = {key: list(ids) for key, ids in sorted(arr.menus.items())
             if key in known_menus and list(ids) != standard_menu_ids(base, key)}
    if drops:
        data["menus"] = drops
    removed = effective_removed(arr)
    if removed:
        data["removed"] = sorted(removed)
    return data or None


def is_standard(arr, base):
    return to_dict(arr, base) is None


# Anwenden
def _subst(item, m):
    """Befehle in einem Ribbon-Objekt ersetzen (angepasste Galerien)."""
    rep = dataclasses.replace
    if isinstance(item, Command):
        return m.get(item.id, item)
    if isinstance(item, CommandRef):
        return rep(item, command=_subst(item.command, m))
    if isinstance(item, Split):
        return rep(item, command=_subst(item.command, m), items=tuple(_subst(i, m) for i in item.items))
    if isinstance(item, (Menu, SubMenu)):
        return rep(item, items=tuple(_subst(i, m) for i in item.items),
                   gallery=_subst(item.gallery, m) if item.gallery is not None else None)
    if isinstance(item, Row):
        return rep(item, commands=tuple(_subst(c, m) for c in item.commands))
    if isinstance(item, Group):
        return rep(item, elements=tuple(_subst(e, m) for e in item.elements),
                   launcher=_subst(item.launcher, m) if item.launcher is not None else None)
    return item


def _gallery_commands(base, arr):
    """Galerie-Befehle mit den Einträgen der Anordnung: ID -> Command."""
    known = galleries(base)
    replaced = {}
    for gid, ids in arr.galleries.items():
        cmd = known.get(gid)
        items = tuple(base.commands[c] for c in ids if c in base.commands)
        if cmd is None or (not items and cmd.gallery.display == "ribbon"):
            continue
        replaced[gid] = dataclasses.replace(cmd, gallery=dataclasses.replace(cmd.gallery, items=items))
    return replaced


def _elements(base, items, menus_=None):
    out = []
    for item in items:
        element = item_element(base, item)
        if element is not None and menus_ and item.element in menus_:
            element = _with_menu(base, element, menus_[item.element])
        if element is not None:
            out.append(element)
    return tuple(out)


def apply(base, arr):
    """Wirksamer Ribbon: Definition mit Anordnung des Nutzers.

    Ohne sichtbaren Haupt-Tab bleibt es bei der Definition (``problems``
    verhindert das Speichern einer solchen Anordnung). Eine geleerte
    persönliche Fassung einer Gruppe der Definition erscheint nicht.
    """
    if arr is None or is_standard(arr, base):
        return base
    if problems(arr):
        return base
    commands = dict(base.commands)
    replaced = _gallery_commands(base, arr)
    commands.update(replaced)
    commands.update(own_commands(base, arr))
    std_groups = standard_groups(base)
    tabs = []
    for t in arr.tabs:
        if not t.visible:
            continue
        groups, seen = [], set()
        for g in t.groups:
            if not g.visible:
                continue
            if g.ref is not None:
                if g.ref not in std_groups:
                    continue
                group = std_groups[g.ref][1]
                if g.items is not None:
                    group = dataclasses.replace(group, elements=_elements(base, g.items, arr.menus))
                elif arr.menus:
                    keys = element_index(base)[1].get(g.ref, ())
                    group = dataclasses.replace(group, elements=tuple(
                        _with_menu(base, e, arr.menus[k]) if k in arr.menus else e
                        for e, k in zip(group.elements, keys)))
                if g.label != group.label:
                    group = dataclasses.replace(group, label=g.label)
            else:
                group = Group(id=g.id, label=g.label, elements=_elements(base, g.items, arr.menus))
            if g.ref is not None and g.items is not None and not group.elements:
                continue   # geleerte persönliche Fassung
            if group.id in seen:
                # Gleiche ID wie eine andere Gruppe im Tab (z. B. aus einem anderen Tab): eindeutig machen
                stem = "%s_%s" % (g.home_tab or t.id, group.id)
                gid, n = stem, 2
                while gid in seen:
                    gid, n = "%s_%d" % (stem, n), n + 1
                group = dataclasses.replace(group, id=gid)
            if replaced:
                group = _subst(group, replaced)
            seen.add(group.id)
            groups.append(group)
        if t.standard:
            tabs.append(dataclasses.replace(base.tab(t.id), groups=tuple(groups)))
        else:
            tabs.append(Tab(id=t.id, label=t.label, groups=tuple(groups)))
    tabs = [t for t in tabs if not t.contextual] + [t for t in tabs if t.contextual]
    return Ribbon(tabs=tuple(tabs), commands=commands, quick_access=base.quick_access,
                  hide_toolbars=base.hide_toolbars, extensions=base.extensions)


# Prüfen
def problems(arr):
    """Gründe, warum sich die Anordnung nicht speichern lässt (leer = in Ordnung)."""
    out = []
    if not any(t.visible and not t.contextual for t in arr.tabs):
        out.append(tr("At least one main tab must stay visible."))
    for t in arr.tabs:
        if not t.standard and not t.label.strip():
            out.append(tr("A custom tab has no label."))
        for g in t.groups:
            if not g.label.strip():
                out.append(tr("A group in “%s” has no label.") % t.label)
    return out


def drop_empty_groups(arr):
    """Leere eigene Gruppen verwerfen (beim Speichern). -> Beschriftungen der verworfenen."""
    dropped = []
    for t in arr.tabs:
        keep = []
        for g in t.groups:
            if g.custom and not g.items:
                dropped.append(g.label)
            else:
                keep.append(g)
        t.groups[:] = keep
    return dropped


# Bearbeiten
def new_id(prefix, taken):
    n = 1
    while "%s%d" % (prefix, n) in taken:
        n += 1
    return "%s%d" % (prefix, n)


def _taken(arr, base):
    return arr.ids() | {t.id for t in base.tabs}


def new_tab(arr, base, after=None, label=NEW_TAB_LABEL):
    """Eigenen Tab anlegen, hinter dem Tab ``after`` (Index) bzw. hinter dem letzten Haupt-Tab."""
    entry = TabEntry(id=new_id(CUSTOM_TAB_PREFIX, _taken(arr, base)), label=label)
    main = [i for i, t in enumerate(arr.tabs) if not t.contextual]
    if after is None or after >= len(arr.tabs) or arr.tabs[after].contextual:
        after = main[-1] if main else -1
    arr.tabs.insert(after + 1, entry)
    return entry


def new_group(arr, base, tab, after=None, label=NEW_GROUP_LABEL):
    """Eigene Gruppe im Tab anlegen, hinter der Gruppe ``after`` (Index) bzw. am Ende."""
    entry = GroupEntry(id=new_id(CUSTOM_GROUP_PREFIX, _taken(arr, base)), label=label)
    index = len(tab.groups) if after is None else after + 1
    tab.groups.insert(index, entry)
    return entry


def add_group_ref(tab, base, ref, after=None):
    """Gruppe der Definition in den Tab einfügen. None, wenn sie schon dort steht.

    Steht sie ausgeblendet an ihrem eigenen Platz, wird sie wieder eingeblendet.
    """
    std = standard_groups(base)
    if ref not in std:
        raise KeyError(ref)
    for g in tab.groups:
        if g.ref == ref:
            if not g.visible:
                g.visible = True
                return g
            return None
    entry = _std_group(*std[ref])
    tab.groups.insert(len(tab.groups) if after is None else after + 1, entry)
    return entry


def default_size(command):
    """Größe beim Hinzufügen: Steuerelemente mittel (Feld mit Beschriftung), sonst groß."""
    return "medium" if command.kind == "control" and command.gallery is None else "large"


def add_command(group, command_id, size="large", after=None, base=None):
    """Befehl in die Gruppe einfügen. Gruppen der Definition brauchen ``base`` (persönliche Fassung)."""
    if not group.custom:
        if base is None:
            raise ValueError(tr("Commands in groups of the definition need the definition"))
        make_personal(base, group)
    item = ItemEntry(command_id, size if size in SIZES else "large")
    group.items.insert(len(group.items) if after is None else after + 1, item)
    return item


def present_ids(arr):
    """IDs der vorhandenen Tabs und Verweise der Gruppen an ihrem eigenen Platz."""
    out = set()
    for t in arr.tabs:
        out.add(t.id)
        out.update(g.ref for g in t.groups if t.is_home(g))
    return out


def effective_removed(arr):
    """Gelöschte Einträge, die nicht (wieder) vorhanden sind."""
    return set(arr.removed) - present_ids(arr)


def prune_removed(arr):
    """Wieder Eingefügtes aus ``removed`` nehmen (z. B. Gruppe zurück in ihren Tab)."""
    arr.removed = effective_removed(arr)


def is_last_main_tab(arr, tab):
    return not tab.contextual and not any(t is not tab and not t.contextual for t in arr.tabs)


def can_remove_tab(tab, arr=None):
    """Kontext-Tabs der Definition nur ausblenden; mindestens ein Haupt-Tab bleibt."""
    if tab.standard and tab.contextual:
        return False
    return arr is None or not is_last_main_tab(arr, tab)


def can_remove_group(tab, group):
    """Jede Gruppe lässt sich löschen (Gruppen der Definition an ihrem Platz über ``removed``)."""
    return True


def remove_tab(arr, tab):
    if not can_remove_tab(tab, arr):
        if tab.contextual:
            raise ValueError(tr("Contextual tabs of the definition can only be hidden."))
        raise ValueError(tr("At least one main tab must remain."))
    arr.tabs.remove(tab)
    if tab.standard:
        arr.removed.add(tab.id)


def remove_group(tab, group, arr=None):
    """Gruppe aus dem Tab löschen. Gruppen der Definition an ihrem Platz brauchen ``arr``."""
    if tab.is_home(group):
        if arr is None:
            raise ValueError(tr("Deleting a group of the definition needs the arrangement"))
        arr.removed.add(group.ref)
    tab.groups.remove(group)


def keytips_without_tabs(keytips, tab_ids):
    """Eigene Kürzel ohne die der Tabs ``tab_ids`` (``tab:<id>`` und ``<id>/<befehl>``)."""
    tab_ids = set(tab_ids)
    return {k: v for k, v in keytips.items()
            if not (k.startswith("tab:") and k[4:] in tab_ids) and k.split("/", 1)[0] not in tab_ids}


def removed_tabs(arr, base):
    """Gelöschte Haupt-Tabs der Definition (zum Wiederherstellen), in Reihenfolge der Definition."""
    gone = effective_removed(arr)
    return [t for t in base.tabs if t.id in gone and not t.contextual]


def restore_tab(arr, base, tab_id):
    """Gelöschten Tab der Definition wiederherstellen (mit allen Gruppen, wie in der Definition).

    Er kommt hinter den nächsten vorhandenen Tab, der in der Definition vor ihm steht.
    """
    base_tab = base.tab(tab_id)
    if tab_id in {t.id for t in arr.tabs}:
        raise ValueError(tr("The tab “%s” is not deleted.") % base_tab.label)
    arr.removed.discard(tab_id)
    arr.removed -= {r for r in arr.removed if r.startswith(tab_id + "/")}
    order = [t.id for t in base.tabs]
    mine = order.index(tab_id)
    pos = 0
    for i, t in enumerate(arr.tabs):
        if t.contextual:
            break
        if t.standard and t.id in order and order.index(t.id) < mine:
            pos = i + 1
    entry = _std_tab(base_tab)
    arr.tabs.insert(pos, entry)
    return entry


def move_tab(arr, index, delta):
    """Tab verschieben (Haupt-Tabs nur unter Haupt-Tabs, Kontext-Tabs unter Kontext-Tabs).

    Neuer Index oder None, wenn es nicht weiter geht.
    """
    target = index + delta
    if not 0 <= target < len(arr.tabs) or arr.tabs[target].contextual != arr.tabs[index].contextual:
        return None
    arr.tabs[index], arr.tabs[target] = arr.tabs[target], arr.tabs[index]
    return target


def move_in_list(items, index, delta):
    target = index + delta
    if not 0 <= target < len(items):
        return None
    items[index], items[target] = items[target], items[index]
    return target


# Dateien zum Teilen
def window_part(layout=None, quick_access=None, keytips=None):
    """Anpassung eines Fensters: Tabs und Gruppen, Schnellzugriff, eigene Kürzel."""
    return {"layout": layout or {},
            "quick_access": list(quick_access) if quick_access is not None else None,
            "keytips": dict(sorted((keytips or {}).items()))}


def make_bundle(layout, quick_access=None, keytips=None, name=None, layout_window=None, shortcuts=None):
    """Anordnung zum Speichern oder Teilen: Anpassung, Schnellzugriff, eigene Kürzel.

    ``quick_access``: Liste der Befehls-IDs oder None (Standard der Definition).
    ``layout_window``: Anpassung des Layout-Fensters (``window_part``) oder None.
    ``shortcuts``: Tastenkürzel, die vom Standard abweichen ({Schlüssel der QGIS-Einstellung: Kürzel}) oder None.
    Sie gelten in ganz QGIS; beim Laden fragt der Ribbon, bevor er sie übernimmt.
    """
    data = {"format": FORMAT, "version": VERSION}
    if name:
        data["name"] = name
    data.update(window_part(layout, quick_access, keytips))
    if layout_window is not None:
        data[LAYOUT_WINDOW] = layout_window
    if shortcuts is not None:
        data[SHORTCUTS] = dict(sorted(shortcuts.items()))
    return data


def same_bundle(a, b):
    """Gleiche Anordnung (ohne Name und Formatversion; Format 1 = Format 2 ohne Neuerungen).

    Anordnungen aus der Zeit vor dem Layout-Fenster sagen darüber nichts aus: Dieser Teil
    zählt nur, wenn beide ihn haben.
    """
    def strip(data):
        out = dict(data)
        out.pop("name", None)
        out.pop("version", None)
        for part in (LAYOUT_WINDOW, SHORTCUTS):
            if part not in a or part not in b:
                out.pop(part, None)
        return out
    return strip(a) == strip(b)


@dataclass
class Bundle:
    layout: Optional[dict]
    quick_access: Optional[List[str]]
    keytips: Dict[str, str]
    name: Optional[str] = None
    layout_window: Optional["Bundle"] = None
    shortcuts: Optional[Dict[str, str]] = None


def _read_part(data):
    layout = data.get("layout")
    qat = data.get("quick_access")
    if qat is not None:
        qat = [str(c) for c in qat] if isinstance(qat, list) else None
    keytips = data.get("keytips")
    keytips = ({str(k): str(v) for k, v in keytips.items()} if isinstance(keytips, dict) else {})
    return Bundle(layout=layout if isinstance(layout, dict) and layout else None, quick_access=qat, keytips=keytips)


def read_bundle(data):
    """Datei-Inhalt (dict) -> ``Bundle``. Löst ``BundleError`` aus, wenn es keine Anordnung ist."""
    if not isinstance(data, dict) or data.get("format") != FORMAT:
        raise BundleError(tr("Not a ribbon arrangement"))
    if data.get("version") not in READ_VERSIONS:
        raise BundleError(tr("Version %r is not supported (expected %s)")
                          % (data.get("version"), tr(" or ").join(str(v) for v in READ_VERSIONS)))
    bundle = _read_part(data)
    bundle.name = data.get("name") if isinstance(data.get("name"), str) else None
    part = data.get(LAYOUT_WINDOW)
    bundle.layout_window = _read_part(part) if isinstance(part, dict) else None
    keys = data.get(SHORTCUTS)
    bundle.shortcuts = {str(k): str(v) for k, v in keys.items()} if isinstance(keys, dict) else None
    return bundle
