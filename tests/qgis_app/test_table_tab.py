"""Kontext-Tab „Attributtabelle“: sichtbar für die zuletzt aktive Tabelle, Befehle wirken auf deren Fenster."""
import pytest
from qgis.core import QgsApplication, QgsFeature, QgsProject, QgsVectorLayer
from qgis.gui import QgsDualView
from qgis.PyQt import sip
from qgis.PyQt.QtCore import QEvent
from qgis.PyQt.QtWidgets import QAction, QApplication, QDialog, QLineEdit, QTableView, QVBoxLayout

from qgis_ribbon.plugin import RibbonPlugin

TAB = "attributtabelle"


def settle():
    for _ in range(3):
        QgsApplication.processEvents()
    QgsApplication.sendPostedEvents(None, 0)
    QgsApplication.processEvents()


class QgsAttributeTableDialog(QDialog):
    """Nachbau des Tabellenfensters von QGIS: gleicher Klassenname, Aktion „Bearbeitung“ als direktes Kind."""

    def __init__(self, layer, canvas, parent=None):
        super().__init__(parent)
        self.layer = layer
        self.dual = QgsDualView(self)
        self.dual.init(layer, canvas)
        self.dual.setView(QgsDualView.ViewMode.AttributeTable)
        QVBoxLayout(self).addWidget(self.dual)
        self.toggle = QAction("Toggle editing", self)
        self.toggle.setObjectName("mActionToggleEditing")
        self.toggle.setCheckable(True)
        self.toggle.triggered.connect(self._toggle)
        layer.editingStarted.connect(lambda: self.toggle.setChecked(True))
        layer.editingStopped.connect(lambda: self.toggle.setChecked(False))
        self.show()

    def _toggle(self, on):
        if on:
            self.layer.startEditing()
        else:
            self.layer.rollBack()

    def view(self):
        return [v for v in self.findChildren(QTableView) if v.metaObject().className() == "QgsAttributeTableView"][0]


def make_layer(name):
    layer = QgsVectorLayer("Point?crs=EPSG:4326&field=name:string", name, "memory")
    f = QgsFeature(layer.fields())
    f.setAttributes([name])
    layer.dataProvider().addFeatures([f])
    QgsProject.instance().addMapLayer(layer)
    return layer


def focus(widget):
    QApplication.instance().focusChanged.emit(None, widget)
    settle()


@pytest.fixture
def ribbon(fake_iface, settings, layers):
    fake_iface.set_active_layer(layers["vector"])
    plugin = RibbonPlugin(fake_iface, settings=settings)
    plugin.initGui()
    settle()
    yield plugin
    plugin.unload()
    settle()


@pytest.fixture
def tables(fake_iface):
    made = []

    def make(name):
        layer = make_layer(name)
        dlg = QgsAttributeTableDialog(layer, fake_iface.mapCanvas())
        settle()
        made.append((dlg, layer))
        return dlg
    yield make
    for dlg, layer in made:
        if layer.isEditable():
            layer.rollBack()
        if not sip.isdeleted(dlg):
            dlg.deleteLater()
        QgsProject.instance().removeMapLayer(layer.id())
    settle()


def button(plugin, cid):
    return [a for a in plugin.widget.findChildren(QAction) if a.objectName() == "ribbon_" + cid]


def test_tab_follows_last_table_without_switching(ribbon, tables, fake_iface):
    widget = ribbon.widget
    assert not widget.is_tab_visible(TAB)
    current = widget.current_tab()
    dlg = tables("A")
    focus(dlg.view().viewport())
    assert widget.is_tab_visible(TAB)
    assert widget.current_tab() == current          # kein automatischer Wechsel
    focus(widget)                                   # Klick ins Ribbon: Tab bleibt
    assert widget.is_tab_visible(TAB)
    focus(fake_iface.mapCanvas())
    assert not widget.is_tab_visible(TAB)
    focus(dlg.view())
    assert widget.is_tab_visible(TAB)
    dlg.deleteLater()
    QgsApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    settle()
    assert not widget.is_tab_visible(TAB)


def test_commands_act_on_last_table_not_active_layer(ribbon, tables, fake_iface, layers):
    first, second = tables("A"), tables("B")
    widget = ribbon.widget
    focus(first.view())
    widget.select_tab(TAB)
    settle()
    acts = button(ribbon, "attr_bearbeiten")
    assert acts and all(a.isEnabled() for a in acts)
    acts[0].trigger()
    settle()
    assert first.layer.isEditable() and not second.layer.isEditable()
    assert not layers["vector"].isEditable()
    assert acts[0].isChecked()
    focus(second.view())
    assert not acts[0].isChecked()                  # spiegelt jetzt die zweite Tabelle
    acts[0].trigger()
    settle()
    assert second.layer.isEditable()


def test_missing_action_and_no_table_are_grey(ribbon, tables, fake_iface):
    dlg = tables("A")
    focus(dlg.view())
    ribbon.widget.select_tab(TAB)
    settle()
    # Der Nachbau hat nur „Bearbeitung“: übrige Befehle grau statt Fehler
    assert not any(a.isEnabled() for a in button(ribbon, "attr_feldrechner"))
    res = ribbon.resolver.resolve(ribbon.ribbon.commands["attr_bearbeiten"])
    assert res.available and res.source is dlg
    focus(fake_iface.mapCanvas())
    assert not ribbon.resolver.resolve(ribbon.ribbon.commands["attr_bearbeiten"]).available


def test_unload_leaves_no_connection(fake_iface, settings, tables):
    plugin = RibbonPlugin(fake_iface, settings=settings)
    plugin.initGui()
    settle()
    dlg = tables("A")
    focus(dlg.view())
    watch = plugin.tables
    plugin.unload()
    settle()
    assert len(watch.app_hub) == 0 and len(watch.table_hub) == 0 and watch.active is None
    assert len(plugin.hub) == 0


def test_switching_tables_keeps_one_connection(ribbon, tables):
    first, second = tables("A"), tables("B")
    focus(first.view())
    ribbon.widget.select_tab(TAB)                   # Buttons entstehen erst mit dem Tab
    settle()
    acts = button(ribbon, "attr_bearbeiten")
    assert acts and acts[0].isEnabled()
    hub = ribbon.widget.ctx.hub
    before = len(hub)
    for _ in range(5):
        focus(second.view())
        focus(first.view())
    assert len(hub) == before                       # kein Stapeln von changed -> sync
    first.toggle.trigger()
    settle()
    assert acts[0].isChecked()


def test_focus_in_table_window_outside_view_activates(ribbon, tables, fake_iface):
    dlg = tables("A")
    edit = QLineEdit(dlg)                           # wie die Filterzeile des Tabellenfensters
    focus(fake_iface.mapCanvas())
    assert not ribbon.widget.is_tab_visible(TAB)
    focus(edit)
    assert ribbon.widget.is_tab_visible(TAB)
    assert ribbon.tables.active is dlg.view()
