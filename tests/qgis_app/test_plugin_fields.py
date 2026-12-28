"""Eingebettete Felder aus Plugin-Leisten: Spiegel im Ribbon und Knopf „Leiste anzeigen“."""
import pytest
from qgis.core import QgsProject, QgsVectorLayer
from qgis.gui import QgsMapLayerComboBox
from qgis.PyQt import sip
from qgis.PyQt.QtCore import QEvent
from qgis.PyQt.QtWidgets import QApplication, QComboBox, QDoubleSpinBox, QLineEdit, QSpinBox, QToolBar, QWidget

from qgis_ribbon.core import extensions as ext
from qgis_ribbon.plugin import RibbonPlugin

from test_plugin import settle  # noqa: E402 (gleicher Ordner, ohne Paket)

BAR = "FelderLeiste"


class Spy(object):
    def __init__(self, obj, *names):
        self.calls = {n: [] for n in names}
        for n in names:
            getattr(obj, n).connect(lambda *a, n=n: self.calls[n].append(a))


@pytest.fixture
def field_bar(fake_iface):
    mw = fake_iface.mainWindow()
    tb = QToolBar("Felder", mw)
    tb.setObjectName(BAR)
    combo = QComboBox(tb)
    combo.setObjectName("felder_modus")
    combo.setToolTip("Modus")
    combo.addItems(["Eins", "Zwei", "Drei"])
    spin = QDoubleSpinBox(tb)
    spin.setToolTip("Abstand")
    spin.setRange(0.0, 20.0)
    spin.setDecimals(1)
    spin.setSuffix(" m")
    layers = QgsMapLayerComboBox(tb)
    layers.setToolTip("Layer")
    line = QLineEdit(tb)
    for w in (combo, spin, layers, line):
        tb.addWidget(w)
    mw.addToolBar(tb)
    a = QgsVectorLayer("Point?crs=EPSG:4326", "Feld A", "memory")
    b = QgsVectorLayer("Point?crs=EPSG:4326", "Feld B", "memory")
    QgsProject.instance().addMapLayers([a, b])
    settle()
    yield {"bar": tb, "combo": combo, "spin": spin, "layers": layers, "line": line, "a": a, "b": b}
    QgsProject.instance().removeMapLayers([a.id(), b.id()])
    if not sip.isdeleted(tb):
        mw.removeToolBar(tb)
        tb.deleteLater()
    settle()


@pytest.fixture
def ribbon(fake_iface, settings, field_bar):
    p = RibbonPlugin(fake_iface, settings=settings)
    p.initGui()
    settle()
    p.widget.select_tab("erweiterungen")
    settle()
    yield p
    p.unload()
    settle()


def cid(part):
    return ext.plugin_id(ext.key("toolbar", BAR, part))


def mirror(p, part):
    return p.widget.findChild(QWidget, "ribbon_control_" + cid(part))


def test_fields_become_mirrors_and_bar_button(ribbon):
    commands = ribbon.ribbon.commands
    assert commands[cid("@felder_modus")].kind == "control"
    assert commands[cid("@felder_modus")].label == "Modus"
    assert commands[cid("QDoubleSpinBox")].source.get("field") == "spin"
    assert commands[cid("QgsMapLayerComboBox")].source.get("field") == "layer_combo"
    assert commands[cid(ext.BAR_PART)].kind == "button"           # Textfeld: Leiste anzeigen
    assert mirror(ribbon, "@felder_modus") is not None


def test_combo_mirror_both_directions(ribbon, field_bar):
    combo = field_bar["combo"]
    spy = Spy(combo, "currentIndexChanged", "activated")
    m = mirror(ribbon, "@felder_modus").editor
    assert [m.itemText(i) for i in range(m.count())] == ["Eins", "Zwei", "Drei"]
    m.setCurrentIndex(2)
    m.activated.emit(2)                       # Wahl des Nutzers im Ribbon
    settle()
    assert combo.currentIndex() == 2
    assert spy.calls["activated"] == [(2,)]   # Plugin erfährt die Wahl wie bei einem Klick
    combo.setCurrentIndex(1)                  # Plugin ändert selbst
    settle()
    assert m.currentIndex() == 1
    combo.addItem("Vier")
    assert m.count() == 4


def test_layer_combo_mirror_sets_layer(ribbon, field_bar):
    layers = field_bar["layers"]
    spy = Spy(layers, "layerChanged")
    m = mirror(ribbon, "QgsMapLayerComboBox").editor
    target = next(i for i in range(m.count()) if m.itemText(i) == "Feld B")
    m.setCurrentIndex(target)
    m.activated.emit(target)
    settle()
    assert layers.currentLayer() is field_bar["b"]
    assert spy.calls["layerChanged"]


def test_spin_mirror_both_directions(ribbon, field_bar):
    spin = field_bar["spin"]
    spy = Spy(spin, "valueChanged", "editingFinished")
    m = mirror(ribbon, "QDoubleSpinBox").editor
    assert isinstance(m, QDoubleSpinBox) and m.suffix() == " m" and m.maximum() == 20.0
    m.setValue(7.5)
    m.editingFinished.emit()
    settle()
    assert spin.value() == 7.5 and spy.calls["editingFinished"]
    spin.setValue(3.0)
    settle()
    assert m.value() == 3.0


def test_bar_popup_restores_window_state(ribbon, field_bar, fake_iface):
    mw = fake_iface.mainWindow()
    tb = field_bar["bar"]
    assert tb.isHidden()                       # vom Ribbon ausgeblendet
    state = bytes(mw.saveState())
    action = ribbon.catalog.action(ext.key("toolbar", BAR, ext.BAR_PART))
    assert action.open()
    settle()
    assert not tb.isHidden() and tb.isWindow()
    assert tb.widgetForAction(tb.actions()[0]) is field_bar["combo"]   # nichts umgehängt
    tb.hide()                                   # Klick außerhalb schließt das Popup
    settle()
    assert not tb.isWindow() and tb.isHidden() and tb.parentWidget() is mw
    assert bytes(mw.saveState()) == state


def test_unload_with_open_popup_and_removed_plugin(fake_iface, settings, field_bar):
    mw = fake_iface.mainWindow()
    p = RibbonPlugin(fake_iface, settings=settings)
    p.initGui()
    settle()
    p.widget.select_tab("erweiterungen")
    settle()
    m = mirror(p, "@felder_modus")
    p.catalog.action(ext.key("toolbar", BAR, ext.BAR_PART)).open()
    settle()
    p.unload()
    settle()
    tb = field_bar["bar"]
    assert not tb.isWindow() and tb.parentWidget() is mw and not tb.isHidden()   # Leiste wieder wie vorher
    assert sip.isdeleted(m) or not m.isVisible()
    # Plugin entladen: Leiste weg, Spiegel ohne Fehlermeldung grau bzw. beim Neuaufbau weg
    p = RibbonPlugin(fake_iface, settings=settings)
    p.initGui()
    settle()
    p.widget.select_tab("erweiterungen")
    settle()
    m = mirror(p, "@felder_modus")
    mw.removeToolBar(tb)
    tb.deleteLater()
    QApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    settle()
    assert sip.isdeleted(m) or not m.isEnabled()
    assert cid("@felder_modus") not in p.catalog.keys()
    p.unload()
    settle()


def test_line_edit_alone_gives_only_bar_button(ribbon, field_bar):
    assert isinstance(field_bar["line"], QLineEdit)
    keys = [f.key for f in ribbon.catalog.found if f.key.startswith("toolbar/" + BAR)]
    assert ext.key("toolbar", BAR, ext.BAR_PART) in keys
    assert not any("QLineEdit" in k for k in keys)


def test_spin_box_type_kept(ribbon):
    assert not isinstance(mirror(ribbon, "QDoubleSpinBox").editor, QSpinBox)


def test_mirror_follows_enabled_state(ribbon, field_bar):
    m = mirror(ribbon, "@felder_modus")
    assert m.isEnabled()
    field_bar["combo"].setEnabled(False)
    settle()
    assert not m.isEnabled()
    field_bar["combo"].setEnabled(True)
    settle()
    assert m.isEnabled()


def test_bar_popup_opens_under_ribbon_button(ribbon, field_bar, fake_iface):
    from qgis.PyQt.QtCore import QPoint
    from qgis.PyQt.QtWidgets import QToolButton
    btn = ribbon.widget.findChild(QToolButton, "ribbon_btn_" + cid(ext.BAR_PART))
    assert btn is not None
    btn.click()
    settle()
    tb = field_bar["bar"]
    try:
        assert tb.isWindow() and not tb.isHidden()
        below = btn.mapToGlobal(QPoint(0, btn.height()))
        assert abs(tb.pos().y() - below.y()) <= 2 or tb.pos().y() + tb.height() <= btn.mapToGlobal(QPoint(0, 0)).y()
    finally:
        tb.hide()
        settle()
    assert not tb.isWindow() and tb.isHidden()


def test_field_combo_reports_field_changed(fake_iface, settings, field_bar):
    from qgis.gui import QgsFieldComboBox
    layer = QgsVectorLayer("Point?crs=EPSG:4326&field=hoehe:double&field=name:string", "Felder", "memory")
    QgsProject.instance().addMapLayer(layer)
    fields = QgsFieldComboBox(field_bar["bar"])
    fields.setObjectName("felder_feld")
    fields.setLayer(layer)
    field_bar["bar"].addWidget(fields)
    settle()
    p = RibbonPlugin(fake_iface, settings=settings)
    p.initGui()
    settle()
    try:
        p.widget.select_tab("erweiterungen")
        settle()
        spy = Spy(fields, "fieldChanged")
        m = mirror(p, "@felder_feld").editor
        target = next(i for i in range(m.count()) if m.itemText(i) == "name")
        m.setCurrentIndex(target)
        m.activated.emit(target)
        settle()
        assert fields.currentField() == "name"
        assert spy.calls["fieldChanged"]
    finally:
        p.unload()
        settle()
        QgsProject.instance().removeMapLayer(layer.id())


def test_bar_button_has_icon_without_tool_buttons(ribbon):
    action = ribbon.catalog.action(ext.key("toolbar", BAR, ext.BAR_PART))
    assert not action.icon().isNull()           # Leiste nur mit Feldern: Plugin-Symbol von QGIS
