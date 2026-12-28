"""Kartenreiter: Leiste über der Karte, Thema und Ausdehnung je Reiter, Projekt, Filter, Entladen."""
import pytest
from qgis.core import QgsApplication, QgsMapThemeCollection, QgsProject, QgsRectangle, QgsVectorLayer
from qgis.PyQt.QtCore import QEvent
from qgis.PyQt.QtWidgets import QFrame, QGridLayout, QStackedWidget, QTabBar, QWidget

from qgis_ribbon.kit.i18n import tr
from qgis_ribbon.plugin import RibbonPlugin
from qgis_ribbon.features.map_tabs.controller import KEY, SCOPE, MapTabController
from qgis_ribbon.qgis_integration.user_settings import UserSettings
from qgis_ribbon.features.map_tabs.bar import MapTabsUi

from test_plugin import settle  # noqa: E402 (gleicher Ordner, ohne Paket)

MAP = tr("Map")


def flush_deletes():
    """``deleteLater`` sofort ausführen (``processEvents`` allein löscht nicht)."""
    QgsApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    settle()


def cells(grid):
    out = []
    for i in range(grid.count()):
        item = grid.itemAt(i)
        out.append((type(item.widget()).__name__,) + tuple(grid.getItemPosition(i)))
    return sorted(out)


@pytest.fixture
def central(fake_iface):
    """Mittelteil wie in QGIS: Gitter mit Meldungsrahmen (0,0) über dem Stapel der Karte (0,0,2,1)."""
    mw = fake_iface.mainWindow()
    widget = QWidget(mw)
    grid = QGridLayout(widget)
    grid.setContentsMargins(0, 0, 0, 0)
    stack = QStackedWidget(widget)
    stack.addWidget(fake_iface.mapCanvas())
    grid.addWidget(QFrame(widget), 0, 0, 1, 1)
    grid.addWidget(stack, 0, 0, 2, 1)
    mw.setCentralWidget(widget)
    settle()
    return grid


@pytest.fixture
def project():
    p = QgsProject.instance()
    p.clear()
    a = QgsVectorLayer("Point?crs=EPSG:4326", "A", "memory")
    b = QgsVectorLayer("Point?crs=EPSG:4326", "B", "memory")
    p.addMapLayers([a, b])
    yield {"project": p, "a": a, "b": b}
    p.clear()
    settle()


def visible(project):
    root = project["project"].layerTreeRoot()
    return {n.name() for n in root.findLayers() if n.isVisible()}


def make_themes(fake_iface, project):
    p, root = project["project"], project["project"].layerTreeRoot()
    model = fake_iface.layerTreeView().layerTreeModel()
    themes = p.mapThemeCollection()
    for name, hidden in (("Nur A", project["b"]), ("Nur B", project["a"])):
        root.findLayer(hidden.id()).setItemVisibilityChecked(False)
        themes.insert(name, QgsMapThemeCollection.createThemeFromCurrentState(root, model))
        root.findLayer(hidden.id()).setItemVisibilityChecked(True)
    return themes


@pytest.fixture
def tabs(fake_iface, settings, project, central):
    user = UserSettings(settings)
    controller = MapTabController(fake_iface, user)
    controller.start()
    ui = MapTabsUi(fake_iface, controller, user)
    assert ui.install()
    yield controller, ui, user
    ui.uninstall()
    controller.stop()
    controller.deleteLater()
    settle()


def test_bar_sits_above_the_map_and_leaves_exactly(fake_iface, settings, project, central):
    before = cells(central)
    canvas = fake_iface.mapCanvas()
    size = canvas.size()
    user = UserSettings(settings)
    controller = MapTabController(fake_iface, user)
    controller.start()
    ui = MapTabsUi(fake_iface, controller, user)
    assert ui.install()
    settle()
    assert ("MapTabBar", 0, 0, 1, 1) in cells(central)
    assert ("QStackedWidget", 1, 0, 2, 1) in cells(central)
    assert ui.bar.isVisible() and canvas.height() < size.height()
    assert [ui.bar.tabs.tabText(i) for i in range(ui.bar.tabs.count())] == [MAP]
    assert ui.bar.plus.geometry().left() - ui.bar.tabs.geometry().right() < 12     # „+“ direkt daneben
    assert ui.bar.height() <= ui.bar.tabs.sizeHint().height() + 8                   # ohne Leerraum
    menu = ui.build_menu(0)
    assert "QMenu" in menu.styleSheet()                                             # Menü im Ribbon-Stil
    menu.deleteLater()
    ui.uninstall()
    controller.stop()
    settle()
    assert cells(central) == before
    assert canvas.size() == size
    flush_deletes()
    assert not fake_iface.mainWindow().findChildren(QTabBar, "ribbon_map_tabbar")


def test_switch_applies_theme_and_extent(fake_iface, tabs, project):
    controller, ui, _user = tabs
    make_themes(fake_iface, project)
    canvas = fake_iface.mapCanvas()
    canvas.setExtent(QgsRectangle(0, 0, 10, 10))
    controller.set_theme(0, "Nur A")
    assert visible(project) == {"A"}
    second = controller.add()
    controller.set_theme(second, "Nur B")
    assert visible(project) == {"B"}
    canvas.setExtent(QgsRectangle(100, 100, 120, 120))
    first_extent = canvas.extent()
    assert controller.select(0)
    assert visible(project) == {"A"}
    assert canvas.extent().center().x() == pytest.approx(5, abs=1)
    ui.bar.tabs.tabBarClicked.emit(1)          # wie ein Klick auf Reiter 2
    assert controller.model.active == 1 and visible(project) == {"B"}
    assert canvas.extent().center().x() == pytest.approx(first_extent.center().x(), abs=1)
    assert ui.bar.tabs.currentIndex() == 1


def test_tab_without_theme_keeps_checkboxes(fake_iface, tabs, project):
    controller, _ui, _user = tabs
    make_themes(fake_iface, project)
    controller.set_theme(0, "Nur A")
    controller.add()
    controller.set_theme(1, None)
    assert visible(project) == {"A"}         # Haken bleiben


def test_dirty_mark_and_save_theme(fake_iface, tabs, project):
    controller, ui, _user = tabs
    themes = make_themes(fake_iface, project)
    controller.set_theme(0, "Nur A")
    settle()
    assert not controller.dirty
    root = project["project"].layerTreeRoot()
    root.findLayer(project["b"].id()).setItemVisibilityChecked(True)
    settle()
    assert controller.dirty and ui.bar.tabs.tabText(0).endswith("•")
    controller.save_theme()
    settle()
    assert not controller.dirty
    assert set(themes.mapThemeVisibleLayerIds("Nur A")) == {project["a"].id(), project["b"].id()}


def test_auto_save_on_switch(fake_iface, tabs, project):
    controller, _ui, user = tabs
    user.set_map_tabs_auto_save(False)
    themes = make_themes(fake_iface, project)
    controller.set_theme(0, "Nur A")
    controller.add()
    controller.set_theme(1, "Nur B")
    controller.select(0)
    project["project"].layerTreeRoot().findLayer(project["b"].id()).setItemVisibilityChecked(True)
    settle()
    controller.select(1)                     # aus: Thema bleibt
    assert themes.mapThemeVisibleLayerIds("Nur A") == [project["a"].id()]
    user.set_map_tabs_auto_save(True)
    controller.select(0)
    project["project"].layerTreeRoot().findLayer(project["b"].id()).setItemVisibilityChecked(True)
    settle()
    controller.select(1)                     # an: Thema übernimmt die Haken
    assert set(themes.mapThemeVisibleLayerIds("Nur A")) == {project["a"].id(), project["b"].id()}


def test_new_tab_with_new_theme(fake_iface, tabs, project):
    """„+“ gibt dem neuen Reiter ein eigenes Thema, dem bisher themenlosen aktiven zuerst auch eins."""
    controller, _ui, _user = tabs
    assert controller.model.tabs[0].theme is None
    index = controller.add()
    assert controller.model.tabs[index].name == MAP + " 2"
    assert controller.model.tabs[index].theme == MAP + " 2"
    assert controller.model.tabs[0].theme == MAP
    assert {MAP, MAP + " 2"} <= set(controller.theme_names())
    assert controller.add() == 2 and controller.model.tabs[1].theme == MAP + " 2"   # vorhandenes bleibt


def test_new_tab_keeps_changes_apart(fake_iface, tabs, project):
    """Paul: im neuen Reiter etwas ändern, zurück und wieder hin -> jeder Reiter behält seine Karte."""
    controller, _ui, user = tabs
    assert user.map_tabs_auto_save()                                   # Standard an
    root = project["project"].layerTreeRoot()
    b = root.findLayer(project["b"].id())
    before = b.isVisible()
    controller.add()
    b.setItemVisibilityChecked(not before)
    settle()
    controller.select(0)
    assert b.isVisible() == before
    controller.select(1)
    assert b.isVisible() != before


def test_plus_and_close_leaves_project_as_before(fake_iface, tabs, project):
    """Die Themen, die „+“ angelegt hat, gehen beim Schließen mit; umbenannte oder von einem Layout
    genutzte bleiben."""
    controller, _ui, _user = tabs
    themes = project["project"].mapThemeCollection()
    controller.add()
    controller.close(1)
    assert controller.model.tabs[0].theme is None and not themes.mapThemes()
    controller.add()
    themes.renameMapTheme(MAP + " 2", "Behalten")
    controller.close(1)
    assert themes.mapThemes() == ["Behalten"] and controller.model.tabs[0].theme is None
    themes.removeMapTheme("Behalten")
    controller.add()                                               # „Map 2“ wieder von „+“
    themes.removeMapTheme(MAP + " 2")                              # anders gelöscht …
    controller.new_theme(MAP + " 2")                               # … und vom Nutzer neu angelegt
    controller.close(1)
    assert themes.hasMapTheme(MAP + " 2")                          # bleibt


def test_theme_renamed_and_removed(fake_iface, tabs, project):
    controller, ui, _user = tabs
    themes = make_themes(fake_iface, project)
    controller.set_theme(0, "Nur A")
    controller.rename(0, "Nur A")
    themes.renameMapTheme("Nur A", "Erstes")
    assert controller.model.tabs[0].theme == "Erstes" and controller.model.tabs[0].name == "Erstes"
    assert ui.bar.tabs.tabText(0) == "Erstes"
    themes.removeMapTheme("Erstes")
    assert controller.model.tabs[0].theme is None and controller.model.tabs[0].name == "Erstes"


def test_project_keeps_tabs(fake_iface, tabs, project, tmp_path):
    controller, _ui, _user = tabs
    make_themes(fake_iface, project)
    canvas = fake_iface.mapCanvas()
    controller.set_theme(0, "Nur A")
    canvas.setExtent(QgsRectangle(0, 0, 10, 10))
    controller.add()
    controller.set_theme(1, "Nur B")
    canvas.setExtent(QgsRectangle(50, 50, 60, 60))     # erst beim Speichern übernommen
    path = str(tmp_path / "reiter.qgz")
    assert project["project"].write(path)
    assert not project["project"].isDirty()
    project["project"].clear()
    settle()
    assert controller.model.names() == [MAP]
    assert project["project"].read(path)
    settle()
    model = controller.model
    assert model.names() == [MAP, MAP + " 2"] and model.active == 1
    assert [t.theme for t in model.tabs] == ["Nur A", "Nur B"]
    centre = [(t.extent[0] + t.extent[2]) / 2.0 for t in model.tabs]
    assert centre == [pytest.approx(5, abs=1), pytest.approx(55, abs=1)]


def test_default_tabs_leave_no_entry(fake_iface, tabs, project):
    controller, _ui, _user = tabs
    controller.add()
    assert project["project"].readEntry(SCOPE, KEY, "")[0]
    controller.close(1)
    assert project["project"].readEntry(SCOPE, KEY, "")[0] == ""


def test_switching_does_not_mark_project_changed(fake_iface, tabs, project):
    controller, _ui, _user = tabs
    controller.add()
    project["project"].setDirty(False)
    controller.select(0)
    controller.select(1)
    assert not project["project"].isDirty()


def test_filter_hides_layers_outside_theme(fake_iface, tabs, project):
    controller, _ui, user = tabs
    make_themes(fake_iface, project)
    view = fake_iface.layerTreeView()
    root = project["project"].layerTreeRoot()
    b_index = view.node2index(root.findLayer(project["b"].id()))
    controller.set_theme(0, "Nur A")
    assert not view.isRowHidden(b_index.row(), b_index.parent())
    user.set_map_tabs_filter(True)
    controller.apply_filter()
    assert view.isRowHidden(b_index.row(), b_index.parent())
    controller.add()
    controller.set_theme(1, "Nur B")
    a_index = view.node2index(root.findLayer(project["a"].id()))
    b_index = view.node2index(root.findLayer(project["b"].id()))
    assert view.isRowHidden(a_index.row(), a_index.parent())
    assert not view.isRowHidden(b_index.row(), b_index.parent())
    assert controller.select(0)                    # Wechsel mit angemeldetem Neuaufbau: Filter bleibt
    settle()
    b_index = view.node2index(root.findLayer(project["b"].id()))
    assert view.isRowHidden(b_index.row(), b_index.parent())
    project["project"].removeMapLayer(project["b"].id())    # verborgene Zeile löschen: Freigeben bleibt sicher
    settle()
    controller.stop()
    a_index = view.node2index(root.findLayer(project["a"].id()))
    assert not view.isRowHidden(a_index.row(), a_index.parent())


def test_bar_ignores_wheel_and_keys(tabs):
    from qgis.PyQt.QtCore import QEvent, QPoint, QPointF
    from qgis.PyQt.QtGui import QWheelEvent
    from qgis.PyQt.QtCore import Qt
    from qgis.PyQt.QtWidgets import QApplication
    controller, ui, _user = tabs
    controller.add()
    controller.select(0)
    tabs_bar = ui.bar.tabs
    assert tabs_bar.focusPolicy() == Qt.FocusPolicy.NoFocus
    event = QWheelEvent(QPointF(5, 5), QPointF(5, 5), QPoint(0, 0), QPoint(0, -120),
                        Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier,
                        Qt.ScrollPhase.NoScrollPhase, False)
    QApplication.sendEvent(tabs_bar, event)
    assert event.type() == QEvent.Type.Wheel
    assert tabs_bar.currentIndex() == 0 and controller.model.active == 0


def test_theme_change_saves_changes_first_when_auto_save(fake_iface, tabs, project):
    controller, _ui, user = tabs
    make_themes(fake_iface, project)
    user.set_map_tabs_auto_save(True)
    controller.set_theme(0, "Nur A")
    root = project["project"].layerTreeRoot()
    root.findLayer(project["b"].id()).setItemVisibilityChecked(True)
    settle()
    assert controller.dirty
    controller.set_theme(0, "Nur B")
    assert visible(project) == {"B"}
    themes = project["project"].mapThemeCollection()
    assert set(themes.mapThemeVisibleLayerIds("Nur A")) == {project["a"].id(), project["b"].id()}


def test_context_menu_entries(fake_iface, tabs, project):
    controller, ui, _user = tabs
    make_themes(fake_iface, project)
    menu = ui.build_menu(0)
    names = [a.objectName() for a in menu.actions() if a.objectName()]
    assert {"ribbon_map_tab_rename", "ribbon_map_tab_save", "ribbon_map_tab_duplicate", "ribbon_map_tab_close",
            "ribbon_map_tab_new", "ribbon_map_tab_filter", "ribbon_map_tab_auto_save"} <= set(names)
    themes = menu.findChild(type(menu), "ribbon_map_tab_themes")
    labels = [a.text() for a in themes.actions() if not a.isSeparator()]
    assert labels == [tr("No Map Theme"), "Nur A", "Nur B"]
    close = next(a for a in menu.actions() if a.objectName() == "ribbon_map_tab_close")
    assert not close.isEnabled()                 # letzter Reiter bleibt
    next(a for a in themes.actions() if a.text() == "Nur B").trigger()
    assert controller.model.tabs[0].theme == "Nur B" and visible(project) == {"B"}
    menu.deleteLater()


def test_drag_reorders_tabs(fake_iface, tabs, project):
    controller, ui, _user = tabs
    controller.add()
    controller.add()
    controller.select(0)
    ui.bar.tabs.moveTab(0, 2)
    assert controller.model.names() == [MAP + " 2", MAP + " 3", MAP]
    assert controller.model.active == 2


def test_hide_and_show(fake_iface, tabs, project):
    controller, ui, user = tabs
    ui.set_visible(False)
    assert not ui.bar.isVisible() and not user.map_tabs_visible()
    ui.set_visible(True)
    assert ui.bar.isVisible() and user.map_tabs_visible()


def test_plugin_installs_tabs_and_unload_restores(fake_iface, settings, project, central):
    before = cells(central)
    p = RibbonPlugin(fake_iface, settings=settings)
    p.initGui()
    settle()
    try:
        assert p.map_tabs_ui is not None and p.map_tabs_ui.bar is not None
        assert ("MapTabBar", 0, 0, 1, 1) in cells(central)
        p._rebuild()                          # Neuaufbau: Leiste bleibt dieselbe
        settle()
        bar = p.map_tabs_ui.bar
        assert bar is not None and len(fake_iface.mainWindow().findChildren(QTabBar, "ribbon_map_tabbar")) == 1
        p.set_classic(True)
        settle()
        assert p.map_tabs_ui is None and cells(central) == before
        p.set_classic(False)
        settle()
        assert p.map_tabs_ui is not None
    finally:
        p.unload()
        settle()
    assert cells(central) == before
    flush_deletes()
    assert not fake_iface.mainWindow().findChildren(QTabBar, "ribbon_map_tabbar")


def test_switch_keeps_radio_style_and_defers_tree_layout(fake_iface, settings, project, central, monkeypatch):
    p = RibbonPlugin(fake_iface, settings=settings)
    p.initGui()
    settle()
    try:
        make_themes(fake_iface, project)
        style = p.radios.style
        p.map_tabs.set_theme(0, "Nur A")
        second = p.map_tabs.add()
        p.map_tabs.set_theme(second, "Nur B")
        deferred = []
        original = MapTabController._defer_layout
        monkeypatch.setattr(MapTabController, "_defer_layout", lambda self: (deferred.append(1), original(self)))
        assert p.map_tabs.select(0)
        assert deferred == [1] and p.radios.style is style
        assert visible(project) == {"A"}
        settle()
        view = fake_iface.layerTreeView()
        root = project["project"].layerTreeRoot()
        assert not any(view.isRowHidden(i, view.rootIndex()) for i in range(len(root.children())))
    finally:
        p.unload()
        settle()


def test_hidden_bar_shows_all_layers(fake_iface, tabs, project):
    controller, ui, user = tabs
    make_themes(fake_iface, project)
    view = fake_iface.layerTreeView()
    root = project["project"].layerTreeRoot()
    controller.set_theme(0, "Nur A")
    user.set_map_tabs_filter(True)
    controller.apply_filter()
    b_index = view.node2index(root.findLayer(project["b"].id()))
    assert view.isRowHidden(b_index.row(), b_index.parent())
    ui.set_visible(False)
    assert not view.isRowHidden(b_index.row(), b_index.parent())
    ui.set_visible(True)
    assert view.isRowHidden(b_index.row(), b_index.parent())


def test_plugin_without_known_map_area_has_no_map_tabs(fake_iface, settings, project, central, monkeypatch):
    monkeypatch.setattr(MapTabsUi, "install", lambda self: False)
    p = RibbonPlugin(fake_iface, settings=settings)
    p.initGui()
    settle()
    try:
        assert p.map_tabs is None and p.map_tabs_ui is None
        assert not p.widget.map_tabs_available
    finally:
        p.unload()
        settle()


def _style_names(layer):
    return sorted(layer.styleManager().styles())


def _color(layer):
    return layer.renderer().symbol().color().name()


def _recolor(layer, name):
    from qgis.PyQt.QtGui import QColor
    renderer = layer.renderer().clone()
    renderer.symbol().setColor(QColor(name))
    layer.setRenderer(renderer)
    layer.emitStyleChanged()


def two_tabs_sharing_a(fake_iface, controller, project):
    """Zwei Reiter mit Themen „Eins“ und „Zwei“, beide zeigen A mit demselben Stil."""
    p, root = project["project"], project["project"].layerTreeRoot()
    model = fake_iface.layerTreeView().layerTreeModel()
    themes = p.mapThemeCollection()
    for name in ("Eins", "Zwei"):
        themes.insert(name, QgsMapThemeCollection.createThemeFromCurrentState(root, model))
    controller.set_theme(0, "Eins")
    second = controller.add()
    controller.set_theme(second, "Zwei")
    assert controller.select(0)
    return themes


def test_style_change_in_tab_gets_own_style(fake_iface, tabs, project):
    controller, _ui, _user = tabs
    themes = two_tabs_sharing_a(fake_iface, controller, project)
    a = project["a"]
    fake_iface.set_active_layer(a)
    old = _color(a)
    shared = a.styleManager().currentStyle()
    _recolor(a, "#ab0000")
    settle()
    assert _style_names(a) == sorted([shared, MAP])
    assert a.styleManager().currentStyle() == MAP and _color(a) == "#ab0000"
    rec = [r for r in themes.mapThemeState("Eins").layerRecords() if r.layer() is a][0]
    assert rec.usingCurrentStyle and rec.currentStyle == MAP
    assert controller.styles.own_styles == [(a.id(), MAP, "Eins")]
    assert controller.select(1)                            # Reiter 2 zeigt A im alten, geteilten Stil
    assert a.styleManager().currentStyle() == shared and _color(a) == old
    assert controller.select(0)
    assert _color(a) == "#ab0000"
    _recolor(a, "#00ab00")                                 # zweite Änderung bleibt im eigenen Stil
    settle()
    assert _style_names(a) == sorted([shared, MAP]) and len(controller.styles.own_styles) == 1


def test_style_change_without_shared_style_stays(fake_iface, tabs, project):
    controller, _ui, _user = tabs
    a = project["a"]
    fake_iface.set_active_layer(a)
    _recolor(a, "#ab0000")                                 # Reiter ohne Thema: nichts anlegen
    settle()
    assert len(_style_names(a)) == 1
    two_tabs_sharing_a(fake_iface, controller, project)
    project["project"].mapThemeCollection().removeMapTheme("Zwei")    # Stil nur noch in einem Thema
    settle()
    _recolor(a, "#0000ab")
    settle()
    assert len(_style_names(a)) == 1 and not controller.styles.own_styles


def test_theme_switch_and_inactive_layer_do_not_split_styles(fake_iface, tabs, project):
    controller, _ui, _user = tabs
    two_tabs_sharing_a(fake_iface, controller, project)
    fake_iface.set_active_layer(project["a"])
    controller.select(1)
    controller.select(0)
    _recolor(project["b"], "#ab0000")                      # nicht aktiver Layer: bleibt geteilt
    settle()
    assert len(_style_names(project["a"])) == 1 and len(_style_names(project["b"])) == 1
    assert not controller.styles.own_styles


def test_deleted_active_layer_is_let_go(fake_iface, tabs, project):
    """Projekt schließen oder Layer entfernen: Der gemerkte Layer ist schon gelöscht, wenn
    ``currentLayerChanged`` kommt (gemeldet unter 3.44.14 mit einem Rasterlayer)."""
    controller, _ui, _user = tabs
    styles, p, b = controller.styles, project["project"], project["b"]
    before = len(styles.hub)
    fake_iface.set_active_layer(project["a"])
    p.removeMapLayer(project["a"].id())                    # löscht den Layer, ohne neuen aktiven Layer
    settle()
    styles.refresh()                                       # Kopie eines gelöschten Layers: nur loslassen
    assert styles.layer is None and styles.copy is None
    fake_iface.set_active_layer(b)                         # warf RuntimeError in ``_layer_slots``
    assert styles.layer is b and styles.copy is not None and len(styles.hub) == before + 3
    _recolor(b, "#ab0000")                                 # der neue aktive Layer wird weiter verfolgt
    settle()
    assert styles.copy[1].xmlData() and "171,0,0" in styles.copy[1].xmlData()
    p.clear()                                              # Projekt schließen mit aktivem Layer
    settle()
    fake_iface.set_active_layer(None)
    assert styles.layer is None and styles.copy is None and len(styles.hub) == before


def test_map_theme_commands(fake_iface, tabs, project, monkeypatch):
    from qgis.core import QgsLayoutItemMap, QgsPrintLayout
    from qgis.PyQt.QtWidgets import QInputDialog, QMessageBox
    from qgis_ribbon.qgis_integration import map_tab_commands as cmds
    from qgis_ribbon.features.map_tabs import controller as mt
    controller, _ui, _user = tabs
    assert mt.running() is controller
    env = type("Env", (), {"iface": fake_iface})()
    themes = project["project"].mapThemeCollection()
    answers = ["Plan"]
    monkeypatch.setattr(QInputDialog, "getText", staticmethod(lambda *a, **k: (answers.pop(0), True)))
    cmds.save(env, controller)                                   # ohne Thema: fragt nach Namen, legt an
    assert controller.model.current().theme == "Plan" and themes.hasMapTheme("Plan")
    entries = cmds.kartenthema_galerie(env, None)()
    assert [e.label for e in entries] == [tr("No Map Theme"), "Plan"] and entries[1].checked
    answers.append("Neu")
    cmds.new(env, controller)
    assert controller.model.current().theme == "Neu"
    layout = QgsPrintLayout(project["project"])
    layout.initializeDefaults()
    layout.setName("Druck")
    item = QgsLayoutItemMap(layout)
    layout.addLayoutItem(item)
    item.setFollowVisibilityPreset(True)
    item.setFollowVisibilityPresetName("Neu")
    project["project"].layoutManager().addLayout(layout)
    answers.append("Umbenannt")
    cmds.rename(env, controller)
    assert controller.model.current().theme == "Umbenannt" and not themes.hasMapTheme("Neu")
    assert item.followVisibilityPresetName() == "Umbenannt"     # Layouts folgen dem neuen Namen
    assert cmds.theme_layouts("Umbenannt") == ["Druck"]
    asked = []
    monkeypatch.setattr(QMessageBox, "question", staticmethod(
        lambda _p, _t, text, *a: (asked.append(text), QMessageBox.StandardButton.Yes)[1]))
    cmds.delete(env, controller)
    assert "Druck" in asked[0] and not themes.hasMapTheme("Umbenannt")
    assert controller.model.current().theme is None
    cmds.new_tab(env, controller)
    assert len(controller.model) == 2
    entries = cmds.kartenthema_galerie(env, None)()             # beim Öffnen neu: gilt dem aktiven Reiter
    assert [e.checked for e in entries if e.label == controller.model.current().theme] == [True]  # eigenes Thema
    next(e for e in entries if e.label == "Plan").callback()
    assert controller.model.current().theme == "Plan"


def test_map_theme_group_follows_active_tab(fake_iface, settings, project, central):
    p = RibbonPlugin(fake_iface, settings=settings)
    p.initGui()
    settle()
    try:
        make_themes(fake_iface, project)
        logic = p.logic
        assert logic.command_enabled("kartenthema_speichern")    # ohne Thema: speichern legt eins an
        assert not logic.command_enabled("kartenthema_loeschen")
        p.map_tabs.set_theme(0, "Nur A")
        settle()
        assert not logic.command_enabled("kartenthema_speichern") and logic.command_enabled("kartenthema_loeschen")
        project["project"].layerTreeRoot().findLayer(project["b"].id()).setItemVisibilityChecked(True)
        settle()
        settle()
        assert logic.command_enabled("kartenthema_speichern")    # abweichend: speichern möglich
    finally:
        p.unload()
        settle()
    from qgis_ribbon.qgis_integration import custom_commands
    from qgis_ribbon.features.map_tabs import controller as mt
    assert mt.running() is None and "ribbon.kartenthema_speichern" not in custom_commands.registered()


def test_map_theme_commands_edge_cases(fake_iface, tabs, project, monkeypatch):
    from qgis.gui import QgsMapCanvas
    from qgis.PyQt.QtWidgets import QInputDialog
    from qgis_ribbon.qgis_integration import custom_commands, map_tab_commands as cmds
    from qgis_ribbon.features.map_tabs import controller as mt
    controller, _ui, _user = tabs
    env = type("Env", (), {"iface": fake_iface})()
    themes = make_themes(fake_iface, project)
    answers = [("", False), ("Nur B", True)]
    monkeypatch.setattr(QInputDialog, "getText", staticmethod(lambda *a, **k: answers.pop(0)))
    cmds.new(env, controller)                                    # abgebrochen: nichts
    cmds.new(env, controller)                                    # Name vergeben: Hinweis, kein „Nur B 2“
    assert themes.mapThemes() == ["Nur A", "Nur B"] and controller.model.current().theme is None
    controller.set_theme(0, "Nur A")
    answers.append(("Nur B", True))
    cmds.rename(env, controller)                                 # auf vorhandenen Namen: bleibt
    assert controller.model.current().theme == "Nur A" and themes.mapThemes() == ["Nur A", "Nur B"]
    made = []
    main = fake_iface.mapCanvas()
    main.setExtent(QgsRectangle(0, 0, 10, 10))

    def create(name):
        canvas = QgsMapCanvas()
        canvas.setObjectName(name)
        made.append(canvas)
        return canvas
    monkeypatch.setattr(fake_iface, "createNewMapCanvas", create, raising=False)
    monkeypatch.setattr(fake_iface, "mapCanvases", lambda: [main] + made, raising=False)
    view = cmds.open_view(env, controller)
    assert view.objectName() == MAP and view.theme() == "Nur A"
    assert view.extent().center().x() == pytest.approx(main.extent().center().x(), abs=0.5)
    assert cmds.open_view(env, controller).objectName() == MAP + " 2"
    for canvas in made:
        canvas.deleteLater()
    controller.stop()
    assert mt.running() is None
    result = cmds.BUTTONS["ribbon.kartenreiter_neu"](env, None)
    assert isinstance(result, custom_commands.Unavailable)
    controller.start()


def test_legend_checks_do_not_split_styles(fake_iface, tabs, project):
    from qgis.core import QgsCategorizedSymbolRenderer, QgsRendererCategory, QgsSymbol
    controller, _ui, _user = tabs
    a = project["a"]
    cats = [QgsRendererCategory(v, QgsSymbol.defaultSymbol(a.geometryType()), str(v)) for v in (1, 2)]
    a.setRenderer(QgsCategorizedSymbolRenderer("wert", cats))
    two_tabs_sharing_a(fake_iface, controller, project)
    fake_iface.set_active_layer(a)
    key = a.renderer().legendSymbolItems()[0].ruleKey()
    a.renderer().checkLegendSymbolItem(key, False)               # Kategorie in der Layerliste abgehakt
    a.emitStyleChanged()
    settle()
    assert len(_style_names(a)) == 1 and not controller.styles.own_styles
    a.styleManager().renameStyle(a.styleManager().currentStyle(), "Umbenannt")   # Kopie folgt dem Namen
    assert controller.styles.copy[0] == "Umbenannt"


def test_tabs_wait_for_the_map_behind_the_welcome_page(fake_iface, settings, project, central):
    """Die Willkommensseite von QGIS liegt im Stapel der Karte: Leiste und Befehle erst mit der Karte."""
    stack = central.parentWidget().findChildren(QStackedWidget)[0]
    welcome = QWidget(stack)
    stack.addWidget(welcome)
    stack.setCurrentWidget(welcome)
    before = cells(central)
    p = RibbonPlugin(fake_iface, settings=settings)
    p.initGui()
    settle()
    try:
        bar, logic = p.map_tabs_ui.bar, p.logic
        assert bar.isHidden() and not p.map_tabs.map_shown()
        assert not logic.command_enabled("kartenreiter_neu")
        stack.setCurrentWidget(fake_iface.mapCanvas())      # Projekt geöffnet oder Layer hinzugefügt
        settle()
        assert not bar.isHidden() and logic.command_enabled("kartenreiter_neu")
        stack.setCurrentWidget(welcome)                     # neues, leeres Projekt: wieder die Startseite
        settle()
        assert bar.isHidden() and not logic.command_enabled("kartenreiter_neu")
        p.map_tabs_ui.set_visible(False)
        stack.setCurrentWidget(fake_iface.mapCanvas())
        settle()
        assert bar.isHidden()                               # ausgeblendet bleibt ausgeblendet
        p.map_tabs_ui.set_visible(True)
        assert not bar.isHidden()
        stack.setCurrentWidget(welcome)
        settle()
    finally:
        p.unload()
        settle()
    assert cells(central) == before and stack.currentWidget() is welcome
    flush_deletes()
    assert not fake_iface.mainWindow().findChildren(QTabBar, "ribbon_map_tabbar")


class QgsWelcomeScreen(QWidget):
    """Wie in QGIS 4: Willkommensseite als eigenes Kind über dem Mittelteil (nicht im Gitter)."""


def test_tabs_wait_for_the_qgis4_welcome_screen(fake_iface, settings, project, central):
    widget = central.parentWidget()
    welcome = QgsWelcomeScreen(widget)
    welcome.setGeometry(0, 0, 200, 100)
    welcome.show()
    p = RibbonPlugin(fake_iface, settings=settings)
    p.initGui()
    settle()
    controller = p.map_tabs
    try:
        bar, logic = p.map_tabs_ui.bar, p.logic
        assert bar.isHidden() and not logic.command_enabled("kartenreiter_neu")
        welcome.hide()                                      # QGIS: erster Layer oder Projekt geladen
        settle()
        assert not bar.isHidden() and logic.command_enabled("kartenreiter_neu")
        welcome.show()
        settle()
        assert bar.isHidden()
        welcome.deleteLater()                               # verschwindet ganz: Karte gilt als sichtbar
        flush_deletes()
        assert not bar.isHidden() and controller.map_shown()
        again = QgsWelcomeScreen(widget)                    # neu angelegt: mit „Projekt geleert“ gefunden
        again.show()
        project["project"].clear()
        settle()
        assert bar.isHidden() and controller._welcome is again
        again.hide()
        settle()
        assert not bar.isHidden()
    finally:
        p.unload()
        settle()
    assert controller._welcome is None and controller._stack is None
