"""Hülle eines Einzel-Plugins: startet genau eine Funktion aus ``features/`` und räumt beim Entladen auf.

Die Funktion kommt aus ``feature_def`` (beim Bauen erzeugt). Vorrang hat das Gesamtplugin QGIS Ribbon:
Meldet es sich für dieselbe Funktion, stoppt diese Hülle und zeigt einmal einen Hinweis; verlässt es
QGIS, startet sie wieder (``kit/claims.py``).
"""
import importlib

from qgis.core import Qgis
from qgis.PyQt.QtCore import QTimer
from qgis.PyQt.QtWidgets import QAction, QToolBar

from . import feature_def as fd
from .kit import claims, lifetime
from .kit.command_env import CommandEnv
from .kit.i18n import tr
from .kit.signals import SignalHub, keep_foreign_wrappers

OWNER = fd.PLUGIN_ID


def _attr(obj, path):
    for part in path.split("."):
        obj = getattr(obj, part)
    return obj


class StandalonePlugin(object):
    def __init__(self, iface):
        self.iface = iface
        self.feature = None
        self.settings = None
        self.action = None
        self.actions = []
        self.hub = None
        self.env = None
        self.toolbar = None
        self._menu_title = None
        self._told = False
        self._timer = None

    # QGIS
    def initGui(self):
        self._try_start()

    def unload(self):
        self._stop()
        if self._timer is not None:
            self._timer.stop()
            lifetime.dispose(self._timer)
            self._timer = None
        claims.release_all(OWNER)
        lifetime.reset()

    # Start und Stopp
    def _try_start(self):
        if self.feature is not None:
            return
        if not claims.claim(fd.FEATURE_ID, OWNER, claims.EINZEL, self._revoked, self._available):
            self._tell()
            return
        module = importlib.import_module(".features.%s.feature" % fd.FEATURE_ID, __package__)
        settings_module = (importlib.import_module(".features.%s.settings" % fd.FEATURE_ID, __package__)
                           if fd.SETTINGS_CLASS else None)
        self.settings = getattr(settings_module, fd.SETTINGS_CLASS)() if fd.SETTINGS_CLASS else None
        self.feature = getattr(module, fd.FEATURE_CLASS)(self.iface, self.settings)
        self.feature.start()
        self.feature.install()
        self._add_menu()
        self._add_commands()

    def _stop(self):
        keep_foreign_wrappers()
        self._remove_commands()
        self._remove_menu()
        if self.feature is not None:
            self.feature.stop()
            self.feature = None
        self.settings = None

    def _revoked(self):
        """QGIS Ribbon übernimmt die Funktion."""
        self._stop()
        self._tell()

    def _available(self):
        """QGIS Ribbon hat die Funktion freigegeben: nicht im Entladen des anderen Plugins starten."""
        if self._timer is None:
            self._timer = QTimer()
            self._timer.setSingleShot(True)
            self._timer.timeout.connect(self._try_start)
        self._timer.start(0)

    def _tell(self):
        if self._told:
            return
        self._told = True
        self.iface.messageBar().pushMessage(
            fd.NAME, tr("This function is provided by QGIS Ribbon while it is active."),
            level=Qgis.MessageLevel.Info, duration=8)

    # Menü unter „Erweiterungen“
    def _add_menu(self):
        toggle = fd.TOGGLE
        self._menu_title = tr(fd.NAME)
        if toggle is None:
            return
        self.action = QAction(tr(toggle["text"]), self.iface.mainWindow())
        self.action.setObjectName(fd.PLUGIN_ID + "_toggle")
        self.action.setCheckable(True)
        self.action.setChecked(bool(_attr(self.settings, toggle["get"])()))
        self.action.toggled.connect(self._toggled)
        self.iface.addPluginToMenu(self._menu_title, self.action)

    def _remove_menu(self):
        if self.action is None:
            return
        self.iface.removePluginMenu(self._menu_title, self.action)
        self.action.toggled.disconnect(self._toggled)
        self.action.setParent(None)
        lifetime.dispose(self.action)
        self.action = None

    def _toggled(self, on):
        if self.feature is not None:   # ``apply`` speichert die Einstellung selbst
            _attr(self.feature, fd.TOGGLE["apply"])(on)

    # Befehle der Funktion (Menü und Leiste), aus den Fabriken der Funktion
    def _add_commands(self):
        if not fd.COMMANDS:
            return
        commands = importlib.import_module(".features.%s.commands" % fd.FEATURE_ID, __package__)
        self.hub = SignalHub()
        self.env = CommandEnv(self.iface, None, None, self.hub)
        self.toolbar = QToolBar(tr(fd.NAME), self.iface.mainWindow())
        self.toolbar.setObjectName(fd.PLUGIN_ID + "_toolbar")
        self.iface.mainWindow().addToolBar(self.toolbar)
        for command_id, label in fd.COMMANDS:
            command = _Command(command_id, tr(label))
            made = commands.BUTTONS[command_id](self.env, command)
            if callable(made) and not isinstance(made, QAction):
                action = QAction(command.label, self.iface.mainWindow())
                action.triggered.connect(lambda _c=False, run=made: run())
                self.env.keep(action)
                made = action
            made.setObjectName(command_id)
            self.actions.append(made)
            self.iface.addPluginToMenu(self._menu_title, made)
            self.toolbar.addAction(made)

    def _remove_commands(self):
        for action in self.actions:
            self.iface.removePluginMenu(self._menu_title, action)
        self.actions = []
        if self.toolbar is not None:
            self.iface.mainWindow().removeToolBar(self.toolbar)
            lifetime.dispose(self.toolbar)
            self.toolbar = None
        if self.env is not None:
            self.env.close()
            self.env = None
        if self.hub is not None:
            self.hub.disconnect_all()
            self.hub = None


class _Command(object):
    """Was die Fabriken der Funktion von einer Befehlsdefinition lesen: Kennung, Beschriftung, Quelle."""

    def __init__(self, command_id, label):
        self.id = command_id
        self.label = label
        self.source = {"type": "custom", "id": command_id}
