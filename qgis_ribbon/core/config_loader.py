"""Ribbon-Definition (YAML) laden und prüfen (ohne qgis-Imports).

``parse(data)`` wandelt das geladene YAML (dict) in das Modell aus
``core.model`` um und sammelt dabei alle Fehler. Bei Fehlern wird
``ConfigError`` mit der vollständigen Liste ausgelöst, damit eine kaputte
Konfiguration auf einen Blick korrigiert werden kann.

Das gelesene YAML läuft über ``kit.yaml_cache`` (Zwischenspeicher).
"""

import dataclasses
import io
import os
import re

from ..kit import yaml_cache
from .conditions import CONDITIONS, EVENTS
from .inventory import DESIGNER_EDIT_ROLES, REQUIRED_PARAMS, SOURCE_TYPES
from .extensions import DYNAMIC_KINDS
from .model import (BACKSTAGE_KINDS, COMMAND_KINDS, GALLERY_DISPLAYS, ICON_STATES, SIZES, Backstage, BackstagePage,
                    Command, CommandRef, ExtensionSources, Gallery, Group, Menu, Ribbon, Row, Source, Split,
                    SubMenu, Tab)
from ..kit.i18n import tr

SCHEMA_VERSION = 1
DEFAULT_CONFIG = os.path.join(os.path.dirname(os.path.dirname(__file__)), "config",
                              "ribbon_arcgis.yaml")
LAYOUT_CONFIG = os.path.join(os.path.dirname(DEFAULT_CONFIG), "ribbon_layout.yaml")

ID_PATTERN = re.compile(r"^[a-z][a-z0-9_]*$")
MAX_MENU_DEPTH = 3

_TOP_KEYS = {"version", "hide_toolbars", "quick_access", "tabs", "contextual_tabs", "commands",
             "extensions", "backstage"}
_BACKSTAGE_KEYS = {"label", "pages"}
_BACKSTAGE_PAGE_KEYS = {"id", "label", "kind", "actions"}
_EXTENSION_KEYS = {"menus", "toolbars", "qgis_toolbars", "skip_menus", "hide"}
_COMMAND_KEYS = {"label", "source", "kind", "icon", "enabled_when", "description", "gallery", "qgis_min",
                 "qgis_short", "shortcut"}
_GALLERY_KEYS = {"display", "items", "columns"}
_TAB_KEYS = {"id", "label", "groups", "activate_on", "dynamic", "visible_when"}
_CONTEXT_TAB_KEYS = (_TAB_KEYS - {"dynamic"}) | {"context"}
_GROUP_KEYS = {"id", "label", "items", "launcher"}
_ELEMENT_KEYS = {
    "command": {"command", "size"},
    "split": {"split", "items", "size", "label"},
    "menu": {"menu", "items", "size", "icon", "gallery", "key", "icon_state"},
    "row": {"row"},
}
_SUBMENU_KEYS = {"menu", "items", "icon", "gallery", "key"}
# Optionale Parameter je Quelltyp (Pflichtparameter: core.inventory)
_OPTIONAL_PARAMS = {"iface_method": {"args"}, "dock": {"modus"}, "custom": {"args"},
                    "designer_item": {"group", "index", "submenu"}}
# Dock: umschalten (Standard, Button zeigt Sichtbarkeit) oder nur zeigen
DOCK_MODES = ("umschalten", "zeigen")


class ConfigError(Exception):
    def __init__(self, errors):
        Exception.__init__(self, tr("Ribbon definition has errors:\n- ") + "\n- ".join(errors))
        self.errors = list(errors)


class _Parser(object):
    def __init__(self, qgis_version=None):
        self.qgis_version = qgis_version  # None: alle Befehle behalten (Prüfung ohne QGIS)
        self.errors = []
        self.commands = {}
        self.broken = set()  # fehlerhafte Befehle, nicht noch einmal als fehlend melden

    def err(self, path, msg):
        self.errors.append("%s: %s" % (path, msg))

    def _keys(self, obj, allowed, path):
        for k in sorted(set(obj) - allowed, key=str):
            self.err(path, tr("unknown key %r") % k)

    def _text(self, obj, key, path, required=True):
        value = obj.get(key)
        if value is None:
            if required:
                self.err(path, tr("%s is missing") % key)
            return None
        if not isinstance(value, str) or not value.strip():
            self.err(path, tr("%s must be a non-empty text") % key)
            return None
        return value

    def _names(self, obj, key, path, known, what, required=False):
        """Liste von Bedingungen oder Ereignissen; unbekannte Namen sind Fehler."""
        names = self._list(obj, key, path, required=required)
        for n in names:
            if not isinstance(n, str) or n not in known:
                self.err(path, tr("%s %r unknown (known: %s)") % (what, n, ", ".join(sorted(known))))
        if required and not names and key in obj:
            self.err(path, tr("%s must not be empty") % key)
        return tuple(n for n in names if isinstance(n, str) and n in known)

    def _list(self, obj, key, path, required=True):
        value = obj.get(key)
        if value is None:
            if required:
                self.err(path, tr("%s is missing") % key)
            return []
        if not isinstance(value, list):
            self.err(path, tr("%s must be a list") % key)
            return []
        return value

    # Quellen und Befehle
    def source(self, raw, path):
        if not isinstance(raw, dict):
            self.err(path, tr("source must be an object"))
            return None
        stype = raw.get("type")
        if stype not in SOURCE_TYPES:
            self.err(path, tr("source type %r unknown (allowed: %s)") % (stype, ", ".join(SOURCE_TYPES)))
            return None
        required = set(REQUIRED_PARAMS[stype])
        allowed = required | _OPTIONAL_PARAMS.get(stype, set()) | {"type"}
        self._keys(raw, allowed, path)
        ok = True
        for name in sorted(required):
            value = raw.get(name)
            if not isinstance(value, str) or not value:
                self.err(path, tr("%s needs %s (text)") % (stype, name))
                ok = False
        if "args" in raw and not isinstance(raw["args"], list):
            self.err(path, tr("args must be a list"))
            ok = False
        if "modus" in raw and raw["modus"] not in DOCK_MODES:
            self.err(path, tr("modus %r unknown (allowed: %s)") % (raw["modus"], ", ".join(DOCK_MODES)))
            ok = False
        if stype == "designer_edit" and raw.get("role") not in DESIGNER_EDIT_ROLES:
            self.err(path, tr("role %r unknown (allowed: %s)") % (raw.get("role"), ", ".join(DESIGNER_EDIT_ROLES)))
            ok = False
        index = raw.get("index", 0)
        if stype == "designer_item" and (not isinstance(index, int) or isinstance(index, bool) or index < 0):
            self.err(path, tr("index must be an integer of at least 0"))
            ok = False
        if not ok:
            return None
        return Source(stype, {k: v for k, v in raw.items() if k != "type"})

    def command(self, cid, raw):
        path = "commands.%s" % cid
        if not isinstance(cid, str) or not ID_PATTERN.match(cid):
            self.err(path, tr("invalid ID (allowed: a-z, 0-9, _)"))
        if not isinstance(raw, dict):
            self.err(path, tr("must be an object"))
            return None
        self._keys(raw, _COMMAND_KEYS, path)
        label = tr(self._text(raw, "label", path))
        src = self.source(raw.get("source"), path + ".source")
        kind = raw.get("kind", "button")
        if kind not in COMMAND_KINDS:
            self.err(path, tr("kind %r unknown (allowed: %s)") % (kind, ", ".join(COMMAND_KINDS)))
            return None
        icon = self._text(raw, "icon", path, required=False)
        description = tr(self._text(raw, "description", path, required=False))
        qgis_short = tr(self._text(raw, "qgis_short", path, required=False))
        enabled_when = self._names(raw, "enabled_when", path, CONDITIONS, tr("Condition"))
        if "gallery" in raw and kind != "control":
            self.err(path, tr("gallery only on controls (kind: control)"))
        shortcut = self._text(raw, "shortcut", path, required=False)
        if shortcut is not None and src is not None and src.type != "custom":
            self.err(path, tr("shortcut only for own commands (source custom); QGIS actions keep their QGIS shortcut"))
            shortcut = None
        qgis_min = raw.get("qgis_min")
        if qgis_min is not None and (type(qgis_min) is not int or qgis_min <= 0):
            self.err(path, tr("qgis_min must be a version number like 40000"))
        if label is None or src is None:
            return None
        return Command(id=cid, label=label, source=src, kind=kind, icon=icon,
                       enabled_when=enabled_when, description=description, qgis_min=qgis_min,
                       qgis_short=qgis_short, shortcut=shortcut)

    def gallery_spec(self, cmd, raw):
        """Galerie eines Steuerelements; Einträge verweisen auf andere Befehle."""
        path = "commands.%s.gallery" % cmd.id
        if not isinstance(raw, dict):
            self.err(path, tr("must be an object"))
            return cmd
        self._keys(raw, _GALLERY_KEYS, path)
        display = raw.get("display", "dropdown")
        if display not in GALLERY_DISPLAYS:
            self.err(path, tr("display %r unknown (allowed: %s)") % (display, ", ".join(GALLERY_DISPLAYS)))
            display = "dropdown"
        columns = raw.get("columns", 4)
        if not isinstance(columns, int) or isinstance(columns, bool) or columns < 1:
            self.err(path, tr("columns must be an integer of at least 1"))
            columns = 4
        items = []
        for i, cid in enumerate(self._list(raw, "items", path, required=False)):
            p = "%s.items[%d]" % (path, i)
            item = self.ref(cid, p)
            if item is None:
                continue
            if item.kind == "control":
                self.err(p, tr("gallery item %r must not be a control") % item.id)
                continue
            items.append(item)
        if display == "ribbon" and not items:
            self.err(path, tr("display ribbon needs fixed items (items)"))
        return dataclasses.replace(cmd, gallery=Gallery(items=tuple(items), display=display,
                                                        columns=columns))

    def ref(self, cid, path, entry=False):
        """Befehl zu ``cid``. ``entry``: Eintrag eines Dropdowns (darf ``qgis_min`` haben)."""
        if not isinstance(cid, str):
            self.err(path, tr("command ID expected, not %r") % (cid,))
            return None
        cmd = self.commands.get(cid)
        if cmd is None and cid not in self.broken:
            self.err(path, tr("command %r not defined") % cid)
        if cmd is not None and cmd.qgis_min and not entry:
            # Die Standardanordnung bleibt in allen Versionen gleich; in Dropdowns fehlt ein
            # solcher Eintrag in älteren Versionen nur im Menü (``menu_items``)
            self.err(path, tr("command %r has qgis_min and may only stand in the command pool") % cid)
        return cmd

    def _too_new(self, cmd):
        """Befehl erst ab einer neueren QGIS-Version (fehlt dann auch in ``commands``)."""
        return bool(cmd.qgis_min and self.qgis_version is not None and self.qgis_version < cmd.qgis_min)

    def _size(self, raw, path):
        size = raw.get("size", "large")
        if size not in SIZES:
            self.err(path, tr("size %r invalid (allowed: %s)") % (size, ", ".join(SIZES)))
            return "large"
        return size

    # Menüs und Elemente
    def menu_items(self, raw_items, path, depth):
        if not raw_items:
            self.err(path, tr("items must not be empty"))
        items = []
        for i, raw in enumerate(raw_items):
            p = "%s[%d]" % (path, i)
            if isinstance(raw, dict):
                sub = self.submenu(raw, p, depth + 1)
                if sub is not None:
                    items.append(sub)
            else:
                cmd = self.ref(raw, p, entry=True)
                if cmd is not None and not self._too_new(cmd):
                    items.append(cmd)
        return tuple(items)

    def _gallery(self, raw, path):
        if "gallery" not in raw:
            return None
        cmd = self.ref(raw["gallery"], path + ".gallery")
        if cmd is not None and cmd.kind != "control":
            self.err(path, tr("gallery %r must be a control (kind: control)") % cmd.id)
        return cmd

    def submenu(self, raw, path, depth):
        if "menu" not in raw:
            self.err(path, tr("submenu needs menu (label)"))
            return None
        self._keys(raw, _SUBMENU_KEYS, path)
        if depth > MAX_MENU_DEPTH:
            self.err(path, tr("menus at most %d levels deep") % MAX_MENU_DEPTH)
            return None
        label = self._text(raw, "menu", path)
        items = self.menu_items(self._list(raw, "items", path), path + ".items", depth)
        icon = self._text(raw, "icon", path, required=False)
        gallery = self._gallery(raw, path)
        if label is None:
            return None
        key = self._text(raw, "key", path, required=False) or label
        return SubMenu(label=tr(label), items=items, icon=icon, gallery=gallery, key=key)

    def element(self, raw, path):
        if not isinstance(raw, dict):
            self.err(path, tr("element must be an object"))
            return None
        kinds = [k for k in _ELEMENT_KEYS if k in raw]
        if len(kinds) != 1:
            self.err(path, tr("exactly one of the keys %s expected") % ", ".join(sorted(_ELEMENT_KEYS)))
            return None
        kind = kinds[0]
        self._keys(raw, _ELEMENT_KEYS[kind], path)
        if kind == "command":
            cmd = self.ref(raw["command"], path)
            size = self._size(raw, path)
            return CommandRef(cmd, size) if cmd else None
        if kind == "split":
            cmd = self.ref(raw["split"], path)
            items = self.menu_items(self._list(raw, "items", path), path + ".items", 1)
            label = tr(self._text(raw, "label", path, required=False))
            size = self._size(raw, path)
            return Split(cmd, items, size, label) if cmd else None
        if kind == "menu":
            label = self._text(raw, "menu", path)
            items = self.menu_items(self._list(raw, "items", path), path + ".items", 1)
            icon = self._text(raw, "icon", path, required=False)
            gallery = self._gallery(raw, path)
            size = self._size(raw, path)
            # Schlüssel für Anpassungen: unabhängig von der Sprache
            key = self._text(raw, "key", path, required=False) or label
            icon_state = self._text(raw, "icon_state", path, required=False) or None
            if icon_state not in ICON_STATES:
                self.err(path + ".icon_state", tr("unknown icon state %r") % icon_state)
                icon_state = None
            return Menu(tr(label), items, size, icon, gallery, key, icon_state) if label else None
        ids = self._list(raw, "row", path)
        if not ids:
            self.err(path, tr("row must not be empty"))
        cmds = [self.ref(cid, "%s.row[%d]" % (path, i)) for i, cid in enumerate(ids)]
        return Row(tuple(c for c in cmds if c))

    def group(self, raw, path):
        if not isinstance(raw, dict):
            self.err(path, tr("group must be an object"))
            return None
        self._keys(raw, _GROUP_KEYS, path)
        gid = self._id(raw, path)
        label = tr(self._text(raw, "label", path))
        raw_items = self._list(raw, "items", path)
        if not raw_items:
            self.err(path, tr("items must not be empty"))
        elements = [self.element(e, "%s.items[%d]" % (path, i)) for i, e in enumerate(raw_items)]
        launcher = None
        if "launcher" in raw:
            launcher = self.ref(raw["launcher"], path + ".launcher")
            if launcher is not None and launcher.kind != "button":
                self.err(path, tr("launcher %r must be a button, not a control") % launcher.id)
                launcher = None
        return Group(id=gid or "", label=label or "", elements=tuple(e for e in elements if e),
                     launcher=launcher)

    def _id(self, raw, path):
        gid = raw.get("id")
        if not isinstance(gid, str) or not ID_PATTERN.match(gid):
            self.err(path, tr("id missing or invalid (allowed: a-z, 0-9, _)"))
            return None
        return gid

    def tab(self, raw, path, contextual):
        if not isinstance(raw, dict):
            self.err(path, tr("tab must be an object"))
            return None
        self._keys(raw, _CONTEXT_TAB_KEYS if contextual else _TAB_KEYS, path)
        tid = self._id(raw, path)
        label = tr(self._text(raw, "label", path))
        dynamic = raw.get("dynamic")
        if dynamic is not None:
            # Inhalt entsteht zur Laufzeit (core.extensions): keine festen Gruppen
            if dynamic not in DYNAMIC_KINDS:
                self.err(path, tr("dynamic %r unknown (allowed: %s)") % (dynamic, ", ".join(DYNAMIC_KINDS)))
            if raw.get("groups"):
                self.err(path, tr("tab with dynamic has no fixed groups"))
            if tid is None or label is None:
                return None
            return Tab(id=tid, label=label, dynamic=dynamic if dynamic in DYNAMIC_KINDS else None)
        context = tr(self._text(raw, "context", path)) if contextual else None
        visible_when = self._names(raw, "visible_when", path, CONDITIONS, tr("Condition"), required=contextual)
        raw_groups = self._list(raw, "groups", path)
        if not raw_groups:
            self.err(path, tr("groups must not be empty"))
        groups = [self.group(g, "%s.groups[%d]" % (path, i)) for i, g in enumerate(raw_groups)]
        groups = tuple(g for g in groups if g)
        seen = set()
        for g in groups:
            if g.id in seen:
                self.err(path, tr("group ID %r duplicated") % g.id)
            seen.add(g.id)
        activate_on = self._names(raw, "activate_on", path, EVENTS, tr("Event"))
        if tid is None or label is None:
            return None
        return Tab(id=tid, label=label, groups=groups, context=context,
                   visible_when=visible_when, activate_on=activate_on)

    def ribbon(self, data):
        if not isinstance(data, dict):
            raise ConfigError([tr("root must be an object")])
        self._keys(data, _TOP_KEYS, tr("root"))
        if data.get("version") != SCHEMA_VERSION:
            self.err("version", tr("expected %d, found %r") % (SCHEMA_VERSION, data.get("version")))
        raw_cmds = data.get("commands")
        if not isinstance(raw_cmds, dict) or not raw_cmds:
            self.err("commands", tr("missing or empty"))
            raw_cmds = {}
        for cid, raw in raw_cmds.items():
            cmd = self.command(cid, raw)
            if cmd is not None:
                self.commands[cid] = cmd
        self.broken = set(raw_cmds) - set(self.commands)
        # Zweiter Durchgang: Galerien verweisen auf andere Befehle
        for cid, raw in raw_cmds.items():
            cmd = self.commands.get(cid)
            if cmd is not None and cmd.kind == "control" and "gallery" in raw:
                self.commands[cid] = self.gallery_spec(self.commands[cid], raw["gallery"])

        tabs = []
        for key, contextual in (("tabs", False), ("contextual_tabs", True)):
            for i, raw in enumerate(self._list(data, key, key, required=not contextual)):
                t = self.tab(raw, "%s[%d]" % (key, i), contextual)
                if t is not None:
                    tabs.append(t)
        if not any(not t.contextual for t in tabs):
            self.err("tabs", tr("at least one main tab required"))
        seen = set()
        for t in tabs:
            if t.id in seen:
                self.err("tabs", tr("tab ID %r duplicated") % t.id)
            seen.add(t.id)

        qat = []
        for i, cid in enumerate(self._list(data, "quick_access", "quick_access", required=False)):
            cmd = self.ref(cid, "quick_access[%d]" % i)
            if cmd is not None:
                qat.append(cmd)
        hide = self._list(data, "hide_toolbars", "hide_toolbars", required=False)
        for i, name in enumerate(hide):
            if not isinstance(name, str) or not name:
                self.err("hide_toolbars[%d]" % i, tr("objectName (text) expected"))
        extensions = self.extensions(data.get("extensions"))
        backstage = self.backstage(data.get("backstage"))
        if sum(1 for t in tabs if t.dynamic) > 1:
            self.err("tabs", tr("at most one tab with dynamic"))

        if self.errors:
            raise ConfigError(self.errors)
        commands = {cid: cmd for cid, cmd in self.commands.items()
                    if self.qgis_version is None or not cmd.qgis_min or self.qgis_version >= cmd.qgis_min}
        return Ribbon(tabs=tuple(tabs), commands=commands,
                      quick_access=tuple(qat),
                      hide_toolbars=tuple(n for n in hide if isinstance(n, str)),
                      extensions=extensions, backstage=backstage)

    def backstage(self, raw):
        """Abschnitt ``backstage``: Seiten der Projektansicht (fehlt er, gibt es den Reiter „Project“ nicht)."""
        if raw is None:
            return None
        if not isinstance(raw, dict):
            self.err("backstage", tr("backstage must be an object"))
            return None
        self._keys(raw, _BACKSTAGE_KEYS, "backstage")
        label = self._text(raw, "label", "backstage")
        pages, seen = [], set()
        raw_pages = self._list(raw, "pages", "backstage")
        if not raw_pages and "pages" in raw:
            self.err("backstage", tr("pages must not be empty"))
        for i, rp in enumerate(raw_pages):
            path = "backstage.pages[%d]" % i
            if not isinstance(rp, dict):
                self.err(path, tr("page must be an object"))
                continue
            self._keys(rp, _BACKSTAGE_PAGE_KEYS, path)
            pid = self._id(rp, path)
            plabel = self._text(rp, "label", path)
            kind = rp.get("kind", "start")
            if kind not in BACKSTAGE_KINDS:
                self.err(path, tr("kind %r unknown (allowed: %s)") % (kind, ", ".join(BACKSTAGE_KINDS)))
            if pid in seen:
                self.err(path, tr("page ID %r duplicated") % pid)
            seen.add(pid)
            actions = [self.ref(cid, "%s.actions[%d]" % (path, k), entry=True)
                       for k, cid in enumerate(self._list(rp, "actions", path, required=False))]
            if pid is not None and plabel is not None:
                # Befehle, die es in dieser QGIS-Version nicht gibt, fehlen auch hier (wie in Menüs)
                keep = tuple(a for a in actions if a is not None and not self._too_new(a))
                pages.append(BackstagePage(id=pid, label=tr(plabel), kind=kind if kind in BACKSTAGE_KINDS else "start",
                                           actions=keep))
        if label is None:
            return None
        return Backstage(label=tr(label), pages=tuple(pages))

    def extensions(self, raw):
        """Abschnitt ``extensions``: wo Plugins ihre Aktionen ablegen."""
        if raw is None:
            return ExtensionSources()
        if not isinstance(raw, dict):
            self.err("extensions", tr("must be an object"))
            return ExtensionSources()
        self._keys(raw, _EXTENSION_KEYS, "extensions")
        lists = {}
        for key in ("menus", "toolbars", "qgis_toolbars", "skip_menus"):
            names = self._list(raw, key, "extensions", required=False)
            for i, name in enumerate(names):
                if not isinstance(name, str) or not name:
                    self.err("extensions.%s[%d]" % (key, i), tr("objectName (text) expected"))
            lists[key] = tuple(n for n in names if isinstance(n, str) and n)
        hide = raw.get("hide", True)
        if not isinstance(hide, bool):
            self.err("extensions.hide", tr("true or false expected"))
            hide = True
        return ExtensionSources(hide=hide, **lists)


def parse(data, qgis_version=None):
    """Geladenes YAML (dict) -> ``Ribbon``. Löst ``ConfigError`` aus.

    ``qgis_version`` (wie ``Qgis.QGIS_VERSION_INT``): Befehle mit höherem
    ``qgis_min`` fehlen im Ergebnis; ohne Angabe bleiben alle.
    """
    return _Parser(qgis_version).ribbon(data)


def read_yaml(path):
    """YAML-Datei als Python-Daten. Braucht PyYAML (in QGIS enthalten)."""
    import yaml

    with io.open(path, encoding="utf-8") as fh:
        try:
            return yaml_cache.safe_load(fh)
        except yaml.YAMLError as exc:
            raise ConfigError([tr("YAML not readable: %s") % exc])


def load(path=DEFAULT_CONFIG, cache_dir=None, qgis_version=None):
    """YAML-Datei laden und prüfen (über den Zwischenspeicher, falls eingerichtet)."""
    return parse(yaml_cache.load(path, read_yaml, cache_dir), qgis_version)
