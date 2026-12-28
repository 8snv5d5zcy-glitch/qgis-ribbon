"""Kontext-Zustand aus QGIS-Signalen (ereignisgesteuert, kein Polling).

``ContextState`` hört auf den Wechsel des aktiven Layers und auf die
Signale dieses einen Layers (Bearbeitung, Auswahl). Mehrere Signale in
schneller Folge werden mit einem ``QTimer`` (Intervall 0) zu einer
Aktualisierung zusammengefasst. Der Empfänger bekommt den neuen
``Snapshot`` und die seitdem eingetretenen Ereignisse.

Signalverbindungen:

- zu ``iface`` über den zentralen ``SignalHub`` des Plugins;
- zum aktiven Layer über einen eigenen Hub, der bei jedem Layerwechsel
  und beim Entladen geleert wird. So hängen nie Verbindungen an Layern,
  die nicht mehr aktiv sind (keine Lecks, keine Doppelaufrufe).
"""

import dataclasses
import time

from qgis.core import (QgsLayerTreeGroup, QgsMeshLayer, QgsPointCloudLayer, QgsRasterLayer,
                       QgsRuleBasedLabeling, QgsVectorLayer, QgsVectorTileLayer)
from qgis.PyQt import sip
from qgis.PyQt.QtCore import QTimer

from ..core.conditions import Snapshot
from ..features.georef import session as georef_session
from ..features.map_tabs import controller as map_tabs
from .field_ops import field_caps
from ..kit.signals import SignalHub


def layer_kind(layer):
    if layer is None:
        return None
    if isinstance(layer, QgsVectorLayer):
        return "vector" if layer.isSpatial() else "table"
    if isinstance(layer, QgsRasterLayer):
        return "raster"
    if isinstance(layer, QgsVectorTileLayer):
        return "vector_tile"
    if isinstance(layer, QgsPointCloudLayer):
        return "point_cloud"
    if isinstance(layer, QgsMeshLayer):
        return "mesh"
    return "other"


def current_group(iface):
    """Gewählte Gruppe der Layerliste, wenn kein Layer aktiv ist, sonst None.

    Ohne Auswahl meldet die Layerliste die Wurzel als aktuellen Knoten; sie
    zählt nicht als Gruppe.
    """
    if iface.activeLayer() is not None or not hasattr(iface, "layerTreeView"):
        return None
    view = iface.layerTreeView()
    node = view.currentNode() if view is not None else None
    if isinstance(node, QgsLayerTreeGroup) and node.parent() is not None:
        return node
    return None


def watch_tree_selection(iface, hub, slot):
    """``slot`` bei jedem Wechsel des aktuellen Knotens der Layerliste (auch Gruppe zu Gruppe)."""
    view = iface.layerTreeView() if hasattr(iface, "layerTreeView") else None
    model = view.selectionModel() if view is not None else None
    if model is not None:
        hub.connect(model, "currentChanged", slot)


def several_layers(iface):
    """Sind in der Layerliste mehrere Layer gewählt? (Layer in gewählten Gruppen zählen nicht)"""
    view = iface.layerTreeView() if hasattr(iface, "layerTreeView") else None
    return view is not None and len(view.selectedLayers()) > 1


def snapshot(layer, group=None):
    """QGIS-Layer (oder gewählte Gruppe) -> ``Snapshot``."""
    if layer is None and group is not None:
        return Snapshot(layer_kind="group")
    kind = layer_kind(layer)
    if kind in ("vector", "table"):
        return Snapshot(layer_kind=kind, editable=layer.isEditable(),
                        has_selection=layer.selectedFeatureCount() > 0,
                        field_caps=field_caps(layer),
                        label_classes=isinstance(layer.labeling(), QgsRuleBasedLabeling))
    return Snapshot(layer_kind=kind)


class ContextState(object):
    def __init__(self, iface, hub, listener, tables=None, map_tabs=None):
        self.iface = iface
        self.tables = tables            # TableWatch: zuletzt aktive Attributtabelle (Kontext-Tab)
        self.map_tabs = map_tabs        # MapTabController: Thema und Abweichung des aktiven Kartenreiters
        self.hub = hub
        self.listener = listener        # listener(snapshot, events)
        self.layer_hub = SignalHub()    # nur Signale des aktiven Layers
        self.tree_hub = SignalHub()     # Auswahl der Layerliste (Modell kann wechseln)
        self._tree_model = None
        self.layer = None
        self.events = []
        self.updates = 0                # Zähler für Tests und Messung
        self.last_update_ms = None      # Messpunkt
        self._timer = QTimer()
        self._timer.setSingleShot(True)
        self._timer.setInterval(0)
        self._timer.timeout.connect(self._flush)
        self._running = False

    def start(self):
        """Signale verbinden und den Ausgangszustand sofort liefern."""
        self._running = True
        self.hub.connect(self.iface, "currentLayerChanged", self._on_layer_changed)
        watch_tree_selection(self.iface, self.hub, self.schedule)
        self._watch_tree()
        georef = georef_session.manager()
        if georef is not None:
            # Die Verwaltung lebt länger als dieser Zustand: Verbindungen über den Hub des Plugins
            self.hub.connect(georef, "changed", self.schedule)
            self.hub.connect(georef, "started", self._on_georef_started)
        if self.tables is not None:
            self.hub.connect(self.tables, "activeChanged", self.schedule)
        if self.map_tabs is not None:
            self.hub.connect(self.map_tabs, "changed", self.schedule)
            self.hub.connect(self.map_tabs, "dirtyChanged", self.schedule)
        self._watch(self.iface.activeLayer())
        self._flush()

    def stop(self):
        self._running = False
        self._timer.stop()
        self.layer_hub.disconnect_all()
        self.tree_hub.disconnect_all()
        self._tree_model = None
        self.layer = None
        self.events = []

    # Signale
    def _watch(self, layer):
        self.layer_hub.disconnect_all()
        if layer is not None and sip.isdeleted(layer):
            layer = None
        self.layer = layer
        if layer is None:
            return
        self.layer_hub.connect(layer, "willBeDeleted", self._on_layer_deleted)
        if isinstance(layer, QgsVectorLayer):
            self.layer_hub.connect(layer, "editingStarted", self._on_editing_started)
            self.layer_hub.connect(layer, "editingStopped", self.schedule)
            self.layer_hub.connect(layer, "selectionChanged", self.schedule)
            # Der Beschriftungsmodus (einfach/Klassen) hat kein eigenes Signal; Änderungen
            # darüber melden styleChanged bzw. repaintRequested.
            self.layer_hub.connect(layer, "styleChanged", self.schedule)
            self.layer_hub.connect(layer, "repaintRequested", self.schedule)

    def _watch_tree(self):
        """Mehrfachauswahl der Layerliste beobachten; bekommt die Ansicht ein neues Auswahlmodell, neu verbinden."""
        view = self.iface.layerTreeView() if hasattr(self.iface, "layerTreeView") else None
        model = view.selectionModel() if view is not None else None
        if model is self._tree_model:
            return
        self.tree_hub.disconnect_all()
        self._tree_model = model
        if model is not None:
            self.tree_hub.connect(model, "selectionChanged", self.schedule)

    def _on_layer_changed(self, layer):
        if layer is not self.layer:
            self._watch(layer)
        self._watch_tree()
        self.schedule()

    def _on_layer_deleted(self):
        self.layer_hub.disconnect_all()
        self.layer = None
        self.schedule()

    def _on_editing_started(self):
        self.events.append("editing_started")
        self.schedule()

    def _on_georef_started(self):
        self.events.append("georef_started")
        self.schedule()

    def schedule(self, *_args):
        """Aktualisierung anstoßen; mehrere Aufrufe bis zur Ereignisschleife zählen einmal."""
        if self._running and not self._timer.isActive():
            self._timer.start()

    def _flush(self):
        if not self._running:
            return
        start = time.perf_counter()
        events, self.events = tuple(self.events), []
        snap = snapshot(self.layer, current_group(self.iface))
        if georef_session.active():
            snap = dataclasses.replace(snap, georef=True)
        if self.tables is not None and self.tables.active is not None:
            snap = dataclasses.replace(snap, table_active=True)
        self._watch_tree()
        if several_layers(self.iface):
            snap = dataclasses.replace(snap, several_layers=True)
        # gestoppt oder Willkommensseite statt Karte: Befehle grau
        if self.map_tabs is not None and map_tabs.running() is self.map_tabs and self.map_tabs.map_shown():
            themed = self.map_tabs.has_theme()
            snap = dataclasses.replace(snap, map_tabs=True, map_tab_themed=themed,
                                       map_tab_unsaved=self.map_tabs.dirty or not themed)
        self.listener(snap, events)
        self.updates += 1
        self.last_update_ms = (time.perf_counter() - start) * 1000.0
