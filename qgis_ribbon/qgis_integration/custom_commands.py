"""Registry der eigenen Befehle (Quelltyp ``custom``).

Drei Arten, je nach ``kind`` beim Registrieren:

- ``button``: ``factory(env, command) -> callable | QAction | QMenu | Unavailable``. Ein
  Callable wird beim Klick ausgeführt. Eine QAction (z. B. ``StateAction``)
  wird wie eine QGIS-Aktion gespiegelt: der Ribbon übernimmt aktiv/abgehakt
  über deren Signal ``changed``. Ein QMenu wird wie ein QGIS-Menü als
  Dropdown eingehängt.
- ``control``: ``factory(env, command, ctx, parent, size) -> QWidget``.
  Steuerelement im Ribbon (Regler, Combobox, Farbwahl ...). Gebaut wird es
  in ``ui``; die Fabrik registriert ``ui.controls.custom``.
- ``gallery``: ``factory(env, command) -> callable``, das die Einträge liefert,
  die erst zur Laufzeit feststehen (Liste von ``GalleryEntry``). Aufgerufen
  wird es beim Öffnen der Galerie, nicht dauernd.

Parameter aus der Ribbon-Definition stehen in ``command.source.get("args")``.
``env`` (``CommandEnv``) gibt Zugriff auf ``iface`` und den Beobachter des
aktiven Layers. Nicht registrierte IDs erscheinen im Ribbon ausgegraut.
"""

from ..kit.i18n import tr
from ..kit.command_env import CommandEnv  # noqa: F401 (Name für Aufrufer dieses Moduls)

KINDS = ("button", "control", "gallery")

_REGISTRY = {}


def register(command_id, factory, kind="button"):
    if kind not in KINDS:
        raise ValueError(tr("Unknown kind of built-in command: %r") % kind)
    if command_id in _REGISTRY:
        raise ValueError(tr("Built-in command registered twice: %s") % command_id)
    _REGISTRY[command_id] = (kind, factory)


def unregister(command_id):
    _REGISTRY.pop(command_id, None)


def get(command_id):
    entry = _REGISTRY.get(command_id)
    return entry[1] if entry else None


def kind_of(command_id):
    entry = _REGISTRY.get(command_id)
    return entry[0] if entry else None


def registered():
    return sorted(_REGISTRY)


class Unavailable(object):
    """Rückgabe einer Fabrik (Art ``button``): Befehl gerade nicht verfügbar, mit Grund (Tooltip)."""

    __slots__ = ("reason",)

    def __init__(self, reason):
        self.reason = reason


class GalleryEntry(object):
    """Eintrag einer Galerie, der erst zur Laufzeit feststeht (Lesezeichen, Grundkarten ...)."""

    __slots__ = ("label", "icon", "callback", "checked", "tooltip", "section", "motif")

    def __init__(self, label, callback, icon=None, checked=None, tooltip=None, section=None, motif=None):
        self.label = label
        self.callback = callback
        self.icon = icon
        self.checked = checked      # None: nicht abhakbar
        self.tooltip = tooltip
        self.section = section      # Überschrift, unter der der Eintrag steht
        self.motif = motif          # Motiv des Icon-Sets (Schlüssel unter „oberflaeche“); sonst ``icon``
