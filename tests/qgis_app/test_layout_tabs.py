"""Layouts als Reiter in einem Fenster (LayoutTabController, LayoutTabBar)."""

import pytest
from qgis.core import QgsPrintLayout, QgsProject
from qgis.PyQt.QtCore import QCoreApplication, QEvent, QRect
from qgis.PyQt.QtWidgets import QApplication, QMainWindow, QToolBar, QWidget

from qgis_ribbon.features.layout_tabs import controller as layout_tabs
from qgis_ribbon.features.layout_tabs.controller import TOOLBAR_NAME, LayoutTabController
from qgis_ribbon.qgis_integration.user_settings import UserSettings
from qgis_ribbon.features.layout_tabs import bar as layout_tab_bar
from tests.qgis_app.test_designer_ribbon import FakeDesigner


def settle(n=5):
    for _ in range(n):
        QApplication.processEvents()


def flush_deletes():
    for _ in range(3):
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        QApplication.processEvents()


@pytest.fixture
def layouts():
    project = QgsProject.instance()
    made = []

    def make(name):
        layout = QgsPrintLayout(project)
        layout.setName(name)
        project.layoutManager().addLayout(layout)
        made.append(layout)
        return layout
    yield make
    for layout in made:
        project.layoutManager().removeLayout(layout)


class FakeQgsSettings(object):
    """Gespeicherte Lage des Layout-Fensters (``LayoutDesigner/geometry``), ohne das Profil anzufassen."""
    saved = None
    Section = layout_tabs.QgsSettings.Section

    def value(self, key, defaultValue=None, section=None):  # noqa: N803 (QGIS)
        return FakeQgsSettings.saved if key == "LayoutDesigner/geometry" else defaultValue


@pytest.fixture
def group(fake_iface, settings, monkeypatch):
    """Controller mit Reiterleisten; ``open(name)`` öffnet ein Layout wie QGIS (Fenster, Signal)."""
    FakeQgsSettings.saved = None
    monkeypatch.setattr(layout_tabs, "QgsSettings", FakeQgsSettings)
    c = LayoutTabController(fake_iface, UserSettings(settings), bar_factory=layout_tab_bar.make_bar)
    c.start()
    designers = []

    def open_layout(layout, geometry=None, wait=True):
        d = FakeDesigner(master=layout)
        w = d.window()
        w.setGeometry(geometry or QRect(100 + 40 * len(designers), 100, 700, 500))
        w.show()
        designers.append(d)
        fake_iface.designers_open.append(d)
        fake_iface.layoutDesignerOpened.emit(d)
        if wait:
            settle()
        return d

    def close(d):
        if d in fake_iface.designers_open:
            fake_iface.layoutDesignerWillBeClosed.emit(d)
            fake_iface.designers_open.remove(d)
        d.window().hide()

    c.open = open_layout
    c.close_designer = close
    yield c
    c.stop()
    for d in designers:
        close(d)
        d.window().deleteLater()
    flush_deletes()


def tabs_of(window):
    bar = window.findChild(layout_tab_bar.LayoutTabBar)
    return [bar.tabs.tabText(i) for i in range(bar.tabs.count())] if bar is not None else None


def test_layouts_join_one_window_and_switch(group, layouts):
    a = group.open(layouts("Layout A"), QRect(120, 130, 800, 600))
    b = group.open(layouts("Layout B"))
    wa, wb = a.window(), b.window()
    assert not wa.isVisible() and wb.isVisible()                  # B tritt bei, A wird versteckt
    assert wb.geometry() == wa.geometry()                         # B liegt deckungsgleich
    assert tabs_of(wa) == tabs_of(wb) == ["Layout A", "Layout B"]
    assert wb.findChild(QToolBar, TOOLBAR_NAME) is not None
    group.select(0)
    settle()
    assert wa.isVisible() and not wb.isVisible()
    assert wa.findChild(layout_tab_bar.LayoutTabBar).tabs.currentIndex() == 0
    group.move(0, 1)                                               # Ziehen
    assert tabs_of(wb) == ["Layout B", "Layout A"]
    a.masterLayout().setName("Plan")                               # Umbenennen in der Layoutverwaltung
    settle()
    assert tabs_of(wa) == ["Layout B", "Plan"]


def test_close_tab_shows_neighbor_and_window_x_closes_all(group, layouts):
    a = group.open(layouts("A"))
    b = group.open(layouts("B"))
    c = group.open(layouts("C"))
    assert c.window().isVisible()
    group.close_tab(2)                                             # × am aktiven Reiter
    group.close_designer(c)
    assert b.window().isVisible() and not a.window().isVisible()
    assert group.names() == ["A", "B"]
    group.window_x(b.window())                                     # X des Fensters (spontanes Ereignis)
    b.window().close()
    group.close_designer(b)
    settle()
    assert not a.window().isVisible()                              # kein Nachfolger aufgeblitzt
    group.close_designer(a)
    assert group.members == [] and group.active is None


def test_detach_and_stop_restore_windows(group, layouts):
    first = QRect(150, 160, 640, 480)
    a = group.open(layouts("A"), first)
    b = group.open(layouts("B"))
    c = group.open(layouts("C"))
    group.detach(0)                                                # A (versteckt) wieder einzeln
    flush_deletes()
    assert a.window().isVisible() and a.window().geometry() == first
    assert a.window().findChild(QToolBar, TOOLBAR_NAME) is None
    assert group.names() == ["B", "C"]
    assert not b.window().isVisible() and c.window().isVisible()
    group.stop()                                                   # Entladen: B wieder sichtbar, Leisten weg
    flush_deletes()
    assert b.window().isVisible()
    for d in (a, b, c):
        assert d.window().findChild(QToolBar, TOOLBAR_NAME) is None


def test_setting_off_dissolves_and_on_adopts(group, layouts, fake_iface):
    a = group.open(layouts("A"))
    b = group.open(layouts("B"))
    group.set_enabled(False)
    flush_deletes()
    assert not group.user.layout_tabs()
    assert a.window().isVisible() and b.window().isVisible() and group.members == []
    c = group.open(layouts("C"))                                   # aus: kein Beitritt
    assert c.window().findChild(QToolBar, TOOLBAR_NAME) is None
    group.set_enabled(True)
    assert len(group.members) == 3
    assert sum(d.window().isVisible() for d in (a, b, c)) == 1


def test_menus(group, layouts):
    lay_a = layouts("A")
    layouts("B")
    a = group.open(lay_a)
    bar = a.window().findChild(layout_tab_bar.LayoutTabBar)
    menu = bar.layouts_menu()
    assert [(x.text(), x.isChecked()) for x in menu.actions()[3:5]] == [("A", True), ("B", False)]
    assert menu.actions()[2].isSeparator() and menu.actions()[1].menu() is not None
    every = menu.actions()[-1]
    assert menu.actions()[5].isSeparator() and every.objectName() == "ribbon_layout_tabs_open_all"
    assert every.isEnabled()                                       # B ist noch zu
    menu.deleteLater()
    menu = bar.build_menu(0)
    texts = [x.text() for x in menu.actions() if not x.isSeparator()]
    assert texts == ["Vom Fenster lösen", "Layout schließen", "Layouts als Reiter in einem Fenster"] or \
        texts == ["Detach from Window", "Close Layout", "Layouts as Tabs in One Window"]
    assert not menu.actions()[0].isEnabled()                       # ein Layout: nichts zu lösen
    menu.deleteLater()
    flush_deletes()


def test_open_all_opens_only_closed_layouts(group, layouts, fake_iface, monkeypatch):
    """„Alle Layouts öffnen“ öffnet nur, was noch in keinem Fenster ist; danach ist der Eintrag grau."""
    monkeypatch.setattr(fake_iface, "openLayoutDesigner", lambda lay: group.open(lay, wait=False), raising=False)
    lay_a = layouts("A")
    layouts("B")
    layouts("C")
    a = group.open(lay_a)
    assert [lay.name() for lay in group.closed_layouts()] == ["B", "C"]
    assert group.open_all() == 2
    settle()
    assert sorted(group.names()) == ["A", "B", "C"] and not group.closed_layouts()
    assert group.active.window is a.window() and a.window().isVisible()          # A bleibt vorn
    assert not any(m.window.isVisible() for m in group.members if m is not group.active)
    assert QApplication.overrideCursor() is None and not group._bulk
    menu = group.active.bar.layouts_menu()
    assert not menu.actions()[-1].isEnabled()
    assert group.open_all() == 0
    menu.deleteLater()
    flush_deletes()


def test_close_button_closes_its_layout(group, layouts):
    """Eigenes × je Reiter (gleich unter Qt5 und Qt6); auch nach dem Ziehen trifft es seinen Reiter."""
    a = group.open(layouts("A"))
    group.open(layouts("B"))
    bar = a.window().findChild(layout_tab_bar.LayoutTabBar)
    closed = []
    group.close_tab = closed.append
    assert not bar.tabs.tabsClosable()
    assert all(bar.close_button(i).objectName() == layout_tab_bar.CLOSE_NAME for i in range(2))
    bar.tabs.moveTab(0, 1)
    bar.close_button(1).click()
    assert closed == [1]


def test_programmatic_close_keeps_group(group, layouts):
    """Schließt QGIS den sichtbaren Designer selbst (Layout gelöscht), bleiben die übrigen offen."""
    a = group.open(layouts("A"))
    b = group.open(layouts("B"))
    b.window().close()                                             # nicht spontan: kein X
    group.close_designer(b)
    settle()
    assert a.window().isVisible() and group.names() == ["A"]


def test_qgis_showing_a_hidden_layout_switches(group, layouts):
    """Projekt › Layouts zeigt ein schon offenes, verstecktes Layout: es wird der sichtbare Reiter."""
    a = group.open(layouts("A"))
    b = group.open(layouts("B"))
    a.window().show()                                              # wie QGIS (ohne layoutDesignerOpened)
    settle()
    assert a.window().isVisible() and not b.window().isVisible()
    assert group.active.window is a.window()


def test_plugin_starts_and_unload_restores(fake_iface, settings, layouts):
    """Mit dem Plugin: Leisten in beiden Fenstern, Schalter im Menü ▾, Entladen zeigt alles wie vorher."""
    from qgis_ribbon.plugin import RibbonPlugin
    p = RibbonPlugin(fake_iface, settings=settings)
    p.initGui()
    settle()
    designers = []
    try:
        for name in ("A", "B"):
            d = FakeDesigner(master=layouts(name))
            d.window().setGeometry(QRect(100, 100, 700, 500))
            d.window().show()
            designers.append(d)
        breaks = [{tb.objectName(): d.window().toolBarBreak(tb) for tb in d.window().findChildren(QToolBar)}
                  for d in designers]
        for d in designers:
            fake_iface.designers_open.append(d)
            fake_iface.layoutDesignerOpened.emit(d)
            settle()
        assert p.layout_tabs.names() == ["A", "B"]
        assert all(d.window().findChild(QToolBar, TOOLBAR_NAME) is not None for d in designers)
        p._layout_tabs_toggled(False)                              # Schalter „Layout-Reiter“ aus
        flush_deletes()
        assert not p.user.layout_tabs() and all(d.window().isVisible() for d in designers)
        p._layout_tabs_toggled(True)
        assert sum(d.window().isVisible() for d in designers) == 1
    finally:
        p.unload()
        flush_deletes()
    for d, before in zip(designers, breaks):
        w = d.window()
        assert w.isVisible()
        assert w.findChild(QToolBar, TOOLBAR_NAME) is None
        assert {tb.objectName(): w.toolBarBreak(tb) for tb in w.findChildren(QToolBar)} == before
    for d in designers:
        fake_iface.designers_open.remove(d)
        d.window().deleteLater()
    flush_deletes()


def test_no_white_flash_when_opening_and_switching(group, layouts):
    """Neues Layout bis zum Beitritt unsichtbar; beim Umschalten gezeigt, aber erst nach dem Zeichnen sichtbar."""
    a = group.open(layouts("A"), wait=False)
    assert a.window().windowOpacity() == 0.0                         # gleich nach dem Öffnen
    settle()
    assert a.window().windowOpacity() == 1.0
    b = group.open(layouts("B"))
    assert b.window().isVisible() and b.window().windowOpacity() == 1.0 and not a.window().isVisible()
    group.select(0)
    assert a.window().isVisible() and a.window().windowOpacity() == 0.0   # gezeigt, noch unsichtbar
    assert b.window().isVisible()                                          # das vorige bleibt bis dahin
    settle()
    assert a.window().windowOpacity() == 1.0 and not b.window().isVisible()


def test_quick_switches_end_in_the_last(group, layouts):
    a = group.open(layouts("A"))
    b = group.open(layouts("B"))
    c = group.open(layouts("C"))
    group.select(0)
    group.select(1)
    settle()
    assert [d.window().isVisible() for d in (a, b, c)] == [False, True, False]
    assert all(d.window().windowOpacity() == 1.0 for d in (a, b, c))
    assert group.active.designer is b


def test_failed_switch_leaves_no_invisible_window(group, layouts, monkeypatch):
    a = group.open(layouts("A"))
    group.open(layouts("B"))

    def broken(win, target):
        target.show()
        raise RuntimeError("Fenster gelöscht")
    monkeypatch.setattr(LayoutTabController, "_take_over", staticmethod(broken))
    with pytest.raises(RuntimeError):
        group.select(0)
    settle()
    assert all(m.window.windowOpacity() == 1.0 for m in group.members)
    assert group.active.designer is a                              # das gezeigte Ziel ist das aktive
    assert [m.window.isVisible() for m in group.members] == [True, False]


def test_unload_right_after_switch_restores_windows(group, layouts):
    first = QRect(150, 160, 640, 480)
    a = group.open(layouts("A"), first)
    b = group.open(layouts("B"))
    group.select(0)                                                # Wechsel noch nicht abgeschlossen
    group.stop()
    settle()
    assert a.window().isVisible() and b.window().isVisible()       # alle einzeln wieder da
    assert b.window().geometry() == QRect(140, 100, 700, 500)      # B an seiner Lage vor dem Beitritt
    assert all(d.window().windowOpacity() == 1.0 for d in (a, b))


def test_unload_before_joining_shows_window(group, layouts):
    a = group.open(layouts("A"), wait=False)
    group.stop()
    settle()
    assert a.window().windowOpacity() == 1.0


def test_first_layout_gets_saved_geometry(group, layouts):
    """QGIS 3.44 setzt die gespeicherte Lage beim Öffnen nicht: das erste Layout bekommt sie."""
    probe = QWidget()
    probe.setGeometry(QRect(210, 220, 900, 640))
    FakeQgsSettings.saved = probe.saveGeometry()
    reference = QMainWindow()                                       # wie Qt die Lage herstellt (Qt5/Qt6)
    reference.setGeometry(QRect(1, 31, 300, 200))
    reference.show()
    reference.restoreGeometry(FakeQgsSettings.saved)
    a = group.open(layouts("A"), QRect(1, 31, 300, 200))
    assert a.window().geometry() == reference.geometry() != QRect(1, 31, 300, 200)
    reference.close()
    b = group.open(layouts("B"), QRect(5, 5, 300, 200))              # tritt bei: Lage des Verbunds
    assert b.window().geometry() == a.window().geometry()


def test_disabled_reveals_at_once(group, layouts, fake_iface):
    group.set_enabled(True)
    a = group.open(layouts("A"), wait=False)
    group.set_enabled(False)
    settle()
    assert a.window().windowOpacity() == 1.0 and group.members == []


def test_plus_creates_new_layouts(group, layouts, monkeypatch, tmp_path):
    """„+“: Neues Layout über die QGIS-Aktion des Layout-Fensters, Vorlagen wie im Ribbon."""
    from qgis.PyQt.QtWidgets import QAction
    from qgis_ribbon.features.layout_tabs import new_layout
    from qgis_ribbon.qgis_integration import layout_ops
    a = group.open(layouts("A"))
    window = a.window()
    triggered = []
    action = window.findChild(QAction, layout_ops.NEW_DESIGNER_ACTION)   # wie in QGIS vorhanden
    action.triggered.connect(lambda: triggered.append(True))
    template = str(tmp_path / "Karte A4.qpt")
    monkeypatch.setattr(new_layout, "template_files", lambda: [("Karte A4", template)])
    made = []
    monkeypatch.setattr(new_layout, "new_from_template", lambda iface, path: made.append(path))
    chosen = []
    monkeypatch.setattr(new_layout, "choose_template", lambda iface: chosen.append(iface))
    bar = window.findChild(layout_tab_bar.LayoutTabBar)
    menu = bar.layouts_menu()
    new, templates = menu.actions()[0], menu.actions()[1].menu()
    assert new.objectName() == "ribbon_layout_tabs_new"
    new.trigger()
    assert triggered == [True]
    entries = [x for x in templates.actions() if not x.isSeparator()]
    assert [x.text() for x in entries][0] == "Karte A4"
    entries[0].trigger()
    entries[-1].trigger()                                          # Vorlagendatei wählen …
    assert made == [template] and len(chosen) == 1
    menu.deleteLater()
    flush_deletes()


def test_new_layout_without_designer_action_uses_main_window(fake_iface, monkeypatch):
    from qgis.PyQt.QtWidgets import QAction
    from qgis_ribbon.qgis_integration import layout_ops
    triggered = []
    action = QAction("New Print Layout", fake_iface.mainWindow())
    action.setObjectName(layout_ops.NEW_LAYOUT_ACTION)
    action.triggered.connect(lambda: triggered.append(True))
    fake_iface.mainWindow().addAction(action)
    window = QWidget()
    try:
        layout_ops.new_layout_here(fake_iface, window)
        assert triggered == [True]
    finally:
        fake_iface.mainWindow().removeAction(action)
        action.deleteLater()
        window.deleteLater()


class _Screen(object):
    def __init__(self, rect):
        self.rect = rect

    def availableGeometry(self):  # noqa: N802 (Qt)
        return self.rect


def test_fit_into_moves_onto_the_screen_of_the_visible_window():
    """Bugliste Nr. 1: Lage auf dem anderen Bildschirm kommt mittig auf den Bildschirm des Quellfensters."""
    left = _Screen(QRect(-1920, 0, 1920, 1040))
    on_right = QRect(100, 100, 1200, 800)
    fitted = layout_tabs._fit_into(on_right, left)
    assert left.rect.contains(fitted) and fitted.size() == on_right.size()
    assert layout_tabs._fit_into(QRect(-1800, 50, 800, 600), left) == QRect(-1800, 50, 800, 600)
    big = layout_tabs._fit_into(QRect(0, 0, 3000, 2000), left)
    assert left.rect.contains(big)
    assert layout_tabs._fit_into(on_right, None) == on_right


def test_switch_keeps_maximized(group, layouts):
    """Maximiertes Fenster: das Ziel wird ebenfalls maximiert (über die normale Lage der Quelle)."""
    a = group.open(layouts("Layout A"), QRect(120, 130, 800, 600))
    a.window().showMaximized()
    settle()
    b = group.open(layouts("Layout B"))
    assert b.window().isMaximized()
    group.select(0)
    settle()
    assert a.window().isMaximized() and a.window().isVisible()
