"""Echte Tastenkürzel für eigene Befehle über die Kürzelverwaltung von QGIS.

Ein eigener Befehl (Quelle ``custom``) mit ``shortcut`` in der Definition bekommt eine
unsichtbare ``QAction`` am Hauptfenster. Sie wird bei ``QgsGui.shortcutsManager()`` mit dem
Kürzel als Vorgabe angemeldet; damit steht sie in QGIS unter Einstellungen › Tastaturkürzel,
ist dort umbelegbar, und QGIS merkt sich die Belegung. Eine zweite Ebene im Ribbon gibt es
nicht: Umbelegt wird nur dort.

Die Aktion löst die Aktion des Befehls aus (wie ein Klick auf den Button) und folgt ihrem
Zustand: Ist der Befehl grau (z. B. ohne Sitzung), ist das Kürzel wirkungslos und die Taste geht
an QGIS. Einzelbuchstaben wirken nicht, solange ein Textfeld den Fokus hat (Qt gibt
Eingabefeldern Vorrang), wie bei den Einzelbuchstaben von QGIS selbst.

Weitere Befehle (``extra``): Befehle des Ribbons ohne eigene QGIS-Aktion (Verarbeitungswerkzeuge, eigene
Befehle ohne ``shortcut``), denen der Nutzer auf der Seite Tastatur ein Kürzel gegeben hat. Sie bekommen
dieselbe Stellvertreter-Aktion ohne Vorgabe; das Kürzel selbst speichert QGIS unter ihrem Namen, der Ribbon
merkt sich nur die Liste der Befehle (``UserSettings.shortcut_commands``), damit nicht für jeden Befehl
eine Aktion entsteht. Befehle mit Rückruf statt Aktion rufen ihn auf.

``uninstall`` meldet die Aktionen ab und nimmt sie vom Fenster (Ausgangszustand exakt); die
gespeicherte Belegung bleibt in den QGIS-Einstellungen.
"""

from qgis.gui import QgsGui
from qgis.PyQt.QtGui import QKeySequence
from qgis.PyQt.QtWidgets import QAction
from ..kit import lifetime

OBJECT_PREFIX = "qgis_ribbon_"


def object_name(command_id):
    """Name der Aktion; unter ihm speichert QGIS die Belegung."""
    return OBJECT_PREFIX + command_id


def has_shortcut(command):
    return bool(command.shortcut) and command.source.type == "custom"


def can_have_shortcut(command):
    """Befehl, dem ein Stellvertreter ein Kürzel geben kann: Knopf, keine Galerie, kein QGIS-Menü."""
    return command.kind == "button" and command.gallery is None and command.source.type != "qgis_menu"


class CommandShortcuts(object):
    """Kürzel-Aktionen der eigenen Befehle eines Ribbons (Hauptfenster)."""

    def __init__(self, window, manager=None):
        self.window = window
        self.manager = manager if manager is not None else QgsGui.shortcutsManager()
        self.actions = {}       # Befehls-ID -> QAction
        self._targets = {}      # Befehls-ID -> Aktion des Befehls (Zustand)
        self._callbacks = {}    # Befehls-ID -> Rückruf (Befehle ohne Aktion)

    def install(self, commands, resolve, hub=None, extra=(), trigger=None):
        """Für alle Befehle mit Kürzel eine Aktion anlegen; ``resolve(command)`` liefert ``Resolved``.

        ``extra``: IDs weiterer Befehle (vom Nutzer belegt, ohne Vorgabe); ``trigger(command)`` führt einen Befehl
        ohne Aktion aus (``ActionResolver.trigger``, meldet Fehler). Zuerst anmelden, dann auflösen:
        Die Auflösung liest das wirksame Kürzel für den Tooltip. Den Zustand der Befehlsaktionen verbindet
        ``hub`` (zentral getrennt), sonst direkt.
        """
        extra = set(extra)
        chosen = [cmd for cmd in commands if has_shortcut(cmd) or (cmd.id in extra and can_have_shortcut(cmd))]
        for cmd in chosen:
            act = QAction(cmd.label, self.window)
            act.setObjectName(object_name(cmd.id))
            self.window.addAction(act)
            self.manager.registerAction(act, cmd.shortcut if has_shortcut(cmd) else "")
            act.triggered.connect(lambda _checked=False, cid=cmd.id: self._run(cid))
            self.actions[cmd.id] = act
        for cmd in chosen:
            res = resolve(cmd)
            target = res.action
            if target is None and res.callback is not None and res.available:
                self._callbacks[cmd.id] = (lambda c=cmd: trigger(c)) if trigger is not None else res.callback
                continue
            if target is None:
                self.actions[cmd.id].setEnabled(False)
                continue
            self._targets[cmd.id] = target
            if hub is not None:
                hub.connect(target, "changed", self._sync)
            else:
                target.changed.connect(self._sync)
        self._sync()

    def _sync(self):
        for cid, target in self._targets.items():
            try:
                self.actions[cid].setEnabled(target.isEnabled())
            except RuntimeError:     # Aktion des Befehls schon gelöscht
                pass

    def _run(self, cid):
        target = self._targets.get(cid)
        if target is not None and target.isEnabled():
            target.trigger()
            return
        callback = self._callbacks.get(cid)
        if callback is not None:
            callback()

    def text(self, cid, fmt=QKeySequence.SequenceFormat.NativeText):
        """Wirksames Kürzel eines Befehls (leer: keins oder in QGIS gelöscht)."""
        act = self.actions.get(cid)
        if act is None or act.shortcut().isEmpty():
            return None
        return act.shortcut().toString(fmt)

    def entries(self):
        """[(Befehls-ID, Beschriftung, wirksames Kürzel)] für die Anzeige in den Einstellungen."""
        return [(cid, act.text(), self.text(cid) or "") for cid, act in self.actions.items()]

    def uninstall(self):
        for target in self._targets.values():
            try:
                target.changed.disconnect(self._sync)
            except (TypeError, RuntimeError):
                pass
        self._targets = {}
        self._callbacks = {}
        for act in self.actions.values():
            self.manager.unregisterAction(act)
            self.window.removeAction(act)
            act.setParent(None)
            lifetime.dispose(act)
        self.actions = {}
