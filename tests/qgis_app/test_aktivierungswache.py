"""Wache gegen den Neuaufbau während einer Auslösung aus dem Ribbon.

Anlass: Absturz 2026-12-15 (Windows, QGIS 3.44) in ``QMenu::actionGeometry`` aus ``QMenu::mouseReleaseEvent``:
Ein Neuaufbau lief in einer verschachtelten Ereignisschleife des ausgelösten Befehls und löschte Knopf und Menü
unter dem laufenden ``mouseReleaseEvent``.
"""
import pytest
from qgis.core import QgsApplication
from qgis.PyQt.QtCore import QEvent, QEventLoop, QObject, Qt, QTimer
from qgis.PyQt.QtGui import QKeyEvent
from qgis.PyQt.QtTest import QTest
from qgis.PyQt.QtWidgets import QAction, QApplication, QMenu, QToolButton, QWidget

from qgis_ribbon.plugin import RibbonPlugin
from qgis_ribbon.kit import activation_guard, theme


def settle():
    for _ in range(3):
        QgsApplication.processEvents()
    QgsApplication.sendPostedEvents(None, 0)
    QgsApplication.processEvents()


def in_event_loop(func, ms=300):
    """``func`` in einer laufenden Ereignisschleife ausführen (wie in QGIS): Nur dort löscht Qt ``deleteLater``
    nach Ebenen; ``processEvents`` ohne Schleife tut es gar nicht."""
    loop = QEventLoop()
    QTimer.singleShot(0, func)
    QTimer.singleShot(ms, loop.quit)
    loop.exec()


@pytest.fixture(autouse=True)
def fresh_guard():
    activation_guard.stop()
    # Liegengebliebenes deleteLater früherer Tests (außerhalb einer Schleife gerufen) jetzt erledigen: Sonst
    # arbeitet die Schleife des Tests es ab und die Anker dieses Tests blieben bis zum nächsten Durchlauf liegen
    QgsApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    yield
    activation_guard.stop()
    settle()


def test_busy_until_the_click_is_unwound_even_with_nested_event_loops():
    host = QWidget()
    btn = QToolButton(host)
    host.show()
    activation_guard.watch_buttons(host)
    seen = []
    called = []

    def command():
        seen.append(activation_guard.busy())
        QTimer.singleShot(0, lambda: seen.append(activation_guard.busy()))
        activation_guard.when_idle(lambda: called.append(True))
        for _ in range(3):
            QgsApplication.processEvents()      # wie viele QGIS-Befehle: verschachtelte Schleife
        seen.append(activation_guard.busy())

    after = []
    btn.clicked.connect(command)

    def click():
        QTest.mouseClick(btn, Qt.MouseButton.LeftButton)
        after.append((activation_guard.busy(), list(called)))   # gleich nach dem Klick: Anker noch da

    in_event_loop(click)
    assert seen == [True, True, True]
    assert after == [(True, [])]
    assert not activation_guard.busy()
    assert called == [True]
    host.close()
    host.deleteLater()


def test_when_idle_without_anchor_runs_after_the_event_loop():
    called = []
    activation_guard.when_idle(lambda: called.append(1))
    assert called == []
    in_event_loop(lambda: None, 50)
    assert called == [1]


class Probe(QObject):
    """Filter, der vor dem der Wache installiert ist und deshalb nach ihm läuft (wie der Handler des Menüs)."""

    def __init__(self):
        QObject.__init__(self)
        self.busy = []

    def eventFilter(self, obj, event):  # noqa: N802 (Qt)
        if event.type() == QEvent.Type.KeyPress:
            QgsApplication.processEvents()
            self.busy.append(activation_guard.busy())
        return False


def test_menu_opened_with_popup_anchors_release_and_keys_and_stop_removes_filters():
    menu = QMenu()
    sub = menu.addMenu("Unter")
    probe, sub_probe = Probe(), Probe()
    menu.installEventFilter(probe)
    sub.installEventFilter(sub_probe)
    activation_guard.watch_menu(menu)

    def keys():
        for target in (menu, sub):
            QApplication.sendEvent(target, QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_Return,
                                                     Qt.KeyboardModifier.NoModifier))

    in_event_loop(keys, 100)
    assert probe.busy == [True] and sub_probe.busy == [True]
    assert not activation_guard.busy()
    activation_guard.stop()
    QApplication.sendEvent(menu, QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_Return, Qt.KeyboardModifier.NoModifier))
    assert probe.busy == [True, False]
    menu.deleteLater()


@pytest.fixture
def plugin(fake_iface, settings):
    p = RibbonPlugin(fake_iface, settings=settings)
    p.initGui()
    settle()
    yield p
    p.unload()
    settle()
    theme._set_current(theme.themes().tokens("hell"), {"mode": "auto", "whole": False})


def _button(plugin):
    page = plugin.widget.page(plugin.widget.current_tab())
    return next(b for b in page.findChildren(QToolButton) if b.isVisibleTo(page) and b.isEnabled())


def test_rebuild_requested_inside_a_ribbon_command_waits_until_the_click_is_done(plugin):
    widget = plugin.widget
    plugin.iface.mainWindow().show()
    btn = _button(plugin)
    during = []

    def command():
        plugin.request_rebuild()            # z. B. ein Plugin meldet neue Aktionen, während der Befehl läuft
        for _ in range(3):
            QgsApplication.processEvents()
        during.append((plugin.widget is widget, activation_guard.busy()))

    btn.clicked.connect(command)
    in_event_loop(lambda: QTest.mouseClick(btn, Qt.MouseButton.LeftButton), 500)
    assert during == [(True, True)]          # kein Abbau unter dem laufenden Klick
    assert plugin.widget is not None and plugin.widget is not widget   # danach neu aufgebaut


def test_rebuild_from_a_menu_entry_does_not_delete_the_open_menu(plugin, fake_iface):
    """Nachstellung des Absturzes: Knopf mit Menü (``exec``), Eintrag ruft einen Neuaufbau und eine verschachtelte
    Schleife auf. Ohne Wache löscht der Neuaufbau Knopf und Menü unter ``QMenu::mouseReleaseEvent``
    (unter Linux ``malloc_consolidate``/Abbruch, unter Windows Zugriffsverletzung)."""
    fake_iface.mainWindow().show()
    rw = plugin.widget
    btn = tab = None
    for tab in rw.tab_ids():
        page = rw.ensure_built(rw._index[tab])
        btn = next((b for b in page.findChildren(QToolButton) if b.isEnabled() and b.menu() is not None
                    and b.popupMode() == QToolButton.ToolButtonPopupMode.InstantPopup), None)
        if btn is not None:
            break
    assert btn is not None
    rw.select_tab(tab)
    act = QAction("Probe", btn.menu())
    btn.menu().addAction(act)
    during = []

    def command():
        widget = plugin.widget
        plugin.request_rebuild()
        for _ in range(5):
            QgsApplication.processEvents()
        during.append((plugin.widget is widget, activation_guard.busy()))

    act.triggered.connect(command)

    def pick():
        menu = QApplication.activePopupWidget()
        if menu is None:
            QTimer.singleShot(20, pick)
            return
        QTest.mouseClick(menu, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
                         menu.actionGeometry(act).center())

    QTimer.singleShot(50, pick)
    in_event_loop(lambda: QTest.mousePress(btn, Qt.MouseButton.LeftButton), 1500)
    assert during == [(True, True)]
    assert plugin.widget is not None and plugin.widget is not rw


def test_unload_stops_the_guard(plugin):
    plugin.unload()
    settle()
    assert activation_guard._state["guard"] is None
    plugin.initGui()       # für den Abbau der Fixture
    settle()
