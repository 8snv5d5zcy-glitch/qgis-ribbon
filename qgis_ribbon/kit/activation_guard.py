"""Wache: den Ribbon nicht abbauen, solange eines seiner Elemente gerade etwas auslöst.

Absturz (Windows, QGIS 3.44, 2026-12-15): Zugriffsverletzung in ``QMenu::actionGeometry`` aus
``QMenu::mouseReleaseEvent``, darunter ``QMenu::exec`` aus ``QToolButton::showMenu`` eines Ribbon-Knopfs.
Ablauf: Ein Menüeintrag wird losgelassen. Qt blendet das Menü aus und ruft dann den Befehl auf, noch
innerhalb von ``mouseReleaseEvent``. Läuft im Befehl eine verschachtelte Ereignisschleife
(``processEvents``, wie viele QGIS-Befehle es tun), kommt dort ein wartender Neuaufbau an
(Drosselung des Katalogs, ``AfterModal`` beim Ausblenden des Menüs). Der Neuaufbau löscht Knopf und
Menü; danach greift ``mouseReleaseEvent`` auf das gelöschte Menü zu.

``activeModalWidget``/``activePopupWidget`` erkennen das nicht: Das Menü ist schon ausgeblendet,
bevor der Befehl läuft.

Abhilfe: Jedes Auslösen aus dem Ribbon setzt einen *Anker*: ein leeres ``QObject`` mit
``deleteLater()``. Qt löscht es erst, wenn die Ereignisbearbeitung, in der es angelegt wurde, ganz
abgewickelt ist (Ebene aus Schleife und Ereignis-Verschachtelung), also auch nach ``QMenu::exec``,
dem Befehl und allen verschachtelten Schleifen darin. Solange ein Anker lebt, ist die Wache
``busy()``; ein Neuaufbau meldet sich mit ``when_idle`` an und läuft nach dem letzten Anker.

Anker setzen: ``pressed``/``released`` aller Knöpfe im Ribbon (``watch_buttons``; deckt
``showMenu``/``exec`` und Klicks), Loslassen und Tasten in Menüs, die ohne ``exec`` geöffnet werden
(``watch_menu``), und direkt (``anchor()``) bei KeyTips, Galerie-Tastatur und Befehlssuche.

``stop()`` beim Entladen trennt alle Signale, nimmt die Filter ab und vergisst wartende Aufrufe.
"""

import functools

from qgis.PyQt import sip
from qgis.PyQt.QtCore import QEvent, QObject, QTimer
from qgis.PyQt.QtWidgets import QAbstractButton, QMenu, QToolButton

MENU_EVENTS = (QEvent.Type.MouseButtonRelease, QEvent.Type.KeyPress)
# Knöpfe mit Menü: Qt öffnet es im eigenen Slot an ``pressed``, der vor jedem später verbundenen läuft.
# Deshalb dort ein Filter, der vor dem Handler ankert.
PRESS_EVENTS = (QEvent.Type.MouseButtonPress, QEvent.Type.MouseButtonDblClick, QEvent.Type.KeyPress)
MENU_MODES = (QToolButton.ToolButtonPopupMode.InstantPopup, QToolButton.ToolButtonPopupMode.MenuButtonPopup)


def _alive(obj):
    return obj is not None and not sip.isdeleted(obj)


class _Guard(QObject):
    def __init__(self):
        QObject.__init__(self)
        self.anchors = set()    # Nummern der Anker, die Qt noch nicht gelöscht hat
        self.halted = False
        self.next_key = 0
        self.waiting = []       # Aufrufe nach dem letzten Anker
        self.buttons = []       # Knöpfe mit verbundenen Signalen
        self.filtered = []      # Knöpfe mit Menü (Filter)
        self.menus = []         # Menüs mit Filter

    def anchor(self, *_args):
        key = self.next_key
        self.next_key += 1
        marker = QObject()
        sip.transferto(marker, None)        # Qt besitzt den Anker: Python hält keinen Verweis darauf
        marker.destroyed.connect(functools.partial(self._released, key))
        self.anchors.add(key)
        marker.deleteLater()                # Ausnahme (lebensdauer_check): der Anker misst gerade, wann Qt löscht

    def _released(self, key, *_args):
        self.anchors.discard(key)
        if self.halted or self.anchors or not self.waiting:
            return
        waiting, self.waiting = self.waiting, []
        for callback in waiting:
            QTimer.singleShot(0, callback)

    def eventFilter(self, obj, event):  # noqa: N802 (Qt)
        kind = event.type()
        if kind in MENU_EVENTS if isinstance(obj, QMenu) else kind in PRESS_EVENTS:
            self.anchor()
        return False


_state = {"guard": None}


def _guard():
    if _state["guard"] is None:
        _state["guard"] = _Guard()
    return _state["guard"]


def anchor():
    """Auslösen beginnt: bis zum Ende der laufenden Ereignisbearbeitung gilt ``busy()``."""
    _guard().anchor()


def busy():
    guard = _state["guard"]
    return guard is not None and bool(guard.anchors)


def when_idle(callback):
    """``callback`` nach dem letzten Anker aufrufen (nach der Ereignisschleife); jeder Aufruf nur einmal."""
    guard = _guard()
    if callback not in guard.waiting:
        guard.waiting.append(callback)
    if not guard.anchors:
        guard._released(None)


def cancel(callback):
    guard = _state["guard"]
    if guard is not None and callback in guard.waiting:
        guard.waiting.remove(callback)


def watch_buttons(root):
    """Alle Knöpfe unter ``root`` setzen beim Drücken und Loslassen einen Anker (einmal je Knopf).

    ``pressed``/``released`` reichen für Klicks (``released`` kommt vor ``clicked``). Knöpfe mit Menü
    (``InstantPopup``, Pfeil von ``MenuButtonPopup``) öffnen es mit ``exec`` in Qts eigenem Slot an
    ``pressed``, vor unserem: dort ankert ein Filter vor dem Handler.
    """
    guard = _guard()
    guard.buttons = [b for b in guard.buttons if _alive(b)]
    guard.filtered = [b for b in guard.filtered if _alive(b)]
    known = set(map(id, guard.buttons))
    buttons = root.findChildren(QAbstractButton)
    if isinstance(root, QAbstractButton):
        buttons.append(root)
    for btn in buttons:
        if id(btn) in known:
            continue
        btn.pressed.connect(guard.anchor)
        btn.released.connect(guard.anchor)
        guard.buttons.append(btn)
        known.add(id(btn))
        if isinstance(btn, QToolButton) and (btn.menu() is not None or btn.popupMode() in MENU_MODES):
            btn.installEventFilter(guard)
            guard.filtered.append(btn)


def watch_menu(menu):
    """Menü, das ohne ``exec`` geöffnet wird (``popup``), samt Untermenüs: Loslassen und Tasten setzen
    einen Anker (der Befehl läuft im ``mouseReleaseEvent``/``keyPressEvent`` des Menüs)."""
    guard = _guard()
    guard.menus = [m for m in guard.menus if _alive(m)]
    todo = [menu]
    while todo:
        current = todo.pop()
        if not _alive(current) or any(m is current for m in guard.menus):
            continue
        current.installEventFilter(guard)
        guard.menus.append(current)
        todo.extend(act.menu() for act in current.actions() if act.menu() is not None)


def stop():
    """Beim Entladen: Signale trennen, Filter abnehmen, nichts mehr aufrufen."""
    guard = _state["guard"]
    if guard is None:
        return
    _state["guard"] = None
    guard.halted = True
    guard.waiting = []
    for btn in guard.buttons:
        if _alive(btn):
            for signal in (btn.pressed, btn.released):
                try:
                    signal.disconnect(guard.anchor)
                except (TypeError, RuntimeError):
                    pass
    for obj in guard.menus + guard.filtered:
        if _alive(obj):
            obj.removeEventFilter(guard)
    guard.filtered = []
    guard.buttons = []
    guard.menus = []
