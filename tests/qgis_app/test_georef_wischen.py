"""Wischen und Flimmern im Tab Georeferenzieren, Strg+Ziehen in den Georef-Werkzeugen."""
import pytest
from qgis.core import (QgsCoordinateReferenceSystem, QgsFeature, QgsFillSymbol, QgsGeometry, QgsPalLayerSettings,
                       QgsProject, QgsRasterLayer, QgsRectangle, QgsSingleSymbolRenderer, QgsVectorLayer,
                       QgsVectorLayerSimpleLabeling)
from qgis.PyQt.QtCore import QEvent, QPoint, QPointF, Qt
from qgis.PyQt.QtGui import QColor, QKeyEvent, QMouseEvent
from qgis.PyQt.QtTest import QTest
from qgis.PyQt.QtWidgets import QApplication

from qgis_ribbon.plugin import RibbonPlugin
from qgis_ribbon.features.georef import compare, commands as georef_commands, session as georef_session

WIDTH, HEIGHT = 40, 30
LEFT = Qt.MouseButton.LeftButton
NO_BUTTON = Qt.MouseButton.NoButton
NO_MODS = Qt.KeyboardModifier.NoModifier
CTRL = Qt.KeyboardModifier.ControlModifier
GREEN = QColor(0, 200, 0)


def settle():
    for _ in range(3):
        QApplication.processEvents()


def make_image(path):
    from osgeo import gdal
    ds = gdal.GetDriverByName("GTiff").Create(path, WIDTH, HEIGHT, 1, gdal.GDT_Byte)
    ds.GetRasterBand(1).Fill(120)
    ds = None
    return path


def background(extent, labels=False):
    """Grüne Fläche über den ganzen Ausschnitt (Karte unter dem Bild)."""
    layer = QgsVectorLayer("Polygon?crs=EPSG:25832&field=name:string", "Hintergrund", "memory")
    feature = QgsFeature(layer.fields())
    feature.setGeometry(QgsGeometry.fromRect(extent))
    feature.setAttributes(["Fläche"])
    layer.dataProvider().addFeatures([feature])
    symbol = QgsFillSymbol.createSimple({"color": "0,200,0,255", "outline_style": "no"})
    layer.setRenderer(QgsSingleSymbolRenderer(symbol))
    if labels:
        pal = QgsPalLayerSettings()
        pal.fieldName = "name"
        layer.setLabeling(QgsVectorLayerSimpleLabeling(pal))
        layer.setLabelsEnabled(True)
    return layer


@pytest.fixture
def image(tmp_path):
    return make_image(str(tmp_path / "blatt.tif"))


@pytest.fixture
def project():
    prj = QgsProject.instance()
    prj.clear()
    yield prj
    georef_session.uninstall()
    prj.clear()


@pytest.fixture
def canvas(fake_iface, project):
    c = fake_iface.mapCanvas()
    c.resize(400, 300)
    c.setDestinationCrs(QgsCoordinateReferenceSystem("EPSG:25832"))
    extent = QgsRectangle(1000, 2000, 1400, 2300)
    c.setExtent(extent)
    ground = background(QgsRectangle(0, 0, 3000, 4000))
    project.addMapLayer(ground)
    c.setLayers([ground])
    c.show()
    settle()
    return c


@pytest.fixture
def plugin(fake_iface, settings, canvas, project):
    p = RibbonPlugin(fake_iface, settings=settings)
    p.initGui()
    settle()
    yield p
    p.unload()
    settle()


def command(plugin, cid):
    return plugin.resolver.resolve(plugin.ribbon.commands[cid]).action


def start(plugin, canvas, image):
    session = georef_commands.start(plugin.resolver.env, path=image)
    canvas.setLayers([session.layer] + [lyr for lyr in canvas.layers() if lyr.id() != session.layer_id])
    canvas.refresh()
    settle()
    return session


def wait_rendered(comparison):
    for _ in range(250):
        QTest.qWait(20)
        if comparison.overlay is not None and comparison.overlay.image is not None and not comparison._jobs:
            return
    raise AssertionError("nicht gerendert")


def center_color(comparison):
    img = comparison.overlay.image
    return QColor(img.pixel(img.width() // 2, img.height() // 2))


def send_mouse(canvas, kind, pos, mods=NO_MODS, button=LEFT):
    buttons = NO_BUTTON if kind == QEvent.Type.MouseButtonRelease else button
    which = NO_BUTTON if kind == QEvent.Type.MouseMove else button
    QApplication.sendEvent(canvas.viewport(), QMouseEvent(kind, QPointF(pos), which, buttons, mods))


def click(canvas, pos, mods=NO_MODS):
    send_mouse(canvas, QEvent.Type.MouseMove, pos, mods)
    send_mouse(canvas, QEvent.Type.MouseButtonPress, pos, mods)
    send_mouse(canvas, QEvent.Type.MouseButtonRelease, pos, mods)


def key(canvas, kind, which=Qt.Key.Key_Control, mods=NO_MODS):
    QApplication.sendEvent(canvas, QKeyEvent(kind, which, mods))


# -- Definition --------------------------------------------------------------------

def test_display_group_has_swipe_and_flicker(plugin):
    tab = next(t for t in plugin.ribbon.tabs if t.id == "georeferenzieren")
    group = next(g for g in tab.groups if g.id == "anzeige")
    ids = [element.command.id for element in group.elements]
    assert ids == ["georef_bild", "georef_wischen", "georef_flimmern", "georef_deckkraft"]
    assert plugin.ribbon.commands["georef_wischen"].label == "Wischen"
    assert plugin.ribbon.commands["georef_flimmern"].label == "Flimmern"


# -- Wischen und Flimmern ------------------------------------------------------------

def test_swipe_targets_work_layer_not_active_layer(plugin, fake_iface, canvas, image):
    swipe = command(plugin, "georef_wischen")
    assert not swipe.isEnabled()                        # ohne Sitzung grau
    session = start(plugin, canvas, image)
    ground = next(lyr for lyr in canvas.layers() if lyr.id() != session.layer_id)
    fake_iface.set_active_layer(ground)                 # anderer Layer gewählt: Ziel bleibt das Bild
    settle()
    assert swipe.isEnabled()
    swipe.trigger()
    settle()
    comparison = georef_commands.comparison(plugin.resolver.env)
    assert isinstance(canvas.mapTool(), compare.SwipeTool) and comparison.swiping
    assert comparison._targets() == [session.layer]
    wait_rendered(comparison)
    assert center_color(comparison) == GREEN            # Karte ohne das Bild
    # Ziehen legt die Kante, Loslassen nimmt sie weg
    send_mouse(canvas, QEvent.Type.MouseButtonPress, QPoint(100, 150))
    send_mouse(canvas, QEvent.Type.MouseMove, QPoint(200, 152))
    assert comparison.overlay.edge is not None and comparison.overlay.edge[0] == "v"
    send_mouse(canvas, QEvent.Type.MouseButtonRelease, QPoint(200, 152))
    assert comparison.overlay.edge is None
    # Passpunkt hinzufügen beendet das Wischen
    command(plugin, "georef_passpunkt").trigger()
    settle()
    assert isinstance(canvas.mapTool(), georef_session.GcpTool)
    assert not swipe.isChecked() and not comparison.swiping and comparison.overlay.image is None


def test_session_end_releases_swipe_and_stops_flicker(plugin, canvas, image):
    start(plugin, canvas, image)
    comparison = georef_commands.comparison(plugin.resolver.env)
    flicker = command(plugin, "georef_flimmern")
    flicker.trigger()
    assert comparison.flickering and flicker.isChecked()
    wait_rendered(comparison)
    command(plugin, "georef_wischen").trigger()        # Wischen beendet das Flimmern
    settle()
    assert comparison.swiping and not comparison.flickering and not flicker.isChecked()
    command(plugin, "georef_wischen").trigger()
    flicker.trigger()
    assert comparison.flickering
    command(plugin, "georef_wischen").trigger()
    settle()
    georef_session.manager().cancel()
    settle()
    assert canvas.mapTool() is None
    assert not comparison.active() and not flicker.isChecked() and not flicker.isEnabled()


def test_unload_removes_overlay(fake_iface, settings, canvas, project, image):
    plugin = RibbonPlugin(fake_iface, settings=settings)
    plugin.initGui()
    settle()
    start(plugin, canvas, image)
    command(plugin, "georef_wischen").trigger()
    comparison = georef_commands.comparison(plugin.resolver.env)
    wait_rendered(comparison)
    overlay = comparison.overlay
    assert overlay.scene() is canvas.scene()
    plugin.unload()
    settle()
    assert canvas.mapTool() is None
    assert not [item for item in canvas.scene().items() if isinstance(item, compare.CompareOverlay)]


def test_flicker_interval_is_shared(plugin, canvas, image, settings):
    start(plugin, canvas, image)
    settings.setValue(compare.FLICKER_KEY, 300)
    comparison = georef_commands.comparison(plugin.resolver.env)
    command(plugin, "georef_flimmern").trigger()
    assert comparison._timer.interval() == 300
    command(plugin, "georef_flimmern").trigger()
    assert not comparison.flickering


# -- Strg+Ziehen -------------------------------------------------------------------

def test_ctrl_drag_in_control_point_tool_keeps_half_point(plugin, canvas, image):
    session = start(plugin, canvas, image)
    command(plugin, "georef_passpunkt").trigger()
    settle()
    tool = canvas.mapTool()
    comparison = georef_commands.comparison(plugin.resolver.env)
    markers = georef_session.manager().markers
    click(canvas, QPoint(120, 100))                     # Bildpunkt: halber Passpunkt
    pending = markers.pending
    assert pending is not None
    key(canvas, QEvent.Type.KeyPress, mods=CTRL)        # Strg allein rendert vor
    assert comparison.swiping
    wait_rendered(comparison)
    send_mouse(canvas, QEvent.Type.MouseButtonPress, QPoint(150, 150), CTRL)
    assert tool.swiping() and markers.pending == pending
    send_mouse(canvas, QEvent.Type.MouseMove, QPoint(150, 220), CTRL)
    assert comparison.overlay.edge[0] == "h"
    assert canvas.cursor().shape() == Qt.CursorShape.SizeAllCursor
    send_mouse(canvas, QEvent.Type.MouseButtonRelease, QPoint(150, 220), NO_MODS)
    assert not tool.swiping() and comparison.overlay.edge is None
    assert not comparison.swiping and comparison.overlay.image is None   # Strg ist los: Bild freigegeben
    assert canvas.cursor().shape() == Qt.CursorShape.CrossCursor
    assert markers.pending == pending and not session.points
    click(canvas, QPoint(200, 160))                     # der nächste Klick setzt das Ziel
    settle()
    assert len(session.points) == 1 and markers.pending is None


def test_ctrl_release_ends_preparation(plugin, canvas, image):
    start(plugin, canvas, image)
    command(plugin, "georef_passpunkt").trigger()
    settle()
    comparison = georef_commands.comparison(plugin.resolver.env)
    key(canvas, QEvent.Type.KeyPress, mods=CTRL)
    assert comparison.swiping
    key(canvas, QEvent.Type.KeyRelease)
    assert not comparison.swiping
    # Ging das Loslassen an der Karte vorbei, beendet die nächste Mausbewegung ohne Strg
    key(canvas, QEvent.Type.KeyPress, mods=CTRL)
    send_mouse(canvas, QEvent.Type.MouseMove, QPoint(50, 50))
    assert not comparison.swiping
    # Werkzeugwechsel räumt ebenso auf
    key(canvas, QEvent.Type.KeyPress, mods=CTRL)
    command(plugin, "georef_verschieben").trigger()
    settle()
    assert not comparison.swiping


@pytest.mark.parametrize("cid", ["georef_verschieben", "georef_skalieren"])
def test_ctrl_drag_in_move_and_scale_does_not_change_position(plugin, canvas, image, cid):
    session = start(plugin, canvas, image)
    command(plugin, cid).trigger()
    settle()
    tool = canvas.mapTool()
    comparison = georef_commands.comparison(plugin.resolver.env)
    before = session.gt
    send_mouse(canvas, QEvent.Type.MouseButtonPress, QPoint(200, 150), CTRL)
    assert tool.swiping() and not tool.dragging() and comparison.swiping
    send_mouse(canvas, QEvent.Type.MouseMove, QPoint(260, 150), CTRL)
    assert comparison.overlay is not None and comparison.overlay.edge[0] == "v"
    send_mouse(canvas, QEvent.Type.MouseButtonRelease, QPoint(260, 150), CTRL)
    assert session.gt == before and not session.history.can_undo()
    assert comparison.swiping                           # Strg noch gedrückt: Bild bleibt bereit
    key(canvas, QEvent.Type.KeyRelease)
    assert not comparison.swiping
    # ohne Strg wieder ein normaler Zug
    send_mouse(canvas, QEvent.Type.MouseButtonPress, QPoint(200, 150))
    send_mouse(canvas, QEvent.Type.MouseMove, QPoint(230, 150))
    send_mouse(canvas, QEvent.Type.MouseButtonRelease, QPoint(260, 150))
    assert session.gt != before


def test_rotate_keeps_ctrl_for_steps(plugin, canvas, image):
    session = start(plugin, canvas, image)
    command(plugin, "georef_drehen").trigger()
    settle()
    tool = canvas.mapTool()
    comparison = georef_commands.comparison(plugin.resolver.env)
    before = session.gt
    send_mouse(canvas, QEvent.Type.MouseButtonPress, QPoint(300, 150), CTRL)
    send_mouse(canvas, QEvent.Type.MouseMove, QPoint(300, 60), CTRL)
    assert tool.dragging() and not tool.swiping() and not comparison.swiping
    send_mouse(canvas, QEvent.Type.MouseButtonRelease, QPoint(300, 60), CTRL)
    assert session.gt != before


def test_ctrl_drag_while_flickering_keeps_flicker(plugin, canvas, image):
    session = start(plugin, canvas, image)
    comparison = georef_commands.comparison(plugin.resolver.env)
    command(plugin, "georef_flimmern").trigger()
    command(plugin, "georef_passpunkt").trigger()
    settle()
    assert comparison.flickering
    click(canvas, QPoint(120, 100), CTRL)               # Flimmern läuft: Strg+Klick ist ein Klick
    assert comparison.flickering and georef_session.manager().markers.pending is not None
    assert not session.points


# -- Zwischenspeicher der Karte ------------------------------------------------------

def test_cache_safe_only_without_labels_of_hidden_layers(canvas, image):
    ground = canvas.layers()[0]
    raster = QgsRasterLayer(image, "Bild")
    labeled = background(QgsRectangle(0, 0, 10, 10), labels=True)
    layers = [raster, labeled, ground]
    assert compare.cache_safe(layers, [raster])
    assert not compare.cache_safe(layers, [labeled])


def test_render_uses_canvas_cache(plugin, canvas, image, monkeypatch):
    used = []
    base = compare.QgsMapRendererParallelJob

    class Job(base):
        def setCache(self, cache):  # noqa: N802 (Qt)
            used.append(cache)
            base.setCache(self, cache)

    monkeypatch.setattr(compare, "QgsMapRendererParallelJob", Job)
    canvas.setCachingEnabled(True)
    try:
        start(plugin, canvas, image)
        comparison = georef_commands.comparison(plugin.resolver.env)
        command(plugin, "georef_wischen").trigger()
        wait_rendered(comparison)
        assert used and used[-1] is not None
        assert center_color(comparison) == GREEN
        canvas.setCachingEnabled(False)                 # ohne Zwischenspeicher: ohne Cache rendern
        used.clear()
        comparison._render()
        wait_rendered(comparison)
        assert not used and center_color(comparison) == GREEN
    finally:
        canvas.setCachingEnabled(False)
