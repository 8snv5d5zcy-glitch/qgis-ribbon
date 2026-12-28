"""Neuaufbau des Ribbons: Gesamtbild bleibt stehen, Plugin-Änderungen entprellt und gedrosselt, Strukturdiff.

Dazu das Mausrad über der Tableiste (nur sichtbare Tabs). Anlass: Mitschnitt 2026-12-11.
"""
import time
import types

import pytest
from qgis.core import QgsApplication
from qgis.PyQt.QtCore import QEvent, QObject, QPoint, QPointF, Qt
from qgis.PyQt.QtGui import QWheelEvent
from qgis.PyQt.QtWidgets import QAction, QApplication, QLabel, QMenu

from qgis_ribbon import plugin as plugin_module
from qgis_ribbon.core import profile_report
from qgis_ribbon.plugin import RibbonPlugin
from qgis_ribbon.qgis_integration import extensions as extensions_module
from qgis_ribbon.qgis_integration import profiler as prof
from qgis_ribbon.kit import theme
from qgis_ribbon.ui.ribbon_widget import RibbonTabBar
from qgis_ribbon.ui.whole_theme import MARKER


def settle():
    for _ in range(3):
        QgsApplication.processEvents()
    QgsApplication.sendPostedEvents(None, 0)
    QgsApplication.processEvents()


def wait(seconds):
    end = time.perf_counter() + seconds
    while time.perf_counter() < end:
        QgsApplication.processEvents()
        time.sleep(0.005)


class StyleEvents(QObject):
    """Zählt Stil- und Palettenwechsel an einem Fenster außerhalb des Hauptfensters (wie die Attributtabelle)."""

    def __init__(self, widget):
        QObject.__init__(self)
        self.n = 0
        widget.installEventFilter(self)

    def eventFilter(self, obj, event):  # noqa: N802 (Qt)
        if event.type() in (QEvent.Type.StyleChange, QEvent.Type.PaletteChange):
            self.n += 1
        return False


@pytest.fixture
def plugin(fake_iface, settings):
    mw = fake_iface.mainWindow()
    menu = QMenu("Erweiterungen", mw)
    menu.setObjectName("mPluginMenu")
    mw.menuBar().addMenu(menu)
    sub = menu.addMenu("Vermessung")
    act = QAction("Messen", mw)
    act.setObjectName("vermessung_messen")
    sub.addAction(act)
    settle()
    p = RibbonPlugin(fake_iface, settings=settings)
    p.initGui()
    settle()
    p.test_menu = sub
    p.test_action = act
    p.test_key = next(k for k, a in p.catalog._actions.items() if a is act)
    yield p
    p.unload()
    settle()
    theme._set_current(theme.themes().tokens("hell"), {"mode": "auto", "whole": False})


def test_rebuild_keeps_whole_theme_and_unload_restores(plugin):
    app = QgsApplication.instance()
    old_sheet, old_palette = app.styleSheet(), app.palette()
    probe = QLabel("Tabelle")       # eigenes Fenster: erreicht nur Stylesheet und Palette der Anwendung
    probe.show()
    try:
        plugin.themes.set("whole", True)
        settle()
        assert MARKER in app.styleSheet()
        whole, sheet, palette = plugin.whole, app.styleSheet(), app.palette()
        events = StyleEvents(probe)
        widget = plugin.widget
        plugin.request_rebuild()
        settle()
        assert plugin.widget is not widget                       # wirklich neu aufgebaut
        assert plugin.whole is whole and whole.active
        assert app.styleSheet() == sheet and app.palette() == palette
        assert events.n == 0, "Neuaufbau hat die ganze Anwendung neu poliert"
        assert plugin.themes.lightness_override == whole.base_lightness
        # Abschalten nach dem Neuaufbau nimmt alles zurück
        plugin.themes.set("whole", False)
        assert app.styleSheet() == old_sheet and app.palette() == old_palette
        plugin.themes.set("whole", True)
        plugin.request_rebuild()
        settle()
        plugin.unload()
        settle()
        assert plugin.whole is None
        assert app.styleSheet() == old_sheet and app.palette() == old_palette
    finally:
        probe.close()
        probe.deleteLater()


def test_classic_interface_restores_whole_theme(plugin):
    app = QgsApplication.instance()
    old_sheet, old_palette = app.styleSheet(), app.palette()
    plugin.themes.set("whole", True)
    settle()
    plugin.set_classic(True)
    settle()
    assert plugin.widget is None and plugin.whole is None
    assert app.styleSheet() == old_sheet and app.palette() == old_palette
    plugin.set_classic(False)
    settle()
    assert plugin.widget is not None and MARKER in app.styleSheet()


def test_unload_after_failed_build_restores_whole_theme(plugin, monkeypatch):
    app = QgsApplication.instance()
    old_sheet = app.styleSheet()
    plugin.themes.set("whole", True)
    settle()

    def broken():
        raise RuntimeError("Aufbau scheitert")
    monkeypatch.setattr(plugin, "_build", broken)
    with pytest.raises(RuntimeError):
        plugin._rebuild()
    assert plugin.widget is None and plugin.whole is not None   # stehen geblieben
    monkeypatch.undo()
    plugin.unload()
    settle()
    assert app.styleSheet() == old_sheet


def test_plugin_changes_right_after_a_rebuild_wait(plugin, monkeypatch):
    monkeypatch.setattr(plugin_module, "REBUILD_GAP_MS", 2000)
    monkeypatch.setattr(plugin_module, "REBUILD_GAP_MAX_MS", 10000)
    plugin.request_rebuild()
    settle()
    assert plugin._rebuilt_at is not None
    plugin.rebuild_ms = 10.0
    assert plugin.rebuild_gap_ms() == 2000
    plugin.rebuild_ms = 4000.0
    assert plugin.rebuild_gap_ms() == 8000            # langsame Neuaufbauten: doppelter Abstand
    plugin.rebuild_ms = 9000.0
    assert plugin.rebuild_gap_ms() == 10000
    plugin.rebuild_ms = 10.0
    widget = plugin.widget
    plugin.catalog.changed.emit()                     # Plugin ändert seine Aktionen gleich danach wieder
    settle()
    assert plugin.widget is widget                    # noch kein Neuaufbau
    assert plugin._throttle.isActive() and 0 < plugin._throttle.remainingTime() <= 2100   # grobe Zeitgeber: bis 5 %
    plugin.catalog.changed.emit()                     # weitere Änderungen: ein Neuaufbau
    assert plugin._throttle.isActive()
    plugin._throttle.timeout.emit()                   # Abstand abgelaufen
    settle()
    assert plugin.widget is not widget
    # Anpassungen des Nutzers bauen sofort neu auf, auch dicht hinter einem Neuaufbau
    widget = plugin.widget
    plugin.request_rebuild()
    settle()
    assert plugin.widget is not widget
    # Nach dem Abstand: sofort
    plugin._rebuilt_at = time.perf_counter() - 3.0
    widget = plugin.widget
    plugin.catalog.changed.emit()
    settle()
    assert plugin.widget is not widget


def test_unload_stops_pending_throttled_rebuild(plugin, monkeypatch):
    monkeypatch.setattr(plugin_module, "REBUILD_GAP_MS", 2000)
    monkeypatch.setattr(plugin_module, "REBUILD_GAP_MAX_MS", 10000)
    plugin.request_rebuild()
    settle()
    plugin.catalog.changed.emit()
    timer = plugin._throttle
    assert timer.isActive()
    plugin.unload()
    settle()
    assert plugin._throttle is None and plugin.widget is None
    plugin.initGui()          # Fixture entlädt am Ende noch einmal
    settle()


def test_catalog_debounces_changes(plugin, monkeypatch):
    monkeypatch.setattr(extensions_module, "DEBOUNCE_MS", 300)
    plugin.request_rebuild()                          # neuer Katalog mit der Ruhezeit
    settle()
    catalog = plugin.catalog
    assert catalog._timer.interval() == 300 and catalog._timer.isSingleShot()
    changes = []
    catalog.changed.connect(lambda: changes.append(1))
    for text in ("Eins", "Zwei", "Drei"):             # viele Änderungen kurz nacheinander: ein Suchlauf
        plugin.test_menu.addAction(QAction(text, plugin.test_menu))
        settle()
    assert not changes and catalog._timer.isActive()
    wait(0.5)
    assert changes == [1]


def test_catalog_reports_what_changed_and_why(plugin):
    catalog = plugin.catalog
    catalog.track_causes(True)
    changes = []
    catalog.changed.connect(lambda: changes.append((catalog.last_diff, list(catalog.last_causes))))
    plugin.test_menu.addAction(QAction("Fläche", plugin.test_menu))
    settle()
    diff, causes = changes[0]
    assert len(diff["added"]) == 1 and not diff.get("removed") and not diff.get("changed")
    assert any(c.startswith("ActionAdded QMenu#") for c in causes)
    # Text einer Aktion mit objectName: gleicher Schlüssel, geänderte Beschriftung
    catalog = plugin.catalog                          # neu nach dem Neuaufbau
    changes.clear()
    catalog.changed.connect(lambda: changes.append(catalog.last_diff))
    plugin.test_action.setText("Messen 2")
    plugin.test_menu.addAction(QAction("Dritte", plugin.test_menu))   # Text allein meldet kein Ereignis
    settle()
    diff = changes[0]
    assert diff["changed"] == {plugin.test_key: ["label"]} and len(diff["added"]) == 1
    # Ohne Anonymisierung mit Texten
    catalog = plugin.catalog
    catalog.diff_texts = True
    changes.clear()
    catalog.changed.connect(lambda: changes.append(catalog.last_diff))
    plugin.test_action.setText("Messen 3")
    plugin.test_menu.addAction(QAction("Vierte", plugin.test_menu))
    settle()
    assert changes[0]["changed"] == {plugin.test_key: {"label": ["Messen 2", "Messen 3"]}}


def test_profiler_writes_diff_and_causes(plugin, fake_iface, tmp_path):
    path = prof.start(folder=str(tmp_path), iface=fake_iface, plugin=plugin, stall_ms=100)
    try:
        plugin.test_menu.addAction(QAction("Neu", plugin.test_menu))
        settle()
        wait(0.1)
    finally:
        prof.stop()
    records = profile_report.load(path)
    trig = [r for r in records if r.get("k") == "trigger" and r.get("src") == "extensions.changed"]
    assert trig and trig[0]["diff"].get("added") and trig[0]["causes"]
    entries, causes = profile_report.catalog_changes(records)
    assert any(name.startswith("added ") for name in entries) and causes
    assert plugin.catalog._causes is None and not plugin.catalog.diff_texts   # nach dem Ende aus


# -- Mausrad ---------------------------------------------------------------------------

def tab_bar(contextual):
    """Tableiste mit Haupt-Tabs und ausgeblendeten Kontext-Tabs dahinter."""
    tabs = [types.SimpleNamespace(context=("vektor" if c else None), contextual=c) for c in contextual]
    bar = RibbonTabBar(types.SimpleNamespace(tabs=tabs))
    for i in range(len(tabs)):
        bar.addTab("Tab %d" % i)
    bar.add_end()
    bar.resize(900, 40)
    bar.show()
    settle()
    return bar


def wheel(bar, dy):
    event = QWheelEvent(QPointF(5, 5), QPointF(5, 5), QPoint(0, 0), QPoint(0, dy),
                        Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier,
                        Qt.ScrollPhase.NoScrollPhase, False)
    QApplication.sendEvent(bar, event)


def test_wheel_only_reaches_visible_tabs(qgis_app):
    bar = tab_bar([False, False, False, True, True, True])
    try:
        bar.setTabVisible(4, False)          # zweiter Kontext-Tab ausgeblendet
        bar.setTabVisible(5, False)          # letzter Kontext-Tab ausgeblendet
        bar.setCurrentIndex(3)               # „Daten“: letzter sichtbarer Tab
        wheel(bar, -120)                     # weiter nach rechts: bleibt
        assert bar.currentIndex() == 3
        wheel(bar, 120)
        assert bar.currentIndex() == 2
        bar.setTabVisible(4, True)
        bar.setTabVisible(3, False)
        bar.setCurrentIndex(2)
        wheel(bar, -120)                     # überspringt den ausgeblendeten Tab 3
        assert bar.currentIndex() == 4
        wheel(bar, -120)
        assert bar.currentIndex() == 4       # Abschluss-Tab und Ausgeblendetes nie
        bar.setCurrentIndex(0)
        wheel(bar, 120)
        assert bar.currentIndex() == 0
        wheel(bar, -40)                      # Touchpad: kleine Schritte sammeln
        wheel(bar, -40)
        assert bar.currentIndex() == 0
        wheel(bar, -40)
        assert bar.currentIndex() == 1
    finally:
        bar.close()
        bar.deleteLater()
        settle()
