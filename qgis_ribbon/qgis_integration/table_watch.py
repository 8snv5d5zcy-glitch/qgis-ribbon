"""Navigation in der Attributtabelle von QGIS (Alt+Hoch/Runter, Doppelklick auf die Zeilennummer, Edit-Trigger).

Ereignisgesteuert: ``QApplication.focusChanged`` meldet, wenn eine Attributtabelle (Fenster oder
angedockt) den Fokus bekommt. Dann

- hängt ein Ereignisfilter an dieser Tabelle (nur an der fokussierten) und fängt Alt+Hoch/Runter ab:
  nächste bzw. vorige Zeile, Objekt auswählen, hinzoomen, aufblinken;
- verbindet ``verticalHeader().sectionDoubleClicked`` (Doppelklick auf die Zeilennummer zoomt);
- setzt die Edit-Trigger auf Doppelklick und F2 (``EDIT_TRIGGERS``); der Wert von QGIS wird je
  Tabelle gemerkt und beim Abschalten und Entladen zurückgesetzt.

Liegt der Fokus auf der Karte oder dem Layerbaum, wirkt Alt+Hoch/Runter auf die zuletzt
fokussierte Tabelle, solange sie lebt. Layer und Objekt kommen aus dem Modell der Tabelle
(``layer()``, ``rowToId()``), unabhängig von Spalten und Sprache.

Aktive Tabelle (``active``, Signal ``activeChanged``): die Tabelle, deren Fenster zuletzt den Fokus
hatte (Tabelle, Filterzeile, Werkzeugleiste, Formular). Klicks ins Ribbon oder in Dialoge ändern
sie nicht; Karte und Layerbaum heben sie auf, ebenso das Löschen der Tabelle. Daran hängen der
Kontext-Tab „Attributtabelle“ (``table_active``) und die Befehle mit Quelltyp ``table_action``.
"""

from qgis.core import QgsCsException, QgsPointXY, QgsRectangle
from qgis.gui import QgsAttributeTableFilterModel
from qgis.PyQt import sip
from qgis.PyQt.QtCore import QEvent, QItemSelectionModel, QObject, Qt, pyqtSignal
from qgis.PyQt.QtWidgets import QAbstractItemView, QApplication, QTableView

from ..core import table_nav
from ..kit.signals import SignalHub, alive

TABLE_CLASS = "QgsAttributeTableView"
DIALOG_CLASS = "QgsAttributeTableDialog"
MODEL_CLASS = "QgsAttributeTableFilterModel"
EDIT_TRIGGERS = QAbstractItemView.EditTrigger.DoubleClicked | QAbstractItemView.EditTrigger.EditKeyPressed
KEYS = {Qt.Key.Key_Up: -1, Qt.Key.Key_Down: 1}


def table_of(widget):
    """Die Attributtabelle, zu der ``widget`` gehört (Tabelle, Viewport, Zellen-Editor), sonst ``None``.

    PyQt reicht die von QGIS (C++) gebaute Tabelle nur als ``QTableView`` herein (``isinstance`` mit
    ``QgsAttributeTableView`` greift nicht): erkannt wird sie am Klassennamen des Metaobjekts.
    """
    while widget is not None and alive(widget):
        if widget.metaObject().className() == TABLE_CLASS:
            return widget
        if widget.isWindow():
            return None
        widget = widget.parentWidget()
    return None


def table_model(view):
    """Filtermodell der Tabelle mit ``layer()`` und ``rowToId()`` oder ``None`` (anderes Modell).

    Auch das Modell kommt nur als ``QSortFilterProxyModel`` an; ``sip.cast`` macht daraus das
    ``QgsAttributeTableFilterModel``.
    """
    model = view.model()
    if model is None or model.metaObject().className() != MODEL_CLASS:
        return None
    return model if hasattr(model, "rowToId") else sip.cast(model, QgsAttributeTableFilterModel)


def _nav_step(event):
    """+1/-1 für Alt+Hoch/Runter (ohne weitere Modifikatoren), sonst ``None``."""
    mods = event.modifiers() & ~Qt.KeyboardModifier.KeypadModifier
    if mods != Qt.KeyboardModifier.AltModifier:
        return None
    return KEYS.get(event.key())


def table_dialog(view):
    """Das Fenster der Tabelle mit ihren Aktionen (``QgsAttributeTableDialog``), auch angedockt.

    ``view.window()`` wäre angedockt das Hauptfenster mit gleichnamigen Aktionen (``mActionToggleEditing``).
    """
    widget = view
    while widget is not None and alive(widget):
        if widget.metaObject().className() == DIALOG_CLASS:
            return widget
        widget = widget.parentWidget()
    return None


def table_in_dialog(widget):
    """Die Tabelle des Tabellenfensters, in dem ``widget`` liegt (Filterzeile, Werkzeugleiste, Formular)."""
    dialog = table_dialog(widget) if widget is not None else None
    if dialog is None:
        return None
    for view in dialog.findChildren(QTableView):
        if view.metaObject().className() == TABLE_CLASS:
            return view
    return None


def _inside(widget, roots):
    while widget is not None:
        if any(widget is root for root in roots):
            return True
        widget = widget.parentWidget()
    return False


class TableWatch(QObject):
    # Zuletzt aktive Tabelle gewechselt (Tabelle oder None): Kontext-Tab und Tabellenbefehle
    activeChanged = pyqtSignal(object)

    def __init__(self, iface, values):
        super().__init__()
        self.iface = iface
        self.app_hub = SignalHub()
        self.values = dict(values)
        self.focused = None        # Tabelle mit Ereignisfilter
        self.last = None           # zuletzt fokussierte Tabelle (für Karte und Layerbaum)
        self.tables = []           # gesehene Tabellen: [view, Edit-Trigger von QGIS]
        self.table_hub = SignalHub()
        self.others = []           # Karte und Layerbaum mit Ereignisfilter
        self.active = None         # aktive Tabelle: bis Karte oder Layerbaum den Fokus bekommen
        self.started = False

    # Lebenszyklus
    def start(self):
        if self.started:
            return
        self.started = True
        self.app_hub.connect(QApplication.instance(), "focusChanged", self._on_focus)
        self._on_focus(None, QApplication.focusWidget())

    def _watch_others(self, on):
        """Filter an Karte und Layerbaum nur, solange es eine Tabelle gibt (kein Python je Kartenereignis sonst)."""
        if on and not self.others:
            for widget in (self.iface.mapCanvas(), self._layer_tree()):
                if widget is not None:
                    widget.installEventFilter(self)
                    self.others.append(widget)
        elif not on:
            for widget in self.others:
                if alive(widget):
                    widget.removeEventFilter(self)
            self.others = []

    def stop(self):
        """Alles zurück: Filter weg, Edit-Trigger von QGIS, Verbindungen getrennt."""
        if not self.started:
            return
        self.started = False
        self.app_hub.disconnect_all()
        self._release_focused()
        self._watch_others(False)
        for view, original in self.tables:
            if alive(view):
                view.setEditTriggers(original)
        self.tables = []
        self.table_hub.disconnect_all()
        self.last = None
        self.active = None   # ohne Signal: Ribbon wird gerade abgebaut

    def apply(self, values):
        """Neue Einstellungen (Dialog): Edit-Trigger sofort nachziehen."""
        self.values = dict(values)
        for view, original in self.tables:
            if alive(view):
                view.setEditTriggers(EDIT_TRIGGERS if self.values["edit_guard"] else original)

    def _layer_tree(self):
        try:
            return self.iface.layerTreeView()
        except AttributeError:
            return None

    # Tabellen finden
    def _set_active(self, view):
        if view is not self.active:
            self.active = view
            self.activeChanged.emit(view)

    def _on_focus(self, _old, new):
        view = table_of(new)
        if view is None:
            in_window = table_in_dialog(new)
            if in_window is not None:
                # Filterzeile, Werkzeugleiste oder Formular des Tabellenfensters: Tab ja, Alt-Tasten nicht
                self._set_active(in_window)
                return
            # Klick ins Ribbon oder in einen Dialog lässt die Tabelle aktiv, Karte und Layerbaum nicht
            if new is not None and _inside(new, [w for w in (self.iface.mapCanvas(), self._layer_tree())
                                                 if w is not None]):
                self._set_active(None)
            return
        self._set_active(view)
        if view is self.focused:
            return
        self._release_focused()
        self._adopt(view)
        self.focused = view
        self.last = view
        view.installEventFilter(self)
        self._watch_others(True)

    def _release_focused(self):
        if self.focused is not None and alive(self.focused):
            self.focused.removeEventFilter(self)
        self.focused = None

    def _adopt(self, view):
        if any(seen is view for seen, _ in self.tables):
            return
        self.table_hub.prune()   # Verbindungen geschlossener Tabellen
        self.tables.append([view, view.editTriggers()])
        if self.values["edit_guard"]:
            view.setEditTriggers(EDIT_TRIGGERS)
        self.table_hub.connect(view.verticalHeader(), "sectionDoubleClicked",
                               lambda row, view=view: self._header_double_clicked(view, row))
        self.table_hub.connect(view, "destroyed", lambda _obj=None, view=view: self._forget(view))

    def _forget(self, view):
        self.tables = [entry for entry in self.tables if entry[0] is not view]
        if self.focused is view:
            self.focused = None
        if self.last is view:
            self.last = None
        if self.active is view:
            self._set_active(None)
        if not self.tables:
            self._watch_others(False)

    # Ereignisse
    def eventFilter(self, obj, event):  # noqa: N802 (Qt)
        kind = event.type()
        if kind not in (QEvent.Type.KeyPress, QEvent.Type.ShortcutOverride) or not self.values["keys"]:
            return False
        step = _nav_step(event)
        if step is None:
            return False
        view = obj if obj is self.focused else self.last
        if view is None or not alive(view):
            return False
        if kind == QEvent.Type.ShortcutOverride:
            event.accept()   # Kürzel von QGIS und anderen Plugins nicht auslösen
            return True
        self.navigate(view, step)
        return True

    def _header_double_clicked(self, view, row):
        if self.values["header"] and alive(view):
            self.go_to(view, row)

    # Navigation
    def navigate(self, view, step):
        model = table_model(view)
        if model is None:
            return
        current = view.currentIndex()
        row = table_nav.step_row(current.row() if current.isValid() else None, model.rowCount(), step)
        if row is not None:
            self.go_to(view, row)

    def go_to(self, view, row):
        """Zeile ``row`` aktuell machen, Objekt auswählen, hinzoomen und aufblinken lassen."""
        model = table_model(view)
        if model is None:
            return
        column = max(view.currentIndex().column(), 0)
        index = model.index(row, column)
        if not index.isValid():
            return
        layer = model.layer()
        fid = model.rowToId(index)
        layer.selectByIds([fid])
        # Die Auswahl kann die Zeilen ändern (Filter „Gewählte Objekte“): Zeile neu über die ID
        found = model.fidToIndex(fid)
        if found.isValid():
            index = model.index(found.row(), column)
            view.selectionModel().setCurrentIndex(index, QItemSelectionModel.SelectionFlag.NoUpdate)
            view.scrollTo(index)
        self.zoom(layer, fid)

    def zoom(self, layer, fid):
        feature = layer.getFeature(fid)
        if not feature.isValid() or not feature.hasGeometry():
            return
        canvas = self.iface.mapCanvas()
        try:
            box = canvas.mapSettings().layerExtentToOutputExtent(layer, feature.geometry().boundingBox())
        except QgsCsException:
            return   # nicht ins Bezugssystem der Karte umrechenbar: nur auswählen
        if box.isNull() or not box.isFinite():
            return
        settings = table_nav.ZoomSettings(self.values["margin"], self.values["min_scale"], self.values["fixed_scale"])
        kind, target, scale = table_nav.plan((box.xMinimum(), box.yMinimum(), box.xMaximum(), box.yMaximum()),
                                             settings, canvas.scale())
        if kind == "scale":
            canvas.setCenter(QgsPointXY(*target))
            canvas.zoomScale(scale)
        else:
            canvas.setExtent(QgsRectangle(*target))
            if scale and canvas.scale() < scale:
                canvas.zoomScale(scale)
        canvas.refresh()
        canvas.flashFeatureIds(layer, [fid])
