"""Nutzeranpassungen des Ribbons in den QGIS-Einstellungen.

Gespeichert werden nur Einstellungen, die der Nutzer selbst ändert: die
Schnellzugriffsleiste (Liste der Befehls-IDs), ob der Ribbon minimiert
ist, eigene KeyTips (JSON: Schlüssel aus ``core.keytips`` -> Kürzel), die
Anordnung der Tabs, Gruppen und Galerien (JSON, ``core.customization``), die
gespeicherten Anordnungen (JSON: Name -> Anordnung), ob die klassische
QGIS-Oberfläche gewählt und die Menüleiste ausgeblendet ist und das Design
(Modus, Akzent, Gesamtbild, Animationen, eigene Icons). Sie bleiben beim Entladen erhalten; das
Hauptfenster stellt ``unload()`` trotzdem exakt wieder her.

Der Ribbon im Layout-Fenster hat einen eigenen Bereich (``scope``, ``LAYOUT_SCOPE``):
Schnellzugriff, Minimiert, Kürzel und Anordnung gelten je Fensterart, Design,
klassische Oberfläche und Menüleiste für beide.

Tests übergeben eine eigene Einstellungsdatei (``settings``), nie das echte
Profil.
"""

import json

from qgis.core import QgsSettings

from ..core import extensions as ext
from ..core import table_nav

PREFIX = "qgis_ribbon/"
LAYOUT_SCOPE = "layout/"
KEY_QUICK_ACCESS = PREFIX + "schnellzugriff"
KEY_MINIMIZED = PREFIX + "minimiert"
KEY_KEYTIPS = PREFIX + "kuerzel"
KEY_RECENT = PREFIX + "zuletzt_verwendet"
KEY_LAYOUT = PREFIX + "anordnung"
KEY_SAVED = PREFIX + "anordnungen"
KEY_KEYS_LOCALE = PREFIX + "schluessel_sprache"   # Sprache von QGIS beim letzten Umschreiben der Plugin-Schlüssel
KEY_CURRENT = PREFIX + "anordnung_aktuell"
KEY_CLASSIC = PREFIX + "klassisch"
KEY_MENUBAR_HIDDEN = PREFIX + "menueleiste_aus"
KEY_DESIGNER_RIBBON = PREFIX + LAYOUT_SCOPE + "ribbon"
KEY_EDITOR_SIZE = PREFIX + "editor/groesse"
KEY_DESIGN_MODE = PREFIX + "design/modus"
KEY_DESIGN_ACCENT = PREFIX + "design/akzent"
KEY_DESIGN_WHOLE = PREFIX + "design/gesamtbild"
KEY_DESIGN_ANIMATIONS = PREFIX + "design/animationen"
KEY_DESIGN_ICONS = PREFIX + "design/eigene_icons"
KEY_TABLE = PREFIX + "tabelle/"
KEY_MAP_TABS_VISIBLE = PREFIX + "kartenreiter/sichtbar"
KEY_MAP_TABS_FILTER = PREFIX + "kartenreiter/nur_themenlayer"
KEY_MAP_TABS_AUTO_SAVE = PREFIX + "kartenreiter/ins_thema_uebernehmen"
KEY_LAYOUT_TABS = PREFIX + "layoutreiter/ein_fenster"
KEY_BACKSTAGE_START = PREFIX + "projektansicht/beim_start"
KEY_BACKSTAGE_VISIBLE = PREFIX + "projektansicht/sichtbar"
KEY_KEYTIPS_ON = PREFIX + "keytips/aktiv"   # KeyTips mit Alt (alle Fenster, Standard an)
KEY_SHORTCUT_COMMANDS = PREFIX + "kuerzel_befehle"   # Befehle mit Stellvertreter-Kürzel (das Kürzel hält QGIS)
KEY_LABELS = PREFIX + "beschriftung"   # ribbon, qgis, qgis_short (core.labels); gilt für alle Fenster
# Tabellennavigation: Alt+Pfeil, Doppelklick auf die Zeilennummer, Bearbeiten erst per Doppelklick/F2, Zoom
TABLE_DEFAULTS = {"keys": True, "header": True, "edit_guard": True,
                  "margin": table_nav.MARGIN_DEFAULT, "min_scale": table_nav.MIN_SCALE_DEFAULT,
                  "fixed_scale": table_nav.FIXED_SCALE_DEFAULT}


def _json(value, kind):
    """Gespeicherten JSON-Text lesen; ``None`` bei fehlendem oder unlesbarem Wert."""
    if not value:
        return None
    try:
        data = json.loads(str(value))
    except ValueError:
        return None
    return data if isinstance(data, kind) else None


def _bool(value):
    return str(value).lower() in ("true", "1")


class UserSettings(object):
    def __init__(self, settings=None, scope=""):
        self._settings = settings
        self.scope = scope

    def _key(self, key):
        """Schlüssel im eigenen Bereich (``qgis_ribbon/layout/...``)."""
        return PREFIX + self.scope + key[len(PREFIX):]

    @property
    def settings(self):
        # Eine Instanz wiederverwenden: QSettings-Objekte desselben Prozesses
        # sehen gegenseitig ihre Änderungen, ein neues kostet je ~1,5 ms
        if self._settings is None:
            self._settings = QgsSettings()
        return self._settings

    def quick_access(self):
        """Gespeicherte Liste (Text) oder None, wenn nichts angepasst wurde."""
        value = self.settings.value(self._key(KEY_QUICK_ACCESS), None)
        return None if value is None else str(value)

    def set_quick_access(self, text):
        self.settings.setValue(self._key(KEY_QUICK_ACCESS), text)

    def reset_quick_access(self):
        self.settings.remove(self._key(KEY_QUICK_ACCESS))

    def recent(self):
        """Zuletzt ausgelöste Befehle (Schlüssel aus ``core.search.entry_key``), neuester zuerst."""
        data = _json(self.settings.value(self._key(KEY_RECENT), None), list) or []
        return [k for k in data if isinstance(k, str)]

    def set_recent(self, keys):
        if keys:
            self.settings.setValue(self._key(KEY_RECENT), json.dumps(list(keys), ensure_ascii=False))
        else:
            self.settings.remove(self._key(KEY_RECENT))

    def minimized(self):
        return _bool(self.settings.value(self._key(KEY_MINIMIZED), "false"))

    def set_minimized(self, on):
        self.settings.setValue(self._key(KEY_MINIMIZED), "true" if on else "false")

    def keytips(self):
        """Eigene Kürzel {Schlüssel: Kürzel}; leer, wenn nichts angepasst (oder unlesbar)."""
        data = _json(self.settings.value(self._key(KEY_KEYTIPS), None), dict) or {}
        return {str(k): str(v) for k, v in data.items()}

    def set_keytips(self, overrides):
        if overrides:
            self.settings.setValue(self._key(KEY_KEYTIPS), json.dumps(dict(sorted(overrides.items()))))
        else:
            self.settings.remove(self._key(KEY_KEYTIPS))

    # Anordnung
    def layout(self):
        """Angepasste Anordnung (dict) oder None (Standard der Definition)."""
        return _json(self.settings.value(self._key(KEY_LAYOUT), None), dict)

    def set_layout(self, data):
        if data:
            self.settings.setValue(self._key(KEY_LAYOUT), json.dumps(data, ensure_ascii=False, sort_keys=True))
        else:
            self.settings.remove(self._key(KEY_LAYOUT))

    def saved(self):
        """Gespeicherte Anordnungen {Name: Anordnung (dict, ``core.customization.make_bundle``)}."""
        return _json(self.settings.value(self._key(KEY_SAVED), None), dict) or {}

    def set_saved(self, saved):
        if saved:
            self.settings.setValue(self._key(KEY_SAVED), json.dumps(saved, ensure_ascii=False, sort_keys=True))
        else:
            self.settings.remove(self._key(KEY_SAVED))

    def migrate_keys(self, aliases, current, locale=None):
        """Alte Plugin-Schlüssel in Anordnung, Anordnungen, Schnellzugriff, Kürzel und „Zuletzt verwendet“ umschreiben.

        ``aliases``: alter -> heutiger Schlüssel, ``current``: heutige Schlüssel (``ExtensionCatalog``).
        Der Rückfall über den letzten Teil (``core.extensions.fallback_key``) gilt nur beim ersten
        Umschreiben und wenn sich ``locale`` (Sprache von QGIS) seitdem geändert hat.
        Gespeichert wird nur, was sich ändert. -> Namen der umgeschriebenen Einträge.
        """
        locale = locale or ""
        fallback = self.settings.value(self._key(KEY_KEYS_LOCALE), None) != locale
        changed = []
        for name, read, write in (("layout", self.layout, self.set_layout),
                                  ("saved", self.saved, self.set_saved),
                                  ("keytips", self.keytips, self.set_keytips),
                                  ("quick_access", self.quick_access, self.set_quick_access),
                                  ("recent", self.recent, self.set_recent)):
            old = read()
            if not old:
                continue
            new = ext.migrate_stored(old, aliases, current, fallback)
            if new != old:
                write(new)
                changed.append(name)
        if fallback:
            self.settings.setValue(self._key(KEY_KEYS_LOCALE), locale)
        return changed

    def current_name(self):
        """Name der gespeicherten Anordnung, in der gerade gearbeitet wird (zuletzt geladen oder gespeichert)."""
        value = self.settings.value(self._key(KEY_CURRENT), None)
        return str(value) if value else None

    def set_current_name(self, name):
        if name:
            self.settings.setValue(self._key(KEY_CURRENT), name)
        else:
            self.settings.remove(self._key(KEY_CURRENT))

    def classic(self):
        """Klassische QGIS-Oberfläche statt Ribbon."""
        return _bool(self.settings.value(KEY_CLASSIC, "false"))

    def set_classic(self, on):
        if on:
            self.settings.setValue(KEY_CLASSIC, "true")
        else:
            self.settings.remove(KEY_CLASSIC)

    def keytips_on(self):
        """KeyTips mit Alt zeigen (alle Fenster; Standard: ja, nur „aus“ wird gespeichert)."""
        return _bool(self.settings.value(KEY_KEYTIPS_ON, "true"))

    def set_keytips_on(self, on):
        if on:
            self.settings.remove(KEY_KEYTIPS_ON)
        else:
            self.settings.setValue(KEY_KEYTIPS_ON, "false")

    def shortcut_commands(self):
        """IDs der Ribbon-Befehle ohne eigene QGIS-Aktion, denen der Nutzer ein Kürzel gegeben hat."""
        data = _json(self.settings.value(KEY_SHORTCUT_COMMANDS, None), list) or []
        return [c for c in data if isinstance(c, str)]

    def set_shortcut_commands(self, ids):
        ids = sorted(set(ids))
        if ids:
            self.settings.setValue(KEY_SHORTCUT_COMMANDS, json.dumps(ids))
        else:
            self.settings.remove(KEY_SHORTCUT_COMMANDS)

    def project_view(self):
        """Reiter „Project“ (Projektansicht) im Ribbon zeigen (Standard: ja)."""
        return _bool(self.settings.value(KEY_BACKSTAGE_VISIBLE, "true"))

    def set_project_view(self, on):
        if on:
            self.settings.remove(KEY_BACKSTAGE_VISIBLE)
        else:
            self.settings.setValue(KEY_BACKSTAGE_VISIBLE, "false")

    def backstage_start(self):
        """Projektansicht beim Start von QGIS zeigen, wenn kein Projekt geladen wird (Standard: ja)."""
        return _bool(self.settings.value(KEY_BACKSTAGE_START, "true"))

    def set_backstage_start(self, on):
        self.settings.setValue(KEY_BACKSTAGE_START, "true" if on else "false")

    def label_mode(self):
        """Beschriftung der Befehle: ``ribbon`` (Standard), ``qgis`` oder ``qgis_short``."""
        from ..core import labels
        return labels.normalize(self.settings.value(KEY_LABELS, labels.DEFAULT))

    def set_label_mode(self, mode):
        from ..core import labels
        mode = labels.normalize(mode)
        if mode == labels.DEFAULT:
            self.settings.remove(KEY_LABELS)
        else:
            self.settings.setValue(KEY_LABELS, mode)

    def menubar_hidden(self):
        """QGIS-Menüleiste ausgeblendet (nur, solange der Ribbon steht)."""
        return _bool(self.settings.value(KEY_MENUBAR_HIDDEN, "false"))

    def set_menubar_hidden(self, on):
        if on:
            self.settings.setValue(KEY_MENUBAR_HIDDEN, "true")
        else:
            self.settings.remove(KEY_MENUBAR_HIDDEN)

    def designer_ribbon(self):
        """Ribbon im Layout-Fenster (Standard: an)."""
        return _bool(self.settings.value(KEY_DESIGNER_RIBBON, "true"))

    def set_designer_ribbon(self, on):
        if on:
            self.settings.remove(KEY_DESIGNER_RIBBON)
        else:
            self.settings.setValue(KEY_DESIGNER_RIBBON, "false")

    # Attributtabelle (Standard: alles an)
    def table_nav(self):
        """Schalter und Zoomwerte der Tabellennavigation (``TABLE_DEFAULTS``)."""
        values = {}
        for key, default in TABLE_DEFAULTS.items():
            raw = self.settings.value(KEY_TABLE + key, None)
            if isinstance(default, bool):
                values[key] = default if raw is None else _bool(raw)
            else:
                try:
                    values[key] = max(0, int(str(raw))) if raw is not None else default
                except ValueError:
                    values[key] = default
        return values

    def set_table_nav(self, key, value):
        default = TABLE_DEFAULTS[key]
        if value == default:
            self.settings.remove(KEY_TABLE + key)
        else:
            self.settings.setValue(KEY_TABLE + key, ("true" if value else "false") if isinstance(default, bool)
                                   else str(int(value)))

    # Design „Kontur“
    def editor_size(self):
        """Letzte Größe des Ribbon-Editors (Breite, Höhe) oder None."""
        value = str(self.settings.value(KEY_EDITOR_SIZE, "") or "")
        try:
            w, h = (int(v) for v in value.split(","))
        except ValueError:
            return None
        return (w, h) if w > 0 and h > 0 else None

    def set_editor_size(self, width, height):
        self.settings.setValue(KEY_EDITOR_SIZE, "%d,%d" % (width, height))

    def design(self):
        """Design-Einstellungen: Modus, Akzent, Gesamtbild, Animationen, eigene Icons."""
        return {
            "mode": str(self.settings.value(KEY_DESIGN_MODE, "auto") or "auto"),
            "accent": str(self.settings.value(KEY_DESIGN_ACCENT, "") or ""),
            "whole": _bool(self.settings.value(KEY_DESIGN_WHOLE, "false")),
            "animations": _bool(self.settings.value(KEY_DESIGN_ANIMATIONS, "true")),
            "icons": _bool(self.settings.value(KEY_DESIGN_ICONS, "true")),
        }

    def set_design(self, key, value):
        name = {"mode": KEY_DESIGN_MODE, "accent": KEY_DESIGN_ACCENT, "whole": KEY_DESIGN_WHOLE,
                "animations": KEY_DESIGN_ANIMATIONS, "icons": KEY_DESIGN_ICONS}[key]
        if isinstance(value, bool):
            value = "true" if value else "false"
        self.settings.setValue(name, value)

    # Kartenreiter: Leiste sichtbar (Standard an), nur Layer des Themas, Änderungen beim Wechsel ins Thema
    def _flag(self, key, default):
        return _bool(self.settings.value(key, "true" if default else "false"))

    def _set_flag(self, key, on, default):
        if bool(on) == default:
            self.settings.remove(key)
        else:
            self.settings.setValue(key, "true" if on else "false")

    def map_tabs_visible(self):
        return self._flag(KEY_MAP_TABS_VISIBLE, True)

    def set_map_tabs_visible(self, on):
        self._set_flag(KEY_MAP_TABS_VISIBLE, on, True)

    def map_tabs_filter(self):
        return self._flag(KEY_MAP_TABS_FILTER, False)

    def set_map_tabs_filter(self, on):
        self._set_flag(KEY_MAP_TABS_FILTER, on, False)

    def map_tabs_auto_save(self):
        """Abweichung beim Reiterwechsel ins Kartenthema übernehmen (Standard an)."""
        return self._flag(KEY_MAP_TABS_AUTO_SAVE, True)

    def set_map_tabs_auto_save(self, on):
        self._set_flag(KEY_MAP_TABS_AUTO_SAVE, on, True)

    def layout_tabs(self):
        """Layouts als Reiter in einem Fenster (Standard an)."""
        return self._flag(KEY_LAYOUT_TABS, True)

    def set_layout_tabs(self, on):
        self._set_flag(KEY_LAYOUT_TABS, on, True)


class MemoryStore(object):
    """Einstellungen nur im Arbeitsspeicher (Ribbon ohne Plugin, z. B. in Tests)."""

    def __init__(self):
        self._values = {}

    def value(self, key, default=None):
        return self._values.get(key, default)

    def setValue(self, key, value):  # noqa: N802 (QSettings-Schnittstelle)
        self._values[key] = value

    def remove(self, key):
        self._values.pop(key, None)
