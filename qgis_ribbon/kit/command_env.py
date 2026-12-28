"""Umgebung und Grundklassen der eigenen Befehle, damit Funktionen sie auch ohne das Ribbon nutzen können.

``CommandEnv``: ``iface``, Beobachter des aktiven Layers, eigene Objekte (``keep``, ``shared``).
``StateAction``/``ToolAction``: QActions, deren Zustand aus dem aktiven Layer oder einer Sitzung gelesen wird.
"""
from qgis.PyQt.QtWidgets import QAction

from . import lifetime


class CommandEnv(object):
    """Umgebung der eigenen Befehle: ``iface``, Layer-Beobachter, eigene Objekte.

    Objekte, die Fabriken anlegen (QActions, Gruppen), werden über ``keep``
    festgehalten und in ``close`` gelöscht. ``shared`` legt ein Objekt je
    Schlüssel nur einmal an (z. B. gemeinsame Gruppe der Abfragemodi).
    Signale von QGIS-Objekten (Karte, Projekt) verbinden Befehle über ``hub``;
    der Hub wird beim Entladen zentral getrennt. ``host`` ist die Anordnung des
    Ribbons (``arrangements.Arrangements``) für Befehle, die den Ribbon selbst
    anpassen (Galerie anpassen); ohne Plugin None. ``designer`` ist das
    Layout-Fenster (``QgsLayoutDesignerInterface``), zu dem der Ribbon gehört;
    im Hauptfenster None. ``items`` ist die Auswahl dieses Fensters
    (``layout_state.LayoutSelection``), im Hauptfenster None.
    """

    def __init__(self, iface, layers=None, settings=None, hub=None, host=None, designer=None, items=None):
        self.iface = iface
        self.layers = layers        # LayerWatch oder None
        self.settings = settings    # QgsSettings (None: QGIS-Einstellungen; Tests: eigene Datei)
        self.hub = hub              # zentraler SignalHub (None: Befehle verbinden nichts)
        self.host = host            # Arrangements oder None
        self.designer = designer    # QgsLayoutDesignerInterface oder None
        self.items = items          # LayoutSelection des Layout-Fensters oder None
        self._owned = []
        self._shared = {}

    def keep(self, obj):
        self._owned.append(obj)
        return obj

    def shared(self, key, create):
        if key not in self._shared:
            self._shared[key] = self.keep(create())
        return self._shared[key]

    def close(self):
        self._shared.clear()
        while self._owned:
            obj = self._owned.pop()
            close = getattr(obj, "close_binding", None)
            if close is not None:
                close()
            if hasattr(obj, "deleteLater"):
                try:
                    lifetime.dispose(obj)
                except RuntimeError:
                    pass


class StateAction(QAction):
    """QAction, deren Zustand aus dem aktiven Layer (oder einer Einstellung) gelesen wird.

    ``read(layer) -> (enabled, checked)``; ``run(layer, checked)`` beim Auslösen.
    """

    def __init__(self, env, text, read, run, checkable=True, parent=None):
        QAction.__init__(self, text, parent)
        self._env = env
        self._read = read
        self._run = run
        self.setCheckable(checkable)
        self.triggered.connect(self._on_triggered)
        if env.layers is not None:
            env.layers.subscribe(self._on_layer)
        self.refresh()

    def layer(self):
        if self._env.layers is not None:
            return self._env.layers.active_layer()
        return self._env.iface.activeLayer()

    def refresh(self):
        enabled, checked = self._read(self.layer())
        self.setEnabled(bool(enabled))
        if self.isCheckable():
            self.setChecked(bool(checked))

    def _on_layer(self, _layer):
        self.refresh()

    def _on_triggered(self, checked=False):
        self._run(self.layer(), checked)
        self.refresh()

    def close_binding(self):
        if self._env.layers is not None:
            self._env.layers.unsubscribe(self._on_layer)


class ToolAction(StateAction):
    """Button eines eigenen Kartenwerkzeugs: abgehakt, solange das Werkzeug aktiv ist."""

    def __init__(self, env, text, tool, suitable):
        self.tool = tool
        self._canvas = env.iface.mapCanvas()
        self._suitable = suitable
        StateAction.__init__(self, env, text, self._read_tool, self._run_tool)
        if env.hub is not None:
            env.hub.connect(self._canvas, "mapToolSet", self._on_tool_set)

    def _read_tool(self, layer):
        return self._suitable(layer), self._canvas.mapTool() is self.tool

    def _run_tool(self, _layer, checked):
        if checked:
            self._canvas.setMapTool(self.tool)
        elif self._canvas.mapTool() is self.tool:
            self._canvas.unsetMapTool(self.tool)

    def _on_tool_set(self, *_args):
        self.refresh()

    def close_binding(self):
        StateAction.close_binding(self)
        if self._canvas.mapTool() is self.tool:
            self._canvas.unsetMapTool(self.tool)
        self.tool.close()
