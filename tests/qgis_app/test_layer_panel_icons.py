"""Kontur-Icons in der Leiste über dem Layer-Bedienfeld (LayerPanelIcons)."""
import pytest
from qgis.core import QgsApplication
from qgis.PyQt.QtCore import Qt
from qgis.PyQt.QtGui import QColor, QIcon, QPixmap
from qgis.PyQt.QtWidgets import QAction, QApplication, QDockWidget, QMenu, QToolBar, QToolButton

from qgis_ribbon.ui import icons
from qgis_ribbon.kit import theme
from qgis_ribbon.ui.layer_panel_icons import DOCK_NAME, LayerPanelIcons, theme_path


def settle():
    for _ in range(3):
        QApplication.processEvents()


def own(icon):
    """Zeigt das Icon ein Kontur-Motiv (nicht das QGIS-Icon)?"""
    return icon.pixmap(16, 16).toImage() != QgsApplication.getThemeIcon("/mActionAddGroup.svg").pixmap(
        16, 16).toImage()


@pytest.fixture
def panel(fake_iface):
    """Dock „Layers“ wie in QGIS: Aktionen mit Icon, ein Knopf mit eigenem Icon und Menü, ein fremder Knopf."""
    mw = fake_iface.mainWindow()
    dock = QDockWidget("Layer", mw)
    dock.setObjectName(DOCK_NAME)
    bar = QToolBar(dock)
    dock.setWidget(bar)
    group = QAction(QgsApplication.getThemeIcon("/mActionAddGroup.svg"), "Gruppe hinzufügen", bar)
    bar.addAction(group)
    eye = QToolButton(bar)
    eye.setIcon(QgsApplication.getThemeIcon("/mActionShowAllLayers.svg"))
    eye.setMenu(QMenu(eye))
    eye.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
    bar.addWidget(eye)
    pix = QPixmap(16, 16)
    pix.fill(QColor("#ff0000"))
    foreign = QAction(QIcon(pix), "Fremdes Plugin", bar)
    bar.addAction(foreign)
    mw.addDockWidget(Qt.DockWidgetArea.LeftDockWidgetArea, dock)
    yield {"group": group, "eye": eye, "foreign": foreign, "dock": dock}
    mw.removeDockWidget(dock)
    dock.deleteLater()
    settle()


def test_recognises_buttons_by_theme_icon(panel):
    cands = ("/mActionAddGroup.svg", "/mActionShowAllLayers.svg")
    assert theme_path(panel["group"].icon(), cands) == "/mActionAddGroup.svg"
    assert theme_path(panel["eye"].icon(), cands) == "/mActionShowAllLayers.svg"
    assert theme_path(panel["foreign"].icon(), cands) is None


def test_sets_motifs_and_restores(panel, fake_iface):
    group, eye, foreign = panel["group"], panel["eye"], panel["foreign"]
    before = {"group": group.icon().cacheKey(), "eye": eye.icon().cacheKey(), "foreign": foreign.icon().cacheKey()}
    ctl = LayerPanelIcons(fake_iface)
    ctl.start()
    assert len(ctl.entries) == 2
    assert group.icon().cacheKey() != before["group"] and own(group.icon())
    assert eye.icon().cacheKey() != before["eye"]
    assert foreign.icon().cacheKey() == before["foreign"]                   # fremde Knöpfe bleiben
    set_key = group.icon().cacheKey()
    ctl.refresh()                                                           # Moduswechsel: neu gesetzt
    assert group.icon().cacheKey() != set_key
    ctl.stop()
    assert group.icon().cacheKey() == before["group"] and eye.icon().cacheKey() == before["eye"]
    assert ctl.entries == []


def test_icons_off_shows_qgis_icon(panel, fake_iface):
    ctl = LayerPanelIcons(fake_iface)
    ctl.start()
    tokens = theme.current()
    try:
        assert own(panel["group"].icon())
        theme._set_current(tokens, {"mode": "auto", "whole": False, "icons": False})
        assert not own(panel["group"].icon())                               # „Eigene Icons“ aus: QGIS-Icon
    finally:
        theme._set_current(tokens, {"mode": "auto", "whole": False, "icons": True})
        ctl.stop()


def test_keeps_icon_qgis_set_meanwhile(panel, fake_iface):
    ctl = LayerPanelIcons(fake_iface)
    ctl.start()
    other = QgsApplication.getThemeIcon("/mActionRemoveLayer.svg")
    panel["group"].setIcon(other)                                           # QGIS setzt selbst ein Icon
    ctl.refresh()                                                           # Moduswechsel überschreibt es nicht
    assert panel["group"].icon().cacheKey() == other.cacheKey()
    ctl.stop()
    assert panel["group"].icon().cacheKey() == other.cacheKey()


def test_plugin_unload_restores_layer_panel(panel, fake_iface, settings):
    from qgis_ribbon.plugin import RibbonPlugin
    before = panel["group"].icon().cacheKey()
    p = RibbonPlugin(fake_iface, settings=settings)
    p.initGui()
    settle()
    try:
        assert p.layer_icons is not None and len(p.layer_icons.entries) == 2
        assert icons.icon_set().for_qgis_icon("/mActionAddGroup.svg") == "gruppe_neu"
        assert own(panel["group"].icon())                                  # QGIS hell, Ribbon automatisch
        p.themes.set("mode", "dunkel")                                     # Ribbon dunkel, QGIS hell
        settle()
        assert panel["group"].icon().cacheKey() == before                  # QGIS-Icon: Kontur passt nicht
        override = p.themes.lightness_override
        p.themes.lightness_override = lambda: 40                           # QGIS wechselt auf dunkel
        p.themes._on_palette()                                             # fester Modus: kein „changed“
        assert own(panel["group"].icon())
        p.themes.lightness_override = override
        p.themes._on_palette()
        assert panel["group"].icon().cacheKey() == before
        p.themes.set("whole", True)                                        # ganz QGIS dunkel: wieder Kontur
        settle()
        assert own(panel["group"].icon())
        p.themes.set("whole", False)
        p.themes.set("mode", "hell")
        settle()
        assert own(panel["group"].icon())
    finally:
        p.unload()
        settle()
        theme._set_current(theme.themes().tokens("hell"), {"mode": "auto", "whole": False, "icons": True})
    assert panel["group"].icon().cacheKey() == before
