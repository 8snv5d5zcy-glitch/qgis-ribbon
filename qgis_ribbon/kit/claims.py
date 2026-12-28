"""Ansprüche auf Funktionen: Gesamtplugin und Einzel-Plugin starten dieselbe Funktion nie gleichzeitig.

Jede Funktion hat eine Kennung (``"map_tabs"``). Wer sie starten will, meldet einen Anspruch an (``claim``).
Das Register liegt unter einem festen Namen in ``sys.modules``, damit es unabhängig davon ist, welche Kopie
des ``kit`` ein Plugin geladen hat. Es kennt kein Qt und fragt nichts ab: Es ändert sich nur, wenn ein Plugin
lädt oder entlädt.

- Höhere Priorität gewinnt (Gesamtplugin 2, Einzel-Plugin 1). Der bisherige Halter bekommt ``on_revoked``
  und muss seine Funktion abbauen; er merkt sich als Wartender.
- Wer nicht zum Zug kommt, wartet; ``on_available`` wird gerufen, wenn der Halter freigibt (``release``),
  der Wartende mit der höchsten Priorität zuerst, dann muss er erneut ``claim`` rufen.
- ``release`` beim Entladen: danach hält das Plugin nichts mehr (auch keine Wartenden-Einträge).
"""

import sys
import types

KEY = "_qgis_ribbon_claims"
GESAMT = 2
EINZEL = 1


class _Entry(object):
    def __init__(self, owner, priority, on_revoked, on_available):
        self.owner = owner
        self.priority = priority
        self.on_revoked = on_revoked
        self.on_available = on_available


def _registry():
    module = sys.modules.get(KEY)
    if module is None:
        module = types.ModuleType(KEY)
        module.holders = {}
        module.waiting = {}
        sys.modules[KEY] = module
    return module


def _call(callback):
    if callback is None:
        return
    try:
        callback()
    except Exception:   # ein fehlerhafter Rückruf darf den Start oder Abbau eines anderen Plugins nicht stoppen
        import traceback
        traceback.print_exc()


def _forget_waiting(reg, feature, owner):
    reg.waiting[feature] = [e for e in reg.waiting.get(feature, []) if e.owner != owner]
    if not reg.waiting[feature]:
        del reg.waiting[feature]


def claim(feature, owner, priority, on_revoked=None, on_available=None):
    """True: ``owner`` darf die Funktion starten. False: ein anderer hält sie, ``owner`` wartet."""
    reg = _registry()
    holder = reg.holders.get(feature)
    entry = _Entry(owner, priority, on_revoked, on_available)
    if holder is None or holder.owner == owner:
        reg.holders[feature] = entry
        if feature in reg.waiting:
            _forget_waiting(reg, feature, owner)
        return True
    if priority > holder.priority:
        reg.holders[feature] = entry
        if feature in reg.waiting:
            _forget_waiting(reg, feature, owner)
        reg.waiting.setdefault(feature, []).append(holder)
        _call(holder.on_revoked)
        return True
    if feature in reg.waiting:
        _forget_waiting(reg, feature, owner)
    reg.waiting.setdefault(feature, []).append(entry)
    return False


def release(feature, owner):
    """Anspruch (und Warteplatz) von ``owner`` aufgeben; der beste Wartende bekommt ``on_available``."""
    reg = _registry()
    if feature in reg.waiting:
        _forget_waiting(reg, feature, owner)
    holder = reg.holders.get(feature)
    if holder is None or holder.owner != owner:
        return
    del reg.holders[feature]
    waiting = reg.waiting.get(feature, [])
    if waiting:
        best = max(waiting, key=lambda e: e.priority)
        _call(best.on_available)


def release_all(owner):
    """Alles von ``owner`` freigeben (``unload``)."""
    reg = _registry()
    for feature in list(set(reg.holders) | set(reg.waiting)):
        release(feature, owner)


def holder(feature):
    entry = _registry().holders.get(feature)
    return entry.owner if entry is not None else None


def is_empty():
    reg = _registry()
    return not reg.holders and not reg.waiting
