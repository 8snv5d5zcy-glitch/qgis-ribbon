"""Eigener Stil je Kartenreiter.

Ein Kartenthema merkt sich je Layer den benannten Stil aus der Stilverwaltung des Layers. Steht
derselbe Stilname in mehreren Themen, würde eine Stiländerung in einem Reiter alle diese Themen
ändern. Bei der ersten solchen Änderung legt ``TabStyles`` deshalb einen eigenen benannten Stil für
den Reiter an (Name nach dem Reiter), setzt ihn im Thema des Reiters ein und stellt den geteilten
Stil für die anderen Themen wieder her.

Den alten Stil liefert QGIS nicht: ``styleChanged`` und ``rendererChanged`` kommen erst nach der
Änderung. ``TabStyles`` hält deshalb eine Kopie des Stils des aktiven Layers (geändert wird fast
immer der aktive: Layereigenschaften, Layer-Darstellung, Ribbon-Befehle). Die Kopie entsteht beim
Wechsel des aktiven Layers, nach einem Reiterwechsel und nach jeder Stiländerung (3.44 rund 5 ms,
QGIS 4 rund 1 ms je Layer). Änderungen an anderen Layern (Python, Plugins) bleiben geteilt.

Legendenhaken (Kategorien, Klassen, Regeln an/aus) senden ebenfalls ``styleChanged``; sie stehen im
Thema selbst (``checkedLegendItems``) und lösen keinen eigenen Stil aus. Verglichen wird deshalb der
Stil ohne diese Haken (``core.map_tabs.style_without_checks``).

Der gemerkte Layer kann gelöscht sein, wenn ``currentLayerChanged`` kommt (Projekt schließen oder
Layer entfernen). Seine Verbindungen stehen deshalb in ``_slots``; vor jedem Zugriff prüft
``alive``, ob es ihn noch gibt.
"""
from qgis.core import QgsMapLayerStyle, QgsProject

from . import core
from ...kit.signals import SignalHub, alive


class TabStyles(object):
    """Hängt an ``MapTabController``; ``start``/``stop`` mit ihm."""

    def __init__(self, controller):
        self.controller = controller
        self.iface = controller.iface
        self.hub = SignalHub()
        self.layer = None
        self.copy = None             # (Stilname, QgsMapLayerStyle) des aktiven Layers vor einer Änderung
        self._slots = ()              # Verbindungen zum gemerkten Layer und seiner Stilverwaltung
        self._busy = False
        self.own_styles = []          # (Layer-ID, Stilname, Thema) zuletzt angelegter Stile (Meldung, Tests)

    def start(self):
        self.hub.connect(self.iface, "currentLayerChanged", self._layer_changed)
        self._layer_changed(self.iface.activeLayer())

    def stop(self):
        self.hub.disconnect_all()
        self._slots = ()
        self.layer = None
        self.copy = None

    # Kopie des aktiven Layers
    def _layer_changed(self, layer):
        # Nicht über den alten Layer gehen: Beim Schließen des Projekts ist er schon gelöscht
        for sender, name, slot in self._slots:
            self.hub.disconnect(sender, name, slot)       # gelöschter Sender: nur vergessen
        self._slots = ()
        self.layer = layer
        self.copy = None
        if not alive(layer) or not hasattr(layer, "styleManager"):
            self.layer = None
            return
        self._slots = self._layer_slots(layer)
        for sender, name, slot in self._slots:
            self.hub.connect(sender, name, slot)
        self.refresh()

    def _layer_slots(self, layer):
        # Stil umbenannt oder gewechselt (Stilverwaltung): Kopie mit neuem Namen
        manager = layer.styleManager()
        return ((layer, "styleChanged", self._style_changed), (manager, "styleRenamed", self.refresh),
                (manager, "currentStyleChanged", self.refresh))

    def refresh(self, *_args):
        """Kopie neu nehmen (nach Reiterwechsel, eigener Änderung, Umbenennen in der Stilverwaltung)."""
        layer = self.layer
        if not alive(layer):
            self.layer = None
            self.copy = None
            return
        try:
            style = QgsMapLayerStyle()
            style.readFromLayer(layer)
            self.copy = (layer.styleManager().currentStyle(), style)
        except RuntimeError:          # Layer gelöscht
            self.layer = None
            self.copy = None

    # Änderung
    def _theme_styles(self, layer_id):
        """Thema -> Stilname dieses Layers (None: Thema legt keinen Stil fest)."""
        themes = QgsProject.instance().mapThemeCollection()
        out = {}
        for name in themes.mapThemes():
            out[name] = None
            for rec in themes.mapThemeState(name).layerRecords():
                if rec.layer() is not None and rec.layer().id() == layer_id:
                    out[name] = rec.currentStyle if rec.usingCurrentStyle else None
                    break
        return out

    def _style_changed(self):
        if self._busy or self.controller.applying:
            return
        layer, copy = self.layer, self.copy
        if not alive(layer) or copy is None:
            return self.refresh()
        tab = self.controller.model.current()
        manager = layer.styleManager()
        current = manager.currentStyle()
        if (tab.theme is None or copy[0] != current
                or not core.shares_style(tab.theme, current, self._theme_styles(layer.id()))):
            return self.refresh()
        live = QgsMapLayerStyle()
        live.readFromLayer(layer)
        if core.style_without_checks(live.xmlData()) == core.style_without_checks(copy[1].xmlData()):
            return self.refresh()             # nur Legendenhaken: stehen im Thema selbst
        self._split(layer, tab, current, copy[1])
        self.refresh()

    def _split(self, layer, tab, shared, old):
        manager = layer.styleManager()
        name = core.free_name(tab.name, manager.styles())
        live = QgsMapLayerStyle()
        live.readFromLayer(layer)
        self._busy = True
        try:
            # Nicht ``renameStyle``: QGIS benennt den Stil dann auch in allen Kartenthemen um
            manager.addStyle(name, live)
            manager.setCurrentStyle(name)
            manager.removeStyle(shared)            # geteilten Stil auf den Stand vor der Änderung
            manager.addStyle(shared, old)
            themes = QgsProject.instance().mapThemeCollection()
            state = themes.mapThemeState(tab.theme)
            records = []
            for rec in state.layerRecords():
                if rec.layer() is not None and rec.layer().id() == layer.id():
                    rec.usingCurrentStyle = True
                    rec.currentStyle = name
                records.append(rec)
            state.setLayerRecords(records)
            themes.update(tab.theme, state)
        finally:
            self._busy = False
        self.own_styles.append((layer.id(), name, tab.theme))
        self.controller.ownStyleCreated.emit(layer.name(), name)
