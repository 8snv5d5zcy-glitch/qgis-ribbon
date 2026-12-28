"""Tastenkürzel eigener Befehle (QGIS-Kürzelverwaltung) und Leertaste beim Georeferenzieren."""
import pytest
from qgis.core import QgsCoordinateReferenceSystem, QgsProject, QgsRectangle
from qgis.gui import QgsGui
from qgis.PyQt.QtCore import QEvent, Qt
from qgis.PyQt.QtGui import QKeyEvent, QKeySequence
from qgis.PyQt.QtWidgets import QAction, QApplication

from qgis_ribbon.plugin import RibbonPlugin
from qgis_ribbon.qgis_integration import command_shortcuts
from qgis_ribbon.features.georef import commands as georef_commands, session as georef_session
from qgis_ribbon.ui import settings_dialog

WIDTH, HEIGHT = 40, 30
NO_MODS = Qt.KeyboardModifier.NoModifier


def settle():
    for _ in range(3):
        QApplication.processEvents()


def make_image(path):
    from osgeo import gdal
    ds = gdal.GetDriverByName("GTiff").Create(path, WIDTH, HEIGHT, 1, gdal.GDT_Byte)
    ds.GetRasterBand(1).Fill(120)
    ds = None
    return path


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
    c.setExtent(QgsRectangle(1000, 2000, 1400, 2300))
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


def shortcut_action(fake_iface, cid):
    return fake_iface.mainWindow().findChild(QAction, command_shortcuts.object_name(cid))


def command(plugin, cid):
    return plugin.resolver.resolve(plugin.ribbon.commands[cid]).action


def space(canvas, kind, repeat=False):
    QApplication.sendEvent(canvas, QKeyEvent(kind, Qt.Key.Key_Space, NO_MODS, "", repeat))


def tap(canvas):
    space(canvas, QEvent.Type.KeyPress)
    space(canvas, QEvent.Type.KeyRelease)


# -- Kürzel in der QGIS-Kürzelverwaltung ------------------------------------------------

def test_actions_registered_with_qgis_and_follow_the_command(plugin, fake_iface, canvas, image):
    manager = QgsGui.shortcutsManager()
    point, swipe = shortcut_action(fake_iface, "georef_passpunkt"), shortcut_action(fake_iface, "georef_wischen")
    assert point is not None and swipe is not None
    assert point in manager.listActions() and swipe in manager.listActions()
    assert manager.defaultKeySequence(point) == "P" and point.shortcut() == QKeySequence("P")
    assert swipe.shortcut() == QKeySequence("W")
    assert point in fake_iface.mainWindow().actions()
    assert not point.isEnabled() and not swipe.isEnabled()          # ohne Sitzung wirkungslos
    georef_commands.start(plugin.resolver.env, path=image)
    settle()
    assert point.isEnabled() and swipe.isEnabled()
    point.trigger()
    settle()
    assert isinstance(canvas.mapTool(), georef_session.GcpTool)
    swipe.trigger()
    settle()
    assert command(plugin, "georef_wischen").isChecked() and not command(plugin, "georef_passpunkt").isChecked()
    assert plugin.resolver.resolve(plugin.ribbon.commands["georef_passpunkt"]).shortcut == "P"
    georef_session.manager().cancel()
    settle()
    assert not point.isEnabled()


def test_changed_shortcut_is_kept_and_unload_removes_actions(fake_iface, settings, canvas, project):
    manager = QgsGui.shortcutsManager()
    plugin = RibbonPlugin(fake_iface, settings=settings)
    plugin.initGui()
    settle()
    try:
        point = shortcut_action(fake_iface, "georef_passpunkt")
        assert manager.setKeySequence(point, "Ctrl+Alt+K")
        plugin._rebuild()
        settle()
        point = shortcut_action(fake_iface, "georef_passpunkt")
        assert point.shortcut() == QKeySequence("Ctrl+Alt+K")          # QGIS merkt sich die Belegung
        tip = plugin.resolver.resolve(plugin.ribbon.commands["georef_passpunkt"]).shortcut
        assert tip == QKeySequence("Ctrl+Alt+K").toString(QKeySequence.SequenceFormat.NativeText)
        manager.setKeySequence(point, "P")
    finally:
        before = len(manager.listActions())
        plugin.unload()
        settle()
    assert shortcut_action(fake_iface, "georef_passpunkt") is None
    assert not [a for a in fake_iface.mainWindow().actions()
                if a.objectName().startswith(command_shortcuts.OBJECT_PREFIX)]
    assert len(manager.listActions()) == before - 2
    assert not [a for a in manager.listActions() if a.objectName().startswith(command_shortcuts.OBJECT_PREFIX)]


# -- Leertaste ---------------------------------------------------------------------------

def test_space_toggles_image(plugin, canvas, image, settings):
    session = georef_commands.start(plugin.resolver.env, path=image)
    settle()
    show = command(plugin, "georef_bild")
    assert session.image_visible()
    tap(canvas)
    assert not session.image_visible() and not show.isChecked()
    space(canvas, QEvent.Type.KeyPress)
    space(canvas, QEvent.Type.KeyRelease, repeat=True)              # Wiederholung zählt nicht
    space(canvas, QEvent.Type.KeyPress, repeat=True)
    assert not session.image_visible()
    space(canvas, QEvent.Type.KeyRelease)
    assert session.image_visible() and show.isChecked()


def test_space_hold_and_off(plugin, canvas, image, settings):
    session = georef_commands.start(plugin.resolver.env, path=image)
    settle()
    georef_session.set_space_mode(georef_session.SPACE_HOLD, settings)
    space(canvas, QEvent.Type.KeyPress)
    assert not session.image_visible()
    space(canvas, QEvent.Type.KeyRelease)
    assert session.image_visible()
    georef_session.set_space_mode(georef_session.SPACE_OFF, settings)
    tap(canvas)
    assert session.image_visible()
    georef_session.set_space_mode(georef_session.SPACE_TOGGLE, settings)
    assert settings.value(georef_session.SPACE_KEY) is None           # Standard wird nicht gespeichert


def test_space_filter_only_during_session(plugin, canvas, image):
    session = georef_commands.start(plugin.resolver.env, path=image)
    settle()
    space_key = georef_session.manager().space
    assert space_key is not None
    georef_session.manager().cancel()
    settle()
    assert georef_session.manager().space is None
    tap(canvas)                                                      # nichts passiert, kein Fehler
    assert not session.alive()


# -- Einstellungen, Seite Tastatur ---------------------------------------------------------

def test_keyboard_page_lists_shortcuts_and_sets_space(plugin, settings):
    dlg = plugin.widget.settings_dialog("keyboard")
    page = dlg.page("keyboard")
    assert isinstance(page, settings_dialog.KeyboardPage)
    georef = {e.command_id: e.sequence for e in page.georef_table.entries if e.sequence}
    assert georef == {"georef_passpunkt": "P", "georef_wischen": "W"}
    assert not [e for e in page.table.entries if e.command_id.startswith("georef_")]   # nicht unter Allgemein
    assert page.space.currentData() == georef_session.SPACE_TOGGLE
    page.space.setCurrentIndex(page.space.findData(georef_session.SPACE_HOLD))
    assert page.apply()
    assert georef_session.space_mode(settings) == georef_session.SPACE_HOLD
    dlg.reject()
    dlg.deleteLater()


def test_real_key_press_selects_the_tool(plugin, fake_iface, canvas, image):
    from qgis.PyQt.QtTest import QTest
    mw = fake_iface.mainWindow()
    mw.show()
    mw.activateWindow()
    QApplication.setActiveWindow(mw)
    settle()
    georef_commands.start(plugin.resolver.env, path=image)
    settle()
    canvas.setFocus()
    QTest.keyClick(mw, Qt.Key.Key_P)
    settle()
    assert isinstance(canvas.mapTool(), georef_session.GcpTool)
    QTest.keyClick(mw, Qt.Key.Key_W)
    settle()
    assert command(plugin, "georef_wischen").isChecked()


def test_keyboard_page_has_general_and_georef_tabs(plugin):
    dlg = plugin.widget.settings_dialog("keyboard")
    page = dlg.page("keyboard")
    assert [page.tabs.tabText(i) for i in range(page.tabs.count())] in (["General", "Georeferencing", "Layout"],
                                                                        ["Allgemein", "Georeferenzieren", "Layout"])
    geo = page.tabs.widget(1)
    assert page.space.parent() is not None and geo.isAncestorOf(page.space)
    assert geo.isAncestorOf(page.georef_table)
    assert page.tabs.widget(0).isAncestorOf(page.keytips) and not page.tabs.widget(0).isAncestorOf(page.space)
    dlg.reject()
    dlg.deleteLater()
