"""Navigation in der Attributtabelle mit echter Tabelle von QGIS (QgsDualView)."""
import pytest
from qgis.core import (QgsCoordinateReferenceSystem, QgsFeature, QgsGeometry, QgsProject, QgsRectangle,
                       QgsVectorLayer)
from qgis.gui import QgsAttributeTableFilterModel, QgsDualView
from qgis.PyQt.QtCore import Qt
from qgis.PyQt.QtTest import QTest
from qgis.PyQt.QtWidgets import QAbstractItemView, QApplication, QTableView

from qgis_ribbon.qgis_integration import table_watch
from qgis_ribbon.qgis_integration.table_watch import EDIT_TRIGGERS, TableWatch, table_model, table_of
from qgis_ribbon.qgis_integration.user_settings import TABLE_DEFAULTS


def settle():
    for _ in range(3):
        QApplication.processEvents()


def ival(value):
    return value.value if hasattr(value, "value") else int(value)


@pytest.fixture
def table(fake_iface, main_window):
    layer = QgsVectorLayer("Polygon?crs=EPSG:3857&field=name:string", "Flächen", "memory")
    feats = []
    for i in range(5):
        f = QgsFeature(layer.fields())
        f.setAttributes(["f%d" % i])
        f.setGeometry(QgsGeometry.fromRect(QgsRectangle(10000.0 * i, 0, 10000.0 * i + 400, 300)))
        feats.append(f)
    layer.dataProvider().addFeatures(feats)
    layer.updateExtents()
    QgsProject.instance().addMapLayer(layer)
    canvas = fake_iface.mapCanvas()
    canvas.setDestinationCrs(QgsCoordinateReferenceSystem("EPSG:3857"))
    canvas.resize(800, 600)
    canvas.show()
    canvas.setExtent(QgsRectangle(-100000, -100000, 100000, 100000))
    dual = QgsDualView(main_window)
    dual.init(layer, canvas)
    dual.setView(QgsDualView.ViewMode.AttributeTable)
    dual.resize(600, 300)
    dual.show()
    settle()
    view = [v for v in dual.findChildren(QTableView) if v.metaObject().className() == "QgsAttributeTableView"][0]
    yield layer, view, dual
    if not table_watch.sip.isdeleted(dual):
        dual.deleteLater()
    settle()
    QgsProject.instance().removeMapLayer(layer.id())


@pytest.fixture
def watch(fake_iface):
    w = TableWatch(fake_iface, TABLE_DEFAULTS)
    w.start()
    yield w
    w.stop()


def focus(view):
    QApplication.instance().focusChanged.emit(None, view.viewport())
    settle()


def test_table_and_model_come_from_qgis_by_class_name(table):
    layer, view, _ = table
    assert table_of(view.viewport()) is view
    model = table_model(view)
    assert model.layer().id() == layer.id()
    ids = sorted(f.id() for f in layer.getFeatures())
    assert sorted(model.rowToId(model.index(r, 0)) for r in range(model.rowCount())) == ids


def test_focus_adopts_table_and_guards_editing(table, watch):
    _layer, view, _ = table
    original = view.editTriggers()
    focus(view)
    assert watch.focused is view and watch.last is view
    assert ival(view.editTriggers()) == ival(EDIT_TRIGGERS)
    watch.stop()
    assert ival(view.editTriggers()) == ival(original)
    assert watch.focused is None and len(watch.table_hub) == 0 and len(watch.app_hub) == 0


def test_first_click_does_not_edit(table, watch):
    # Doppelklick und F2 öffnen den Editor (Sonde zur Attributtabelle im echten QGIS); hier stürzt
    # der Editor-Aufbau der Tabelle ohne QGIS-Hauptfenster ab, deshalb nur der erste Klick
    layer, view, _ = table
    layer.startEditing()
    focus(view)
    for _ in range(2):
        rect = view.visualRect(view.model().index(1, 0))
        QTest.mouseClick(view.viewport(), Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, rect.center())
        settle()
        assert not editing(view)
    layer.rollBack()


def editing(view):
    """Editor offen? ``state()`` ist geschützt: unter PyQt6 wirft der Aufruf an einer Tabelle, die QGIS (C++)
    angelegt hat, ``RuntimeError`` (QGIS 4.2, Wächter-Lauf 16.12.). Dann gilt: Ein Editor liegt im Viewport
    und hat den Fokus."""
    try:
        return view.state() == QAbstractItemView.State.EditingState
    except RuntimeError:
        focus_widget = QApplication.focusWidget()
        viewport = view.viewport()
        while focus_widget is not None:
            if focus_widget is viewport:
                return True
            focus_widget = focus_widget.parentWidget()
        return False


def test_alt_down_selects_zooms_to_next_feature(table, watch, fake_iface):
    layer, view, _ = table
    focus(view)
    model = table_model(view)
    view.setCurrentIndex(model.index(0, 0))
    QTest.keyClick(view, Qt.Key.Key_Down, Qt.KeyboardModifier.AltModifier)
    settle()
    fid = model.rowToId(model.index(1, 0))
    assert view.currentIndex().row() == 1
    assert layer.selectedFeatureIds() == [fid]
    box = layer.getFeature(fid).geometry().boundingBox()
    extent = fake_iface.mapCanvas().extent()
    assert extent.contains(box) and extent.width() < 20000
    QTest.keyClick(view, Qt.Key.Key_Up, Qt.KeyboardModifier.AltModifier)
    settle()
    assert view.currentIndex().row() == 0


def test_alt_up_at_first_row_stays(table, watch):
    layer, view, _ = table
    focus(view)
    view.setCurrentIndex(view.model().index(0, 0))
    layer.removeSelection()
    QTest.keyClick(view, Qt.Key.Key_Up, Qt.KeyboardModifier.AltModifier)
    settle()
    assert view.currentIndex().row() == 0 and layer.selectedFeatureIds() == []


def test_double_click_on_row_number_zooms(table, watch, fake_iface):
    layer, view, _ = table
    focus(view)
    view.verticalHeader().sectionDoubleClicked.emit(3)
    settle()
    fid = table_model(view).rowToId(view.model().index(3, 0))
    assert layer.selectedFeatureIds() == [fid]
    assert fake_iface.mapCanvas().extent().contains(layer.getFeature(fid).geometry().boundingBox())


def test_keys_on_map_act_on_last_table(table, watch, fake_iface):
    layer, view, _ = table
    focus(view)
    view.setCurrentIndex(view.model().index(2, 0))
    QTest.keyClick(fake_iface.mapCanvas(), Qt.Key.Key_Down, Qt.KeyboardModifier.AltModifier)
    settle()
    assert layer.selectedFeatureIds() == [table_model(view).rowToId(view.model().index(3, 0))]


def test_switched_off_leaves_qgis_behaviour(table, watch, fake_iface):
    layer, view, _ = table
    original = view.editTriggers()
    focus(view)
    values = dict(TABLE_DEFAULTS, keys=False, header=False, edit_guard=False)
    watch.apply(values)
    assert ival(view.editTriggers()) == ival(original)
    layer.removeSelection()
    before = fake_iface.mapCanvas().extent()
    view.verticalHeader().sectionDoubleClicked.emit(3)
    settle()
    assert fake_iface.mapCanvas().extent() == before
    # Alt+Runter auf der Karte: QGIS verschiebt dann selbst den Ausschnitt, die Tabelle bleibt
    QTest.keyClick(fake_iface.mapCanvas(), Qt.Key.Key_Down, Qt.KeyboardModifier.AltModifier)
    settle()
    assert layer.selectedFeatureIds() == []


def test_fixed_scale(table, watch, fake_iface):
    _layer, view, _ = table
    focus(view)
    watch.apply(dict(TABLE_DEFAULTS, fixed_scale=2500))
    view.verticalHeader().sectionDoubleClicked.emit(1)
    settle()
    assert abs(fake_iface.mapCanvas().scale() - 2500) < 1


def test_closed_table_leaves_no_reference(table, watch):
    _layer, view, dual = table
    focus(view)
    dual.deleteLater()
    settle()
    QApplication.processEvents()
    from qgis.PyQt.QtCore import QCoreApplication, QEvent
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    settle()
    assert watch.tables == [] and watch.focused is None and watch.last is None
    assert watch.others == []   # kein Filter an Karte und Layerbaum ohne Tabelle
    watch.stop()


def test_map_unwatched_until_a_table_had_focus(table, watch, fake_iface):
    assert watch.others == []
    focus(table[1])
    assert fake_iface.mapCanvas() in watch.others


def test_selected_only_filter_keeps_current_row_on_the_feature(table, watch):
    layer, view, dual = table
    focus(view)
    layer.selectByIds(sorted(f.id() for f in layer.getFeatures())[:3])
    dual.setFilterMode(QgsAttributeTableFilterModel.FilterMode.ShowSelected)
    settle()
    model = table_model(view)
    assert model.rowCount() == 3
    target = model.rowToId(model.index(2, 0))
    view.verticalHeader().sectionDoubleClicked.emit(2)
    settle()
    assert layer.selectedFeatureIds() == [target]
    assert model.rowToId(view.currentIndex()) == target
