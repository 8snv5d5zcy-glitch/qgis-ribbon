"""Werkzeuge in zusätzlichen Kartenansichten (ViewToolController)."""

import pytest
from qgis.core import (QgsCoordinateReferenceSystem, QgsFeature, QgsGeometry, QgsPointXY, QgsProject, QgsRectangle,
                       QgsVectorLayer)
from qgis.gui import QgsMapCanvas, QgsMapToolPan
from qgis.PyQt.QtCore import QCoreApplication, QEvent, Qt
from qgis.PyQt.QtWidgets import QAction, QApplication, QDockWidget, QToolBar, QVBoxLayout, QWidget, QWidgetAction

from qgis_ribbon.core import view_tools as core
from qgis_ribbon.qgis_integration import view_tools
from qgis_ribbon.qgis_integration.view_tools import IdentifyTool, MeasureTool, SelectTool, ViewToolController


def settle(n=5):
    for _ in range(n):
        QApplication.processEvents()


def flush_deletes():
    for _ in range(3):
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        QApplication.processEvents()


def make_view(mw, name="Ansicht 1"):
    """Wie QGIS „Neue Kartenansicht“: Dock › Widget › Leiste und Karte."""
    dock = QDockWidget(mw)
    body = QWidget(dock)
    body.setObjectName("QgsMapCanvasWidgetBase")
    bar = QToolBar(body)
    bar.addAction(QAction("Zoom", bar))
    inner = QWidget(body)
    inner.setObjectName("mMainWidget")
    canvas = QgsMapCanvas(inner)
    canvas.setObjectName(name)
    QVBoxLayout(inner).addWidget(canvas)
    lay = QVBoxLayout(body)
    lay.addWidget(bar)
    lay.addWidget(inner)
    dock.setWidget(body)
    pan = QgsMapToolPan(canvas)
    canvas.setMapTool(pan)
    canvas.resize(400, 300)
    dock._pan = pan            # Werkzeug der Ansicht lebt wie in QGIS mit dem Dock
    return dock, bar, canvas


@pytest.fixture
def views(fake_iface, monkeypatch):
    mw = fake_iface.mainWindow()
    made = []
    monkeypatch.setattr(fake_iface, "mapCanvases",
                        lambda: [fake_iface.mapCanvas()] + [c for _d, _b, c in made if not view_tools.sip.isdeleted(c)],
                        raising=False)

    def add(name="Ansicht 1"):
        made.append(make_view(mw, name))
        return made[-1]
    yield add
    for dock, _bar, _canvas in made:
        if not view_tools.sip.isdeleted(dock):
            dock.deleteLater()
    flush_deletes()


def main_tool(fake_iface, name):
    """Werkzeug der Hauptkarte setzen, wie QGIS mit seiner Aktion (``mapToolSet``)."""
    canvas = fake_iface.mapCanvas()
    action = QAction(name, fake_iface.mainWindow())
    action.setObjectName(name)
    tool = QgsMapToolPan(canvas)
    tool.setAction(action)
    canvas.setMapTool(tool)
    main_tool.keep.append((tool, action))
    return tool


main_tool.keep = []


@pytest.fixture
def points(fake_iface):
    project = QgsProject.instance()
    layer = QgsVectorLayer("Point?crs=EPSG:25832&field=wert:integer", "Punkte", "memory")
    feats = []
    for n in range(10):
        f = QgsFeature(layer.fields())
        f.setGeometry(QgsGeometry.fromPointXY(QgsPointXY(500000 + n * 100, 5700000)))
        f.setAttributes([n])
        feats.append(f)
    layer.dataProvider().addFeatures(feats)
    layer.updateExtents()
    project.addMapLayer(layer)
    yield layer
    project.removeMapLayer(layer.id())


def test_views_follow_main_tool_and_restore(fake_iface, views):
    dock, bar, canvas = views()
    before = bar.actions()
    widget_actions = len(bar.findChildren(QWidgetAction))
    original = canvas.mapTool()
    c = ViewToolController(fake_iface)
    c.start()
    try:
        assert len(bar.actions()) == len(before) + 1          # Dropdown in der Leiste der Ansicht
        assert canvas.mapTool() is original                   # Hauptkarte verschiebt: Ansicht auch
        main_tool(fake_iface, "mActionIdentify")
        assert isinstance(canvas.mapTool(), IdentifyTool)
        main_tool(fake_iface, "mActionSelectFeatures")
        assert isinstance(canvas.mapTool(), SelectTool)
        main_tool(fake_iface, "mActionMeasure")
        assert isinstance(canvas.mapTool(), MeasureTool) and not canvas.mapTool().area
        main_tool(fake_iface, "mActionAddFeature")            # andere Werkzeuge: Ansicht verschiebt
        assert canvas.mapTool() is original
        view = c.views[id(canvas)]
        c.choose(view, core.MEASURE_AREA)                     # Dropdown nur für diese Ansicht
        assert canvas.mapTool().area
        assert [a.data() for a in view.group.actions() if a.isChecked()] == [core.MEASURE_AREA]
        assert [a.data() for a in view.group.actions() if a.font().bold()] == [core.MEASURE_AREA]
        main_tool(fake_iface, "mActionIdentify")              # neues Hauptwerkzeug hebt die Wahl auf
        assert isinstance(canvas.mapTool(), IdentifyTool)
    finally:
        c.stop()
    flush_deletes()
    assert bar.actions() == before
    assert len(bar.findChildren(QWidgetAction)) == widget_actions
    assert canvas.mapTool() is original
    assert fake_iface.mainWindow().findChild(QWidget, "ribbon_view_tools") is None


def test_new_view_is_adopted_and_closing_is_clean(fake_iface, views):
    c = ViewToolController(fake_iface)
    c.start()
    try:
        main_tool(fake_iface, "mActionIdentify")
        dock, bar, canvas = views("Neu")
        settle()
        assert id(canvas) in c.views
        assert isinstance(canvas.mapTool(), IdentifyTool)
        dock.deleteLater()
        flush_deletes()
        assert c.views == {}
    finally:
        c.stop()


def test_select_and_measure_in_view(fake_iface, views, points):
    dock, bar, canvas = views()
    canvas.setDestinationCrs(QgsCoordinateReferenceSystem("EPSG:25832"))
    canvas.setExtent(points.extent().buffered(500))
    c = ViewToolController(fake_iface)
    c.start()
    try:
        view = c.views[id(canvas)]
        select = c.tool(view, core.SELECT)
        assert select.select(QgsRectangle(500050, 5699950, 500450, 5700050)) is None    # kein aktiver Layer
        fake_iface.set_active_layer(points)
        assert select.select(QgsRectangle(500050, 5699950, 500450, 5700050)) == 4
        assert sorted(f["wert"] for f in points.selectedFeatures()) == [1, 2, 3, 4]
        select.select(QgsRectangle(500550, 5699950, 500650, 5700050), Qt.KeyboardModifier.ShiftModifier)
        assert sorted(f["wert"] for f in points.selectedFeatures()) == [1, 2, 3, 4, 6]   # Umschalt: hinzu
        assert select.select(QgsRectangle(499950, 5699950, 500650, 5700050), single=True) == 1  # Klick: ein Objekt
        QgsProject.instance().setEllipsoid("EPSG:7019")
        line = c.tool(view, core.MEASURE_LINE)
        length = line.measure([QgsPointXY(500000, 5700000), QgsPointXY(501000, 5700000)])
        assert 999.0 < length < 1002.0
        assert line.text(length).endswith(" km")
        area = c.tool(view, core.MEASURE_AREA)
        square = [QgsPointXY(500000, 5700000), QgsPointXY(501000, 5700000), QgsPointXY(501000, 5701000),
                  QgsPointXY(500000, 5701000)]
        assert 0.99e6 < area.measure(square) < 1.01e6
        assert area.measure(square[:2]) == 0.0
    finally:
        c.stop()
        points.removeSelection()
        QgsProject.instance().setEllipsoid("NONE")


def test_identify_results_window(fake_iface, views, points, monkeypatch):
    opened = []
    monkeypatch.setattr(fake_iface, "openFeatureForm", lambda *a: opened.append(a), raising=False)
    dock, bar, canvas = views()
    canvas.setDestinationCrs(QgsCoordinateReferenceSystem("EPSG:25832"))
    canvas.setLayers([points])
    canvas.setExtent(points.extent().buffered(500))
    canvas.refresh()
    settle()
    c = ViewToolController(fake_iface)
    c.start()
    try:
        tool = c.tool(c.views[id(canvas)], core.IDENTIFY)
        pixel = canvas.mapSettings().mapToPixel().transform(QgsPointXY(500300, 5700000))
        hits = tool.identify(int(pixel.x()), int(pixel.y()), [points])
        fake_iface.set_active_layer(points)
        assert tool.identify_at(pixel.x(), pixel.y())          # Abfragemodus von QGIS, aktiver Layer an der Ansicht
        values = [h.mFeature["wert"] for h in hits]           # Suchradius der kleinen Testkarte trifft Nachbarn
        assert 3 in values
        c.show_results(hits)
        tree = c.results.tree
        assert tree.topLevelItemCount() == len(hits)
        assert tree.topLevelItem(0).text(0) == "Punkte"
        assert tree.topLevelItem(0).child(0).text(1) == str(values[0])
        import gc
        gc.collect()                                          # Python-Wrapper der Elemente weg
        c.results._open(tree.topLevelItem(0).child(0))        # Doppelklick auf ein Feld: Formular des Objekts
        assert len(opened) == 1 and opened[0][1]["wert"] == values[0]
        c.show_results([])                                   # nichts getroffen: Hinweis, Fenster bleibt
    finally:
        c.stop()
    flush_deletes()
    assert fake_iface.mainWindow().findChild(QWidget, "ribbon_view_results") is None


def test_maps_in_other_panels_stay_untouched(fake_iface, views, monkeypatch):
    """Ein Plugin-Panel mit eigener Karte hat nicht den Aufbau einer QGIS-Ansicht: kein Knopf, kein Werkzeug."""
    mw = fake_iface.mainWindow()
    dock = QDockWidget(mw)
    body = QWidget(dock)
    bar = QToolBar(body)
    canvas = QgsMapCanvas(body)
    QVBoxLayout(body).addWidget(canvas)
    dock.setWidget(body)
    monkeypatch.setattr(fake_iface, "mapCanvases", lambda: [fake_iface.mapCanvas(), canvas], raising=False)
    c = ViewToolController(fake_iface)
    c.start()
    try:
        main_tool(fake_iface, "mActionIdentify")
        assert c.views == {} and bar.actions() == []
        assert not isinstance(canvas.mapTool(), IdentifyTool)
    finally:
        c.stop()
        dock.deleteLater()
        flush_deletes()
