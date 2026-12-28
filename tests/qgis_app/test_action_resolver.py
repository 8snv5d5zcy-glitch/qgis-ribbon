from qgis.PyQt.QtWidgets import QAction, QDockWidget

from qgis_ribbon.core.model import Command, Source
from qgis_ribbon.qgis_integration import custom_commands
from qgis_ribbon.qgis_integration.action_resolver import ActionResolver, clean_text, display_text


def cmd(cid, stype, kind="button", icon=None, **params):
    return Command(id=cid, label=cid, source=Source(stype, params), kind=kind, icon=icon)


def test_clean_text():
    assert clean_text("&Öffnen…") == "Öffnen"
    assert display_text("Neues Drucklayout… (&P)") == "Neues Drucklayout"
    assert clean_text("Export… (&P)") == "Export (P)"      # Teil gespeicherter Schlüssel, bleibt
    assert clean_text("Drag && Drop...") == "Drag & Drop"


def test_qgis_action_is_found_and_mirrored(fake_iface):
    r = ActionResolver(fake_iface)
    res = r.resolve(cmd("pan", "qgis_action", object_name="mActionPan"))
    assert res.available
    assert res.action is fake_iface.mainWindow().findChild(QAction, "mActionPan")
    assert res.qgis_text == "Karte verschieben"


def test_missing_action_is_unavailable_with_reason(fake_iface):
    res = ActionResolver(fake_iface).resolve(cmd("x", "qgis_action", object_name="mActionGibtEsNicht"))
    assert not res.available
    assert "mActionGibtEsNicht" in res.reason


def test_actions_that_crash_qgis_never_resolve(fake_iface):
    """Absturzkatalog A10: RemoveVertices bringt QGIS 4.2.3 bis 4.5 zum Absturz, auch wenn die Aktion da ist."""
    r = ActionResolver(fake_iface)
    for name in ("mActionRemoveVerticesFillingHole", "mActionRemoveVerticesWithoutFillingHole"):
        act = QAction("Stützpunkte entfernen", fake_iface.mainWindow())
        act.setObjectName(name)
        r.refresh()
        for kind, extra in (("qgis_action", {}), ("plugin_action", {"plugin": "x"})):
            res = r.resolve(cmd("rv_" + kind, kind, object_name=name, **extra))
            assert not res.available and res.action is None and name in res.reason
        act.deleteLater()


def test_action_added_later_is_found_after_refresh(fake_iface):
    r = ActionResolver(fake_iface)
    assert not r.resolve(cmd("late", "qgis_action", object_name="mActionLate")).available
    act = QAction("Spät", fake_iface.mainWindow())
    act.setObjectName("mActionLate")
    r.refresh()
    assert r.resolve(cmd("late", "qgis_action", object_name="mActionLate")).available


def test_plugin_action_dock_and_menu(fake_iface):
    r = ActionResolver(fake_iface)
    assert r.resolve(cmd("tb", "plugin_action", plugin="processing", object_name="toolboxAction")).available
    assert not r.resolve(cmd("no", "plugin_action", plugin="fehlt", object_name="nope")).available
    dock = r.resolve(cmd("layers", "dock", object_name="Layers"))
    assert dock.available and dock.action.isCheckable()
    dock_widget = fake_iface.mainWindow().findChild(QDockWidget, "Layers")
    dock_widget.hide()
    show = cmd("zeigen", "dock", object_name="Layers", modus="zeigen")
    assert r.resolve(show).action is None
    r.trigger(show)
    r.trigger(show)  # zweiter Klick schließt nicht
    assert not dock_widget.isHidden()
    menu = r.resolve(cmd("add", "qgis_menu", object_name="mAddLayerMenu"))
    assert menu.available and menu.menu.objectName() == "mAddLayerMenu"


def test_iface_method_chain_and_active_layer(fake_iface):
    r = ActionResolver(fake_iface)
    zoom = cmd("zoom", "iface_method", method="mapCanvas.zoomIn")
    assert r.resolve(zoom).available
    assert r.trigger(zoom)
    assert not r.resolve(cmd("bad", "iface_method", method="mapCanvas.gibtEsNicht")).available

    fields = cmd("felder", "iface_method", method="showLayerProperties",
                 args=["@aktiver_layer", "mOptsPage_SourceFields"])
    r.trigger(fields)
    assert fake_iface.calls == []  # kein aktiver Layer: nur Hinweis
    fake_iface.active_layer = "LAYER"
    r.trigger(fields)
    assert fake_iface.calls == [("showLayerProperties", "LAYER", "mOptsPage_SourceFields")]


def test_processing_algorithm(fake_iface):
    r = ActionResolver(fake_iface)
    res = r.resolve(cmd("puffer", "processing", algorithm="native:buffer"))
    assert res.available and res.qgis_text
    assert not r.resolve(cmd("x", "processing", algorithm="native:gibtesnicht")).available


def test_custom_commands(fake_iface):
    r = ActionResolver(fake_iface)
    missing = r.resolve(cmd("dom", "custom", id="ribbon.test_fehlt"))
    assert not missing.available and "folgt" in missing.reason
    control = r.resolve(cmd("reg", "custom", kind="control", id="ribbon.test_regler"))
    assert "Steuerelement" in control.reason

    calls = []
    custom_commands.register("ribbon.test_da", lambda env, command: lambda: calls.append(env.iface))
    try:
        c = cmd("da", "custom", id="ribbon.test_da")
        assert r.trigger(c)
        assert calls == [fake_iface]
    finally:
        custom_commands.unregister("ribbon.test_da")


def test_failing_command_reports_instead_of_raising(fake_iface):
    custom_commands.register("ribbon.test_kaputt", lambda env, command: lambda: 1 / 0)
    try:
        assert ActionResolver(fake_iface).trigger(cmd("k", "custom", id="ribbon.test_kaputt")) is False
    finally:
        custom_commands.unregister("ribbon.test_kaputt")


def test_theme_icon_from_definition(fake_iface):
    res = ActionResolver(fake_iface).resolve(
        cmd("zoom", "iface_method", icon="/mActionZoomIn.svg", method="mapCanvas.zoomIn"))
    assert not res.icon.isNull()


def test_deleted_panel_is_found_again_without_message(fake_iface):
    """Befehl „Panel zeigen“, das gemerkte Panel ist gelöscht: neu suchen, keine Meldung."""
    from qgis.PyQt import sip
    from qgis.PyQt.QtCore import Qt
    r = ActionResolver(fake_iface)
    mw = fake_iface.mainWindow()
    command = cmd("panel", "dock", object_name="Layers", modus="zeigen")
    assert r.resolve(command).available
    sip.delete(mw.findChild(QDockWidget, "Layers"))
    fresh = QDockWidget("Layer", mw)
    fresh.setObjectName("Layers")
    mw.addDockWidget(Qt.DockWidgetArea.LeftDockWidgetArea, fresh)
    fresh.hide()
    pushed = []
    fake_iface.messageBar().widgetAdded.connect(lambda *_a: pushed.append(1))
    assert r.trigger(command)
    assert fresh.isVisible() and not pushed


def test_nested_lookups_scan_the_window_once(fake_iface, monkeypatch):
    """Fehlende Aktionen und Menüs durchsuchen das Fenster nicht je Name, sondern zusammen einmal je ``refresh``."""
    from qgis.PyQt.QtWidgets import QMenu, QWidget
    r = ActionResolver(fake_iface)
    mw = fake_iface.mainWindow()
    holder = QWidget(mw)
    nested = QAction("Tief", holder)
    nested.setObjectName("mActionTief")
    hidden = QMenu(holder)
    hidden.setObjectName("mMenuTief")
    scans = []
    original = ActionResolver._scan
    monkeypatch.setattr(ActionResolver, "_scan", staticmethod(lambda w: scans.append(w) or original(w)))
    for i in range(5):
        assert not r.resolve(cmd("f%d" % i, "qgis_action", object_name="mActionFehlt%d" % i)).available
        assert not r.resolve(cmd("m%d" % i, "qgis_menu", object_name="mMenuFehlt%d" % i)).available
    assert r.resolve(cmd("tief", "qgis_action", object_name="mActionTief")).action is nested
    assert r.resolve(cmd("menu", "qgis_menu", object_name="mMenuTief")).menu is hidden
    assert scans == [mw]
    # Nach ``refresh`` gilt ein neuer Stand: später entstandene Aktionen werden gefunden
    late = QAction("Später", holder)
    late.setObjectName("mActionFehlt0")
    r.refresh()
    assert r.resolve(cmd("f0", "qgis_action", object_name="mActionFehlt0")).action is late
    assert scans == [mw, mw]
    holder.deleteLater()


def test_deleted_nested_action_is_searched_again(fake_iface):
    from qgis.PyQt import sip
    from qgis.PyQt.QtWidgets import QWidget
    r = ActionResolver(fake_iface)
    holder = QWidget(fake_iface.mainWindow())
    old = QAction("Alt", holder)
    old.setObjectName("mActionErsetzt")
    command = cmd("ersetzt", "qgis_action", object_name="mActionErsetzt")
    assert r.resolve(command).action is old
    sip.delete(old)
    new = QAction("Neu", holder)
    new.setObjectName("mActionErsetzt")
    assert r.resolve(command).action is new
    holder.deleteLater()


def test_toolbar_action_wins_over_same_name_elsewhere(fake_iface):
    """Wie bisher: Werkzeugleisten zuerst, dann der Rest des Fensters."""
    from qgis.PyQt.QtWidgets import QToolBar, QWidget
    mw = fake_iface.mainWindow()
    other = QWidget(mw)
    elsewhere = QAction("Anderswo", QWidget(other))
    elsewhere.setObjectName("mActionDoppelt")
    bar = QToolBar(mw)
    in_bar = QAction("Leiste", QWidget(bar))
    in_bar.setObjectName("mActionDoppelt")
    assert ActionResolver(fake_iface).resolve(cmd("d", "qgis_action", object_name="mActionDoppelt")).action is in_bar
    other.deleteLater()
    bar.deleteLater()


def test_duplicate_nested_names_decide_like_find_child(fake_iface):
    from qgis.PyQt.QtWidgets import QWidget
    mw = fake_iface.mainWindow()
    deep = QWidget(QWidget(mw))
    QAction("Tief", deep).setObjectName("mActionZweimal")
    near = QWidget(mw)
    QAction("Nah", near).setObjectName("mActionZweimal")
    res = ActionResolver(fake_iface).resolve(cmd("z", "qgis_action", object_name="mActionZweimal"))
    assert res.action is mw.findChild(QAction, "mActionZweimal")
    deep.parent().deleteLater()
    near.deleteLater()


def test_menu_moved_out_of_the_window_is_searched_again(fake_iface):
    from qgis.PyQt.QtWidgets import QMenu, QWidget
    r = ActionResolver(fake_iface)
    holder = QWidget(fake_iface.mainWindow())
    moved = QMenu(holder)
    moved.setObjectName("mMenuVerschoben")
    command = cmd("v", "qgis_menu", object_name="mMenuVerschoben")
    assert r.resolve(command).menu is moved
    r.forget(["v"])
    outside = QWidget()
    moved.setParent(outside)
    again = QMenu(holder)
    again.setObjectName("mMenuVerschoben")
    assert r.resolve(command).menu is again
    holder.deleteLater()
    outside.deleteLater()


def test_menu_added_after_the_scan_at_the_window_is_found(fake_iface):
    """``menuBar().addMenu(menu)`` hängt das Menü nicht um: direkte Kinder des Fensters gelten sofort."""
    from qgis.PyQt.QtWidgets import QMenu
    r = ActionResolver(fake_iface)
    mw = fake_iface.mainWindow()
    command = cmd("spaet", "qgis_menu", object_name="mMenuSpaet")
    assert not r.resolve(command).available
    menu = QMenu("Spät", mw)
    menu.setObjectName("mMenuSpaet")
    mw.menuBar().addMenu(menu)
    assert r.resolve(command).menu is menu
    mw.menuBar().removeAction(menu.menuAction())
    menu.deleteLater()
