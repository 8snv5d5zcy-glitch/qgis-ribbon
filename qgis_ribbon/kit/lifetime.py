"""Lebensdauer von Qt-Objekten: Besitz, Abbau in zwei Phasen, Handle für fremde Objekte.

Regeln:

1. **Besitz.** Jedes Qt-Objekt, das der Ribbon erzeugt, hat genau einen Besitzer (Elternobjekt oder diese
   Stelle). Wer ein Objekt abgibt, ruft ``dispose``; ein zweites Löschen gibt es nicht.
2. **Fremde Objekte** (Aktionen, Menüs, Layer anderer Quellen) nie roh in langlebigen Strukturen halten, sondern
   als ``Handle``: ``get()`` liefert ``None``, wenn C++ das Objekt gelöscht hat.
3. **Zwei Phasen.** ``dispose`` macht sofort Phase 1 (verstecken, Besitz lösen, keine Ereignisse mehr
   annehmen) und löscht erst in Phase 2, wenn Ruhe herrscht (``quiet``): kein offenes Popup, kein modaler
   Dialog, kein laufender Auslöser aus dem Ribbon (Aktivierungswache). Das Löschen läuft über ``deleteLater``,
   also erst nach der Ereignisbearbeitung, in der es angefordert wurde.
4. **Nie aus dem eigenen Handler heraus abbauen.** Wer Abbau oder Neuaufbau auslöst, tut es über
   ``when_quiet`` (oder ``Plugin.request_rebuild``), nie direkt.
5. ``flush`` beim Entladen: Phase 2 für alles Ausstehende ohne Warten auf Ruhe, danach hält diese Stelle
   nichts mehr (``pending() == 0``).

Diese Datei hängt nicht an ``ui``: Die Wache gegen Auslösungen meldet sich über ``set_busy_hook``.
"""

from qgis.PyQt import sip
from qgis.PyQt.QtCore import QObject
from qgis.PyQt.QtWidgets import QApplication, QWidget

from .after_modal import AfterModal
from .signals import alive

_state = {"busy": None, "idle": None, "waiting": [], "calls": [], "modal": None}


def set_busy_hook(busy, when_idle):
    """Wache gegen Auslösungen anschließen: ``busy()`` und ``when_idle(callback)`` (beide ohne Argumente an ``ui``)."""
    _state["busy"] = busy
    _state["idle"] = when_idle


def clear_busy_hook():
    _state["busy"] = _state["idle"] = None


def _blocker():
    """Offenes Popup oder modaler Dialog (oder None)."""
    return QApplication.activePopupWidget() or QApplication.activeModalWidget()


def quiet(obj=None):
    """True, wenn jetzt gelöscht werden darf: kein Popup, kein modaler Dialog, keine Auslösung läuft.

    Mit ``obj``: Liegt es ganz in dem offenen modalen Dialog (ohne offenes Popup), darf es schon jetzt weg. Es
    gehört dann zur Ereignisschleife des Dialogs, ``deleteLater`` läuft in dieser Schleife nach dem Ereignis ab,
    und eine Auslösung im Ribbon unter dem Dialog betrifft es nicht (Editor, Einstellungen: deren Kinder sollen
    nicht bis zum Schließen versteckt weiterleben).
    """
    if QApplication.activePopupWidget() is not None:
        return False
    modal = QApplication.activeModalWidget()
    if modal is not None:
        return obj is not None and _inside(obj, modal)
    busy = _state["busy"]
    return not (busy is not None and busy())


def _inside(obj, ancestor):
    """``obj`` ist ``ancestor`` untergeordnet (über Eltern), aber nicht ``ancestor`` selbst."""
    parent = obj.parent() if isinstance(obj, QObject) else None
    while parent is not None:
        if parent is ancestor:
            return True
        parent = parent.parent()
    return False


class Handle:
    """Verweis auf ein Objekt, das jemand anderes besitzt (QGIS, ein Plugin): ``get()`` ist None, wenn es weg ist."""

    __slots__ = ("_obj",)

    def __init__(self, obj):
        self._obj = obj

    def get(self):
        obj = self._obj
        if obj is not None and not alive(obj):
            self._obj = None
            return None
        return obj

    def __bool__(self):
        return self.get() is not None


def release(obj):
    """Phase 1: verstecken, damit nichts mehr zu sehen oder zu treffen ist (False, wenn schon gelöscht)."""
    if not alive(obj):
        return False
    if isinstance(obj, QWidget):
        obj.hide()
    return True


def dispose(obj, detach=False):
    """Besitz abgeben: Phase 1 sofort, Phase 2 (``deleteLater``) bei Ruhe. ``detach``: auch ``setParent(None)``
    (Leisten und Fenster, die sonst am Hauptfenster hingen).

    Der Aufrufer darf seinen Verweis gleich danach fallen lassen: ``deleteLater`` gibt den Besitz an Qt ab
    (PyQt), und bis dahin hält die Warteliste das Objekt.
    """
    if not release(obj):
        return
    now = quiet(obj)                 # vor dem Lösen: ob es im offenen Dialog liegt, sagt nur der Elternteil
    if detach and isinstance(obj, QObject):
        obj.setParent(None)
    if now:
        obj.deleteLater()
        return
    if not any(o is obj for o in _state["waiting"]):
        _state["waiting"].append(obj)
    _arm()


def pending():
    """Zahl der Objekte, die noch auf Ruhe warten."""
    return len([o for o in _state["waiting"] if alive(o)])


def _arm():
    """Nach dem Ende des Hindernisses (Popup, Dialog, Auslösung) weitermachen, ohne zu pollen."""
    if _state["modal"] is not None or _state["calls"]:
        return
    blocker = _blocker()
    if blocker is not None:
        _state["modal"] = AfterModal(blocker, _resume_modal)
        return
    idle = _state["idle"]
    if idle is not None and _state["busy"] is not None and _state["busy"]():
        _state["calls"].append(True)
        idle(_resume_idle)
        return
    _drain()


def _resume_modal():
    _state["modal"] = None
    _drain_or_wait()


def _resume_idle():
    _state["calls"].clear()
    _drain_or_wait()


def _drain_or_wait():
    if quiet():
        _drain()
    elif _state["waiting"]:
        _arm()


def _drain():
    waiting, _state["waiting"] = _state["waiting"], []
    for obj in waiting:
        if alive(obj):
            obj.deleteLater()


def when_quiet(callback):
    """``callback`` aufrufen, sobald Ruhe herrscht (sofort, wenn schon Ruhe ist, aber nie mitten in einem Handler:
    Der Aufruf geht über die Wache oder einen Zeitgeber der Ereignisschleife)."""
    from qgis.PyQt.QtCore import QTimer
    state = {"done": False}

    def run():
        if state["done"]:
            return
        if not quiet():
            blocker = _blocker()
            if blocker is not None:
                AfterModal(blocker, lambda: QTimer.singleShot(0, run))
            elif _state["idle"] is not None:
                _state["idle"](run)
            return
        state["done"] = True
        callback()

    QTimer.singleShot(0, run)


def flush():
    """Entladen: Phase 2 für alles Ausstehende sofort anstoßen, ohne auf Ruhe zu warten, und alle Warteschlangen
    vergessen. Danach hält diese Stelle nichts mehr."""
    modal, _state["modal"] = _state["modal"], None
    if modal is not None:
        modal.cancel()
    _state["calls"].clear()
    _drain()


def reset():
    """Zustand vergessen (Tests, Entladen)."""
    flush()
    clear_busy_hook()


def is_deleted(obj):
    """Schon gelöscht? (Kurzform für Prüfungen in Tests und Wächtern)"""
    try:
        return sip.isdeleted(obj)
    except TypeError:
        return False
