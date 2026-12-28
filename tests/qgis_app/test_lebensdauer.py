"""Lebensdauer: zentrales Modul ``lifetime`` und Lecktest über wiederholten Aufbau und Abbau."""
import gc
import weakref

import pytest
from qgis.core import QgsApplication
from qgis.PyQt.QtCore import QEvent, QEventLoop, QObject, QTimer
from qgis.PyQt.QtWidgets import QAction, QMenu, QWidget

from qgis_ribbon.plugin import RibbonPlugin
from qgis_ribbon.kit import lifetime
from qgis_ribbon.kit import activation_guard

from test_plugin import snapshot, settle  # noqa: E402 (gleicher Ordner, ohne Paket)


@pytest.fixture(autouse=True)
def fresh():
    lifetime.reset()
    activation_guard.stop()
    QgsApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    yield
    lifetime.reset()
    activation_guard.stop()
    settle()


def in_loop(func, ms=200):
    loop = QEventLoop()
    QTimer.singleShot(0, func)
    QTimer.singleShot(ms, loop.quit)
    loop.exec()


def test_handle_returns_none_once_the_object_is_gone():
    owner = QObject()
    foreign = QAction("x", owner)
    handle = lifetime.Handle(foreign)
    assert handle.get() is foreign and handle
    from qgis.PyQt import sip
    sip.delete(owner)
    assert handle.get() is None and not handle
    assert lifetime.Handle(None).get() is None


def test_dispose_hides_at_once_and_deletes_when_quiet():
    widget = QWidget()
    widget.show()
    ref = weakref.ref(widget)
    lifetime.dispose(widget)
    assert not widget.isVisible()                       # Phase 1 sofort
    in_loop(lambda: None)
    settle()
    from qgis.PyQt import sip
    assert sip.isdeleted(widget)
    assert lifetime.pending() == 0 and ref() is not None   # Wrapper lebt, C++ ist weg


def test_dispose_waits_for_a_popup_and_deletes_after_it_closed():
    from qgis.PyQt import sip
    host = QWidget()
    host.show()
    menu = QMenu(host)
    menu.addAction("eintrag")
    victim = QWidget()
    victim.show()
    menu.popup(host.mapToGlobal(host.rect().center()))
    settle()
    assert not lifetime.quiet()
    lifetime.dispose(victim)
    in_loop(lambda: None, 150)
    assert not sip.isdeleted(victim) and not victim.isVisible() and lifetime.pending() == 1
    menu.close()
    in_loop(lambda: None, 300)
    settle()
    assert sip.isdeleted(victim) and lifetime.pending() == 0


def test_dispose_waits_for_the_activation_guard_and_flush_ends_everything():
    from qgis.PyQt import sip
    lifetime.set_busy_hook(activation_guard.busy, activation_guard.when_idle)
    victim = QWidget()
    other = QWidget()
    state = {}

    def during_click():
        activation_guard.anchor()
        state["quiet"] = lifetime.quiet()
        lifetime.dispose(victim)
        state["alive_inside"] = not sip.isdeleted(victim)
        lifetime.dispose(other)
        lifetime.flush()                                  # Entladen: ohne Warten zu Ende
        state["pending"] = lifetime.pending()

    in_loop(during_click, 400)
    settle()
    assert state == {"quiet": False, "alive_inside": True, "pending": 0}
    assert sip.isdeleted(victim) and sip.isdeleted(other)


def test_dispose_while_blocked_survives_dropping_the_last_reference():
    """Der Aufrufer lässt seinen Verweis sofort fallen (``self.toolbar = None``); gelöscht wird erst nach dem Popup."""
    from qgis.PyQt import sip
    host = QWidget()
    host.show()
    menu = QMenu(host)
    menu.addAction("eintrag")
    menu.popup(host.mapToGlobal(host.rect().center()))
    settle()
    widget = QWidget()
    button = QWidget(widget)
    lifetime.dispose(widget)
    del widget
    in_loop(lambda: None, 50)
    assert not sip.isdeleted(button)
    menu.close()
    in_loop(lambda: None, 150)
    settle()
    assert sip.isdeleted(button) and lifetime.pending() == 0


def test_dispose_inside_an_open_modal_dialog_deletes_without_waiting_for_it():
    from qgis.PyQt import sip
    from qgis.PyQt.QtWidgets import QDialog
    dialog = QDialog()
    inner = QWidget(dialog)
    detached = QWidget(dialog)          # wie die Felder des Editors: beim Abbau vom Dialog gelöst
    outside = QWidget()
    state = {}

    def while_open():
        state["inside"] = lifetime.quiet(inner)
        state["outside"] = lifetime.quiet(outside)
        lifetime.dispose(inner)
        lifetime.dispose(detached, detach=True)
        lifetime.dispose(outside)
        QTimer.singleShot(50, lambda: state.update(deleted=sip.isdeleted(inner) and sip.isdeleted(detached),
                                                   kept=not sip.isdeleted(outside)))
        QTimer.singleShot(80, dialog.accept)

    QTimer.singleShot(0, while_open)
    dialog.exec()
    in_loop(lambda: None, 100)
    settle()
    assert state == {"inside": True, "outside": False, "deleted": True, "kept": True}
    assert sip.isdeleted(outside) and lifetime.pending() == 0


def test_when_quiet_runs_once_and_never_inside_the_caller():
    calls = []
    lifetime.when_quiet(lambda: calls.append(1))
    assert calls == []
    in_loop(lambda: None, 100)
    assert calls == [1]


def test_repeated_build_and_unload_leaves_no_residue(fake_iface, settings):
    mw = fake_iface.mainWindow()
    before = snapshot(mw)
    refs = []
    for _ in range(20):
        plugin = RibbonPlugin(fake_iface, settings=settings)
        plugin.initGui()
        settle()
        refs += [weakref.ref(plugin), weakref.ref(plugin.widget), weakref.ref(plugin.toolbar),
                 weakref.ref(plugin.catalog), weakref.ref(plugin.resolver)]
        hub = plugin.hub
        plugin.unload()
        in_loop(lambda: None, 30)      # deleteLater arbeitet nur eine laufende Ereignisschleife ab
        settle()
        assert len(hub) == 0
        assert lifetime.pending() == 0
        del plugin
    gc.collect()
    settle()
    gc.collect()
    left = [r for r in refs if r() is not None]
    assert not left, "Python-Objekte des Plugins noch erreichbar: %s von %d" % (
        sorted({type(r()).__name__ for r in left}), len(refs))
    after = snapshot(mw)
    assert after["widgets"] == before["widgets"]
    assert after["actions"] == before["actions"] and after["toolbars"] == before["toolbars"]
    assert after["menus"] == before["menus"]
