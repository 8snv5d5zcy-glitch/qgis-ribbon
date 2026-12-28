"""Tastenkürzel aller Befehle als Tabelle: Einträge, Schreibweise, Konflikte, Filter (ohne qgis-Imports).

Die Kürzel gehören QGIS (Kürzelverwaltung, ``QgsShortcutsManager``). Der Ribbon liest sie live und
schreibt über dieselbe Verwaltung zurück; eine eigene Speicherung gibt es nicht. Dieses Modul
rechnet nur auf den gelesenen Einträgen.

Kürzel stehen portabel wie ``QKeySequence.PortableText`` (``"Ctrl+Shift+S"``, Folgen mit
``", "``). ``normalize`` vereinheitlicht Schreibweisen aus Dateien und Eingaben.

Konflikte (``conflicts``): Qt löst bei zwei aktiven Aktionen mit gleichem Kürzel im selben Fenster
keine aus („Ambiguous shortcut overload“). Stufen:

- ``HARD``: gleiches Fenster, beide im selben Kontext (oder beide immer) aktiv; dazu eine Folge, die
  mit einem anderen Kürzel beginnt (Qt wartet dann auf die nächste Taste).
- ``CONTEXT``: gleiches Fenster, eines wirkt nur in einem Kontext (z. B. Georeferenzieren): Konflikt
  nur dort.
- kein Konflikt: verschiedene Fenster (Hauptfenster, Layout-Fenster) oder zwei verschiedene Kontexte.
"""

from collections import namedtuple

from ..kit.i18n import tr

WINDOW_MAIN = "main"
WINDOW_LAYOUT = "layout"
CONTEXT_GEOREF = "georef"

HARD = "hard"
CONTEXT = "context"

ORIGIN_QGIS = "qgis"
ORIGIN_PLUGIN = "plugin"
ORIGIN_RIBBON = "ribbon"

# Filter der Tabelle
SHOW_ALL = "all"
SHOW_ASSIGNED = "assigned"
SHOW_RIBBON = "ribbon"
SHOW_CONFLICTS = "conflicts"
SHOW_CHANGED = "changed"

MODIFIERS = ("Ctrl", "Alt", "Shift", "Meta")
_ALIASES = {
    "ctrl": "Ctrl", "control": "Ctrl", "strg": "Ctrl", "cmd": "Ctrl", "command": "Ctrl",
    "alt": "Alt", "option": "Alt", "opt": "Alt",
    "shift": "Shift", "umschalt": "Shift", "umschalttaste": "Shift",
    "meta": "Meta", "win": "Meta", "super": "Meta",
}
_KEY_ALIASES = {
    "entf": "Del", "delete": "Del", "einfg": "Ins", "insert": "Ins", "esc": "Esc", "escape": "Esc",
    "eingabe": "Return", "enter": "Enter", "return": "Return", "leertaste": "Space", "space": "Space",
    "backspace": "Backspace", "tab": "Tab", "pos1": "Home", "home": "Home",
    "ende": "End", "end": "End", "bild auf": "PgUp", "pgup": "PgUp", "bild ab": "PgDown", "pgdown": "PgDown",
    "pfeil links": "Left", "left": "Left", "pfeil rechts": "Right", "right": "Right",
    "pfeil hoch": "Up", "up": "Up", "pfeil runter": "Down", "down": "Down",
}

# Kürzel, die das Betriebssystem belegt (portabel; auf dem Mac ist Ctrl die Befehlstaste)
RESERVED = {
    "mac": ("Ctrl+Q", "Ctrl+F1", "Meta+F1", "Ctrl+H", "Ctrl+M", "Ctrl+Tab", "Ctrl+Space"),
    "other": ("Alt+F4", "Ctrl+Alt+Del", "Meta+L", "Meta+D", "Meta+E", "Meta+R", "Alt+Tab"),
}

# Ein Befehl mit Kürzel (oder ohne). ``key``: eindeutig je Fenster (Schlüssel der QGIS-Einstellung, sonst
# objectName). ``sequence``/``default``: wirksames und Standard-Kürzel (portabel, leer = keins). ``origin``:
# QGIS, Plugin oder Ribbon; ``owner``: Name des Plugins. ``place``: Ort im Ribbon („Bearbeiten › Auswahl“),
# leer, wenn nicht im Ribbon. ``context``: leer = immer aktiv, sonst z. B. ``georef``. ``command_id``: Befehl
# des Ribbons (falls einer).
Entry = namedtuple("Entry", "key label sequence default origin owner place window context command_id")
Entry.__new__.__defaults__ = ("", "", "", "", ORIGIN_QGIS, "", "", WINDOW_MAIN, "", "")


def _key_part(part):
    low = part.strip().lower()
    if low in _KEY_ALIASES:
        return _KEY_ALIASES[low]
    text = part.strip()
    if len(text) == 1:
        return text.upper()
    if low.startswith("f") and low[1:].isdigit():
        return "F" + low[1:]
    return text[:1].upper() + text[1:]


def _chord(text):
    text = text.strip()
    if not text:
        return ""
    if text.endswith("++"):          # die Plustaste selbst
        parts, last = text[:-2].split("+"), "+"
    else:
        parts = text.split("+")
        last = parts.pop()
    mods = set()
    for p in parts:
        name = _ALIASES.get(p.strip().lower())
        if name is None:
            return None
        mods.add(name)
    if not last.strip() and last != "+":
        return None
    return "+".join([m for m in MODIFIERS if m in mods] + [_key_part(last) if last != "+" else "+"])


def normalize(sequence):
    """Kürzel in einheitlicher portabler Schreibweise; ``""`` für leer, ``None`` für unlesbar.

    Folgen trennt ``", "`` (wie Qt); ein Komma ohne Leerzeichen gehört zur Taste (``Ctrl+,``)."""
    text = "" if sequence is None else str(sequence).strip()
    if not text:
        return ""
    out = []
    for part in text.split(", "):
        n = _chord(part)
        if n is None or not n:
            return None
        out.append(n)
    return ", ".join(out)


def chords(sequence):
    n = normalize(sequence)
    return tuple(n.split(", ")) if n else ()


def single_key(sequence):
    """Einzelne Taste ohne Strg/Alt/Meta (wirkt nicht, solange ein Textfeld den Fokus hat)."""
    parts = chords(sequence)
    if len(parts) != 1:
        return False
    mods = parts[0].split("+")[:-1]
    return not any(m in ("Ctrl", "Alt", "Meta") for m in mods)


def reserved(sequence, mac=False):
    n = normalize(sequence)
    return bool(n) and n in RESERVED["mac" if mac else "other"]


def _context_clash(a, b):
    """Stufe eines Konflikts zweier Einträge mit gleichem Fenster und Kürzel, oder None."""
    if a.context == b.context:
        return HARD
    if not a.context or not b.context:
        return CONTEXT
    return None


def conflicts(entries):
    """{Schlüssel: [(anderer Schlüssel, Stufe)]} für alle Einträge mit Konflikt."""
    out = {}
    by_window = {}
    for e in entries:
        seq = chords(e.sequence)
        if seq:
            by_window.setdefault(e.window, []).append((seq, e))
    for items in by_window.values():
        n = len(items)
        for i in range(n):
            sa, a = items[i]
            for j in range(i + 1, n):
                sb, b = items[j]
                if a.key == b.key:
                    continue
                short, long_ = (sa, sb) if len(sa) <= len(sb) else (sb, sa)
                if long_[:len(short)] != short:
                    continue
                level = _context_clash(a, b) if sa == sb else (HARD if _context_clash(a, b) else None)
                if level is None:
                    continue
                out.setdefault(a.key, []).append((b.key, level))
                out.setdefault(b.key, []).append((a.key, level))
    return out


def worst(found):
    """Schwerste Stufe einer Konfliktliste (``HARD`` vor ``CONTEXT``), oder None."""
    levels = {level for _k, level in found or ()}
    return HARD if HARD in levels else (CONTEXT if CONTEXT in levels else None)


def clashes_with(entries, key, sequence, window=WINDOW_MAIN, context=""):
    """Einträge, mit denen ``sequence`` für ``key`` kollidieren würde: [(Eintrag, Stufe)]."""
    probe = Entry(key=key, sequence=sequence, window=window, context=context)
    others = [e for e in entries if e.key != key]
    found = conflicts(others + [probe]).get(key, [])
    index = {e.key: e for e in others}
    return [(index[k], level) for k, level in found if k in index]


def with_changes(entries, pending):
    """Einträge mit noch nicht gespeicherten Änderungen {Schlüssel: Kürzel} (Seite noch nicht mit OK bestätigt)."""
    if not pending:
        return list(entries)
    return [e._replace(sequence=normalize(pending[e.key]) or "") if e.key in pending else e for e in entries]


def check(entries, key, sequence, mac=False):
    """Prüfung eines neuen Kürzels für ``key``: (Fehler oder None, [(Eintrag, Stufe)], Hinweis oder None).

    Fehler: unlesbar oder vom Betriebssystem belegt. Die Liste nennt die Einträge, mit denen es kollidierte.
    Hinweis: Einzeltaste (wirkt nicht in Textfeldern)."""
    seq = normalize(sequence)
    if seq is None:
        return tr("This key combination cannot be used."), [], None
    if not seq:
        return None, [], None
    if reserved(seq, mac):
        return tr("The operating system uses this key combination."), [], None
    own = next((e for e in entries if e.key == key), None)
    window = own.window if own is not None else WINDOW_MAIN
    context = own.context if own is not None else ""
    hits = clashes_with(entries, key, seq, window, context)
    hint = tr("A single key does not work while a text field has the focus.") if single_key(seq) else None
    return None, hits, hint


def changed_map(entries):
    """{Schlüssel: Kürzel} aller Einträge, deren Kürzel vom Standard abweicht (für Anordnungen und Export)."""
    return {e.key: normalize(e.sequence) or "" for e in entries
            if (normalize(e.sequence) or "") != (normalize(e.default) or "")}


def differences(entries, wanted):
    """Was sich ändert, wenn ``wanted`` ({Schlüssel: Kürzel}, nur Abweichungen vom Standard) gelten soll.

    -> [(Eintrag, jetzt, dann)]; Schlüssel aus ``wanted`` ohne Eintrag (Plugin fehlt) fallen weg, Einträge mit
    eigener Belegung, die ``wanted`` nicht nennt, gehen auf ihren Standard zurück."""
    out = []
    for e in entries:
        now = normalize(e.sequence) or ""
        then = normalize(wanted[e.key]) or "" if e.key in wanted else normalize(e.default) or ""
        if now != then:
            out.append((e, now, then))
    return out


# Austausch im Format des QGIS-Dialogs (Einstellungen › Tastaturkürzel › Speichern/Laden)
XML_VERSION = "1.1"


def to_xml(entries, locale="en_US", changed_only=False):
    """XML wie „Speichern“ im QGIS-Dialog: ``<qgsshortcuts>`` mit ``<action name shortcut setting>``."""
    from xml.sax.saxutils import quoteattr
    lines = ["<!DOCTYPE shortcuts>",
             "<qgsshortcuts version=%s locale=%s>" % (quoteattr(XML_VERSION), quoteattr(locale or "en_US"))]
    for e in sorted(entries, key=lambda x: x.key):
        seq = normalize(e.sequence) or ""
        if changed_only and seq == (normalize(e.default) or ""):
            continue
        lines.append("    <action name=%s shortcut=%s setting=%s/>" % (quoteattr(e.label), quoteattr(seq),
                                                                       quoteattr(e.key)))
    lines.append("</qgsshortcuts>")
    return "\n".join(lines) + "\n"


class XmlError(Exception):
    """Datei ist kein Kürzel-Austausch von QGIS."""


def from_xml(text):
    """XML aus dem QGIS-Dialog oder ``to_xml`` -> [(Schlüssel, Name, Kürzel)].

    Ab Version 1.1 trägt jede Zeile den Schlüssel der Einstellung (``setting``); ältere Dateien nur den
    objectName (``name``), er dient dann als Schlüssel. Kürzel stehen dort in der Schreibweise der Oberfläche
    (``Strg+S``) und werden vereinheitlicht; unlesbare fallen weg."""
    import xml.etree.ElementTree as ET
    try:
        root = ET.fromstring(text.split("?>", 1)[-1] if text.lstrip().startswith("<?xml") else text)
    except ET.ParseError as exc:
        raise XmlError(tr("Not readable: %s") % exc)
    if root.tag != "qgsshortcuts":
        raise XmlError(tr("The file is not a shortcuts file of QGIS."))
    out = []
    for el in root:
        if el.tag not in ("action", "shortcut"):
            continue
        seq = normalize(el.get("shortcut", ""))
        if seq is None:
            continue
        key = el.get("setting") or el.get("name") or ""
        if key:
            out.append((key, el.get("name", ""), seq))
    return out


def plan_import(entries, items, keys_of=None):
    """Was ein Import ändert: ({Schlüssel: Kürzel}, [unbekannte Namen]).

    ``items`` aus ``from_xml``. Schlüssel ohne Eintrag gelten als unbekannt (Plugin fehlt); ``keys_of``
    ordnet alte Dateien (nur objectName) zu: {objectName: Schlüssel}. Ein importiertes Kürzel, das ein Eintrag
    außerhalb des Imports hat, wird dort entfernt (wie „Neu zuweisen“ im QGIS-Dialog)."""
    index = {e.key: e for e in entries}
    keys_of = keys_of or {}
    changes, unknown = {}, []
    for key, name, seq in items:
        key = key if key in index else keys_of.get(key, key)
        if key not in index:
            unknown.append(name or key)
            continue
        changes[key] = seq
    merged = with_changes(entries, changes)
    for key, seq in list(changes.items()):
        if not seq:
            continue
        own = next(e for e in merged if e.key == key)
        for other, level in clashes_with(merged, key, seq, own.window, own.context):
            if level == HARD and other.key not in changes:
                changes[other.key] = ""
        merged = with_changes(entries, changes)
    return changes, unknown


def _fold(text):
    return (text or "").lower().replace("ä", "a").replace("ö", "o").replace("ü", "u").replace("ß", "ss")


def matches(entry, text):
    """Suchtext: alle Wörter in Name, Ort, Plugin oder Kürzel; ein Kürzel (``Strg+S``) auch als Kürzel."""
    text = (text or "").strip()
    if not text:
        return True
    if "+" in text and normalize(text):
        want = normalize(text)
        if want and want.lower() in normalize(entry.sequence).lower():
            return True
    hay = _fold(" ".join((entry.label, entry.place, entry.owner, entry.sequence, entry.key)))
    return all(w in hay for w in _fold(text).split())


def filtered(entries, text="", show=SHOW_ALL, found=None):
    """Einträge für die Tabelle: Suchtext und Auswahl (alle, belegte, im Ribbon, Konflikte, geänderte)."""
    found = found if found is not None else {}
    out = []
    for e in entries:
        if show == SHOW_ASSIGNED and not e.sequence:
            continue
        if show == SHOW_RIBBON and not e.place:
            continue
        if show == SHOW_CONFLICTS and e.key not in found:
            continue
        if show == SHOW_CHANGED and normalize(e.sequence) == normalize(e.default):
            continue
        if matches(e, text):
            out.append(e)
    return out


def sort_key(entry):
    """Belegte zuerst, dann nach Name."""
    return (not entry.sequence, _fold(entry.label), entry.key)


def origin_text(entry):
    if entry.origin == ORIGIN_RIBBON:
        return tr("Ribbon")
    if entry.origin == ORIGIN_PLUGIN:
        return entry.owner or tr("Plugin")
    return "QGIS"


def conflict_text(entry, found, index):
    """Tooltip eines Konflikts: mit wem und wann."""
    lines = []
    for key, level in found:
        other = index.get(key)
        name = other.label if other is not None else key
        if level == HARD:
            lines.append(tr("Same shortcut as “%s”: QGIS then runs neither.") % name)
        else:
            lines.append(tr("Same shortcut as “%s”, only while georeferencing.") % name)
    return "\n".join(lines)
