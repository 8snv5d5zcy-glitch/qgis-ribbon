"""Identifizieren, Auswählen und Messen in zusätzlichen Kartenansichten.

QGIS bindet seine Kartenwerkzeuge nur an die Hauptkarte; eine Ansicht aus „Neue Kartenansicht“
kann nur verschieben und zoomen. ``ViewToolController`` gibt jeder Ansicht eigene Werkzeuge:

- Welches gilt, folgt dem Werkzeug der Hauptkarte (Signal ``mapToolSet``): Identifizieren, ein
  Auswahlwerkzeug oder Messen wird in den Ansichten zum passenden eigenen Werkzeug, jedes andere
  Werkzeug (Digitalisieren, Beschriften …) lässt die Ansichten beim Verschieben.
- Ein Dropdown in der Leiste jeder Ansicht wählt das Werkzeug nur für diese Ansicht, bis die
  Hauptkarte ein neues Werkzeug bekommt.
- Neue Ansichten erkennt ein Ereignisfilter auf dem Hauptfenster (Dock kommt hinzu), kein Abfragen.
- Das Ergebnisfenster von QGIS hängt an der Hauptkarte und ist aus Python nicht erreichbar (Sonde);
  Treffer zeigt ein eigenes kleines Fenster, Doppelklick öffnet das Objektformular.

``stop`` setzt in jeder Ansicht das ursprüngliche Werkzeug wieder und nimmt das Dropdown aus der Leiste.
"""

from qgis.core import (Qgis, QgsApplication, QgsDistanceArea, QgsExpression, QgsExpressionContext,
                       QgsExpressionContextUtils, QgsFeatureRequest, QgsGeometry, QgsPointXY, QgsProject, QgsRectangle)
from qgis.gui import QgsMapTool, QgsMapToolIdentify, QgsRubberBand
from qgis.PyQt import sip
from qgis.PyQt.QtCore import QEvent, QLocale, QObject, Qt, QTimer
from qgis.PyQt.QtGui import QColor
from qgis.PyQt.QtWidgets import (QActionGroup, QDialog, QDockWidget, QLabel, QMenu, QToolBar, QToolButton,
                                 QTreeWidget, QTreeWidgetItem, QVBoxLayout)

from ..core import view_tools as core
from ..kit.i18n import tr
from .layer_ops import is_vector
from .map_tools import selection_behavior
from ..kit.signals import SignalHub
from ..kit import lifetime

PAN = "pan"
BAND_COLOR = QColor(255, 0, 0, 160)
FILL_COLOR = QColor(255, 0, 0, 40)

_ICONS = {PAN: "/mActionPan.svg", core.IDENTIFY: "/mActionIdentify.svg",
          core.SELECT: "/mActionSelectRectangle.svg", core.MEASURE_LINE: "/mActionMeasure.svg",
          core.MEASURE_AREA: "/mActionMeasureArea.svg"}


def _labels():
    return ((PAN, tr("Pan")), (core.IDENTIFY, tr("Identify Features")), (core.SELECT, tr("Select Features")),
            (core.MEASURE_LINE, tr("Measure Line")), (core.MEASURE_AREA, tr("Measure Area")))


def alive(obj):
    return obj is not None and not sip.isdeleted(obj)


# Werkzeuge
class _BandTool(QgsMapTool):
    """Gemeinsam: Gummiband anlegen, leeren und beim Abbau aus der Szene nehmen."""

    def __init__(self, canvas, geometry_type):
        QgsMapTool.__init__(self, canvas)
        self._type = geometry_type
        self._band = None
        self.setCursor(Qt.CursorShape.CrossCursor)

    def band(self):
        if self._band is None:
            self._band = QgsRubberBand(self.canvas(), self._type)
            self._band.setColor(BAND_COLOR)
            self._band.setFillColor(FILL_COLOR)
            self._band.setWidth(2)
        return self._band

    def reset(self):
        if self._band is not None:
            self._band.reset(self._type)

    def deactivate(self):
        self.reset()
        QgsMapTool.deactivate(self)

    def close(self):
        self.reset()
        if self._band is not None:
            self.canvas().scene().removeItem(self._band)
            self._band = None


class SelectTool(_BandTool):
    """Rechteck aufziehen oder klicken: Objekte des aktiven Vektorlayers wählen (Umschalt/Strg wie QGIS)."""

    def __init__(self, canvas, controller):
        _BandTool.__init__(self, canvas, Qgis.GeometryType.Polygon)
        self.controller = controller
        self._start = None

    def canvasPressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._start = (event.pixelPoint(), QgsPointXY(event.mapPoint()))

    def canvasMoveEvent(self, event):
        if self._start is not None:
            rect = QgsRectangle(self._start[1], QgsPointXY(event.mapPoint()))
            self.band().setToGeometry(QgsGeometry.fromRect(rect), None)

    def canvasReleaseEvent(self, event):
        if self._start is None or event.button() != Qt.MouseButton.LeftButton:
            return
        (pixel, start), self._start = self._start, None
        self.reset()
        end, there = event.pixelPoint(), QgsPointXY(event.mapPoint())
        if core.is_click((pixel.x(), pixel.y()), (end.x(), end.y())):
            r = QgsMapTool.searchRadiusMU(self.canvas())
            rect = QgsRectangle(there.x() - r, there.y() - r, there.x() + r, there.y() + r)
            self.select(rect, event.modifiers(), single=True)
        else:
            self.select(QgsRectangle(start, there), event.modifiers())

    def deactivate(self):
        self._start = None
        _BandTool.deactivate(self)

    def select(self, rect, modifiers=Qt.KeyboardModifier.NoModifier, single=False):
        """Rechteck in Kartenkoordinaten der Ansicht; ``single`` (Klick) nimmt wie QGIS nur ein Objekt.
        Gibt die Zahl gewählter Objekte zurück."""
        layer = self.controller.iface.activeLayer()
        if not is_vector(layer):
            self.controller.iface.messageBar().pushInfo(tr("Select Features"),
                                                        tr("Choose a vector layer in the Layers panel."))
            return None
        area = self.canvas().mapSettings().mapToLayerCoordinates(layer, rect)
        if single:
            request = (QgsFeatureRequest().setFilterRect(area).setNoAttributes()
                       .setFlags(QgsFeatureRequest.Flag.ExactIntersect))
            point = QgsGeometry.fromPointXY(area.center())
            near = min(((f.geometry().distance(point), f.id()) for f in layer.getFeatures(request)
                        if f.hasGeometry()), default=None)
            layer.selectByIds([near[1]] if near else [], selection_behavior(modifiers))
        else:
            layer.selectByRect(area, selection_behavior(modifiers))
        return layer.selectedFeatureCount()


class MeasureTool(_BandTool):
    """Strecke oder Fläche messen (Ellipsoid des Projekts). Linksklick setzt Punkte, Rechtsklick beendet."""

    def __init__(self, canvas, area):
        _BandTool.__init__(self, canvas, Qgis.GeometryType.Polygon if area else Qgis.GeometryType.Line)
        self.area = area
        self.points = []
        self._done = False
        self.label = None

    def _label(self):
        if self.label is None:
            self.label = QLabel(self.canvas())
            self.label.setObjectName("ribbon_view_measure")
            self.label.setStyleSheet("QLabel { background: rgba(255, 255, 255, 220); color: #202020;"
                                     " border: 1px solid #909090; padding: 3px 6px; }")
            self.label.move(8, 8)
        return self.label

    def measure(self, points):
        """Strecke in m oder Fläche in m² der Punkte (Karten-KBS der Ansicht)."""
        project = QgsProject.instance()
        d = QgsDistanceArea()
        d.setSourceCrs(self.canvas().mapSettings().destinationCrs(), project.transformContext())
        d.setEllipsoid(project.ellipsoid())
        if self.area:
            if len(points) < 3:
                return 0.0
            return d.convertAreaMeasurement(d.measurePolygon(points + [points[0]]), Qgis.AreaUnit.SquareMeters)
        if len(points) < 2:
            return 0.0
        return d.convertLengthMeasurement(d.measureLine(points), Qgis.DistanceUnit.Meters)

    def text(self, value):
        number, digits, unit = (core.area_parts if self.area else core.length_parts)(value)
        shown = "%s %s" % (QLocale().toString(float(number), "f", digits), unit)
        return (tr("Area: %s") if self.area else tr("Length: %s")) % shown

    def _show(self, moving=None):
        points = self.points + ([moving] if moving is not None else [])
        if self.area:
            geom = QgsGeometry.fromPolygonXY([points]) if len(points) > 2 else QgsGeometry()
        else:
            geom = QgsGeometry.fromPolylineXY(points) if len(points) > 1 else QgsGeometry()
        self.band().setToGeometry(geom, None)
        label = self._label()
        label.setText(self.text(self.measure(points)))
        label.adjustSize()
        label.show()

    def canvasPressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            if self._done:
                self.points, self._done = [], False
            self.points.append(QgsPointXY(event.mapPoint()))
            self._show()
        elif event.button() == Qt.MouseButton.RightButton and self.points:
            self._done = True
            self._show()

    def canvasMoveEvent(self, event):
        if self.points and not self._done:
            self._show(QgsPointXY(event.mapPoint()))

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape:
            self.reset()
            event.accept()
        else:
            event.ignore()

    def reset(self):
        self.points, self._done = [], False
        _BandTool.reset(self)
        if alive(self.label):
            self.label.hide()

    def close(self):
        _BandTool.close(self)
        if alive(self.label):
            lifetime.dispose(self.label)
        self.label = None


class IdentifyTool(QgsMapToolIdentify):
    def __init__(self, canvas, controller):
        QgsMapToolIdentify.__init__(self, canvas)
        self.controller = controller

    def canvasReleaseEvent(self, event):
        if event.button() != Qt.MouseButton.LeftButton:
            return
        point = event.pixelPoint()
        self.controller.show_results(self.identify_at(point.x(), point.y()))

    def identify_at(self, x, y):
        """Treffer am Pixel (x, y) nach dem Abfragemodus von QGIS."""
        # Modus „Aktueller Layer“ liest den Layer der Karte, nicht den aktiven der Layerliste
        self.canvas().setCurrentLayer(self.controller.iface.activeLayer())
        return self.identify(int(x), int(y))

    def close(self):
        pass


# Ergebnisfenster
class ResultsDialog(QDialog):
    def __init__(self, iface):
        QDialog.__init__(self, iface.mainWindow())
        self.iface = iface
        self.setObjectName("ribbon_view_results")
        self.setWindowTitle(tr("Identify Results"))
        self.tree = QTreeWidget(self)
        self.tree.setHeaderLabels([tr("Feature"), tr("Value")])
        self.tree.itemDoubleClicked.connect(self._open)
        lay = QVBoxLayout(self)
        lay.addWidget(self.tree)
        self.resize(380, 320)
        self._hits = []

    def show_results(self, results):
        self.tree.clear()
        self._hits = []
        for r in results:
            layer = r.mLayer
            top = QTreeWidgetItem([layer.name(), _title(r)])
            if is_vector(layer):
                # Index statt id(): Qt übernimmt das Element, der Python-Wrapper ist danach ein anderer
                top.setData(0, Qt.ItemDataRole.UserRole, len(self._hits))
                self._hits.append((layer.id(), r.mFeature.id()))
                for field, value in zip(r.mFeature.fields().names(), r.mFeature.attributes()):
                    QTreeWidgetItem(top, [field, "" if value is None else str(value)])
            else:
                for field, value in r.mAttributes.items():
                    QTreeWidgetItem(top, [field, str(value)])
            self.tree.addTopLevelItem(top)
        if self.tree.topLevelItemCount():
            self.tree.topLevelItem(0).setExpanded(True)
        self.show()
        self.raise_()

    def _open(self, item, _column=0):
        while item.parent() is not None:
            item = item.parent()
        index = item.data(0, Qt.ItemDataRole.UserRole)
        if index is not None and 0 <= index < len(self._hits):
            layer_id, fid = self._hits[index]
            layer = QgsProject.instance().mapLayer(layer_id)     # Layer kann inzwischen entfernt sein
            if is_vector(layer):
                feature = layer.getFeature(fid)
                if feature.isValid():
                    self.iface.openFeatureForm(layer, feature, False, False)


def _title(result):
    layer, feature = result.mLayer, result.mFeature
    if not is_vector(layer):
        return result.mLabel or ""
    expression = QgsExpression(layer.displayExpression())
    context = QgsExpressionContext(QgsExpressionContextUtils.globalProjectLayerScopes(layer))
    context.setFeature(feature)
    value = expression.evaluate(context)
    return str(value) if value not in (None, "") else str(feature.id())


# Ansichten
def qgis_view_dock(canvas):
    """Dock einer QGIS-Kartenansicht oder None. Aufbau laut Sonde: Dock › QgsMapCanvasWidgetBase ›
    mMainWidget › Karte (Objektnamen aus der .ui-Datei von QGIS; die Dock-Klasse fehlt in ``qgis.gui``).
    Karten in Panels anderer Plugins haben diesen Aufbau nicht."""
    main = canvas.parentWidget()
    base = main.parentWidget() if main is not None else None
    dock = base.parentWidget() if base is not None else None
    if (main is not None and main.objectName() == "mMainWidget" and base is not None
            and base.objectName() == "QgsMapCanvasWidgetBase" and isinstance(dock, QDockWidget)):
        return dock
    return None


class _View(object):
    def __init__(self, canvas, dock):
        self.canvas = canvas
        self.dock = dock
        self.original = canvas.mapTool()
        self.tools = {}
        self.override = None
        self.button = None
        self.bar = None
        self.bar_action = None
        self.group = None


class ViewToolController(QObject):
    def __init__(self, iface, menu_style=None):
        QObject.__init__(self)
        self.iface = iface
        self.menu_style = menu_style   # Rückruf: Stylesheet für eigene Menüs (Design des Ribbons)
        self.hub = SignalHub()
        self.views = {}              # id(Karte) -> _View
        self.kind = None             # Werkzeug nach der Hauptkarte (None: Verschieben)
        self.results = None
        self._running = False

    # Lebenszyklus
    def start(self):
        if self._running:
            return
        self._running = True
        main = self.iface.mapCanvas()
        self.hub.connect(main, "mapToolSet", self._main_tool)
        self.kind = self._kind_of(main.mapTool())
        self.iface.mainWindow().installEventFilter(self)
        self.scan()

    def stop(self):
        if not self._running:
            return
        self._running = False
        mw = self.iface.mainWindow()
        if alive(mw):
            mw.removeEventFilter(self)
        self.hub.disconnect_all()
        for view in list(self.views.values()):
            self._release(view)
        self.views = {}
        if alive(self.results):
            self.results.close()
            lifetime.dispose(self.results)
        self.results = None

    def eventFilter(self, obj, event):  # noqa: N802 (Qt)
        # Beim Hinzufügen ist das Kind erst halb gebaut (noch kein QDockWidget): jedes Widget zählt,
        # geprüft wird nach dem Durchlauf, wenn auch die Karte der Ansicht steht
        if event.type() == QEvent.Type.ChildAdded and event.child().isWidgetType() and obj is self.iface.mainWindow():
            QTimer.singleShot(0, self.scan)
        return False

    # Ansichten finden und versorgen
    def canvases(self):
        main = self.iface.mapCanvas()
        getter = getattr(self.iface, "mapCanvases", None)
        return [c for c in (getter() if getter else []) if alive(c) and c is not main]

    def scan(self):
        if not self._running:
            return
        for canvas in self.canvases():
            if id(canvas) not in self.views:
                self._adopt(canvas)

    def _adopt(self, canvas):
        dock = qgis_view_dock(canvas)
        if dock is None:      # nur Ansichten von QGIS; Karten anderer Plugins bleiben unberührt
            return
        view = _View(canvas, dock)
        self.views[id(canvas)] = view
        # Das Dock geht vor der Karte: dort ist die Karte noch heil, Werkzeuge lassen sich lösen
        self.hub.connect(dock, "destroyed", lambda *_a, k=id(canvas): self._gone(k))
        self._add_button(view)
        self._apply(view)

    def _gone(self, key):
        view = self.views.pop(key, None)
        if view is not None:
            self._release(view, closing=True)
        self.hub.prune()

    def _release(self, view, closing=False):
        canvas = view.canvas
        if alive(canvas):
            self._leave_own(view)
            if not closing and alive(view.original):
                canvas.setMapTool(view.original)
            for tool in view.tools.values():
                tool.close()
                if not closing:
                    lifetime.dispose(tool)
        view.tools = {}
        if alive(view.bar) and view.bar_action is not None:
            view.bar.removeAction(view.bar_action)
            lifetime.dispose(view.bar_action)           # gehört der Leiste, removeAction löscht nicht
        if alive(view.button):
            lifetime.dispose(view.button)
        view.button = view.bar = view.bar_action = view.group = None

    @staticmethod
    def _leave_own(view):
        """Eigenes Werkzeug lösen, bevor das Verschieben-Werkzeug der Ansicht zurückkommt: es gilt in
        QGIS als vorübergehend, die Karte merkte sich sonst unser Werkzeug und kehrte später dorthin zurück."""
        current = view.canvas.mapTool()
        if current is not None and current in view.tools.values():
            view.canvas.unsetMapTool(current)

    def _add_button(self, view):
        bars = view.dock.findChildren(QToolBar) if view.dock is not None else []
        if not bars:
            return
        bar = bars[0]
        button = QToolButton(bar)
        button.setObjectName("ribbon_view_tools")
        button.setToolTip(tr("Tool in this map view"))
        button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        menu = QMenu(button)
        group = QActionGroup(menu)
        for kind, label in _labels():
            action = menu.addAction(QgsApplication.getThemeIcon(_ICONS[kind]), label)
            action.setCheckable(True)
            action.setData(kind)
            group.addAction(action)
        group.triggered.connect(lambda action, v=view: self.choose(v, action.data()))
        if self.menu_style is not None:
            menu.aboutToShow.connect(lambda m=menu: m.setStyleSheet(self.menu_style()))
        button.setMenu(menu)
        view.bar, view.button, view.group = bar, button, group
        view.bar_action = bar.addWidget(button)

    # Werkzeug wählen
    def _kind_of(self, tool):
        action = tool.action() if tool is not None else None
        return core.kind_for_action(action.objectName() if action is not None else None)

    def _main_tool(self, new, _old=None):
        kind = self._kind_of(new)
        if kind == self.kind:
            return
        self.kind = kind
        for view in self.views.values():
            view.override = None
            self._apply(view)

    def choose(self, view, kind):
        """Werkzeug nur für diese Ansicht (Dropdown der Leiste)."""
        view.override = kind
        self._apply(view)

    def current(self, view):
        return view.override or self.kind or PAN

    def tool(self, view, kind):
        tool = view.tools.get(kind)
        if tool is None:
            canvas = view.canvas
            if kind == core.IDENTIFY:
                tool = IdentifyTool(canvas, self)
            elif kind == core.SELECT:
                tool = SelectTool(canvas, self)
            else:
                tool = MeasureTool(canvas, kind == core.MEASURE_AREA)
            view.tools[kind] = tool
        return tool

    def _apply(self, view):
        canvas = view.canvas
        if not alive(canvas):
            return
        kind = self.current(view)
        if kind == PAN:
            self._leave_own(view)
            if alive(view.original):
                canvas.setMapTool(view.original)
        else:
            canvas.setMapTool(self.tool(view, kind))
        if view.button is not None and alive(view.button):
            view.button.setIcon(QgsApplication.getThemeIcon(_ICONS[kind]))
            for action in view.group.actions():
                action.setChecked(action.data() == kind)
                font = action.font()          # Haken neben Icons zeichnet Qt nicht: gewähltes fett
                font.setBold(action.data() == kind)
                action.setFont(font)

    # Ergebnisse
    def show_results(self, results):
        if not results:
            self.iface.messageBar().pushInfo(tr("Identify Results"), tr("No features found here."))
            return
        if not alive(self.results):
            self.results = ResultsDialog(self.iface)
        self.results.show_results(results)
