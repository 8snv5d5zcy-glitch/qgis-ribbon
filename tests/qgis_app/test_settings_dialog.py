"""Ribbon-Einstellungen (ein Dialog mit Seiten) und die aufgeräumten Menüs."""
import pytest
from qgis.core import QgsApplication, QgsProject
from qgis.PyQt.QtWidgets import QAction, QMenu

from qgis_ribbon.plugin import RibbonPlugin
from qgis_ribbon.qgis_integration import layout_output
from qgis_ribbon.ui import guide, settings_dialog
from qgis_ribbon.kit import theme
from qgis_ribbon.ui.qt_compat import APP_FILTER


def settle():
    for _ in range(3):
        QgsApplication.processEvents()


@pytest.fixture
def plugin(fake_iface, settings):
    mw = fake_iface.mainWindow()
    mw.resize(1600, 900)
    mw.show()
    settle()
    p = RibbonPlugin(fake_iface, settings=settings)
    p.initGui()
    settle()
    yield p
    p.unload()
    settle()
    theme._set_current(theme.themes().tokens("hell"), {"mode": "auto", "whole": False, "icons": True})


def texts(menu):
    return [a.text() for a in menu.actions() if not a.isSeparator()]


def test_pages_in_order_and_open_on_request(plugin):
    dlg = plugin.widget.settings_dialog("table")
    ids = [s.id for s in dlg.specs]
    assert ids == ["general", "design", "keyboard", "table", "map_tabs", "layout"]
    assert dlg.current() == "table"
    titles = [dlg.list.item(i).text() for i in range(dlg.list.count())]
    assert titles == ["Allgemein", "Darstellung", "Tastatur", "Attributtabelle", "Kartenreiter", "Layout-Fenster"]
    assert dlg.windowTitle() == "Ribbon-Einstellungen"
    assert all(dlg.is_available(i) for i in ("general", "design", "table", "layout"))
    assert dlg.is_available("map_tabs") == plugin.widget.map_tabs_available   # Attrappe: ohne Kartenmitte
    assert dlg.is_available("keyboard")          # Kürzeltabelle auch ohne KeyTips
    dlg.reject()
    dlg.deleteLater()


def test_context_menu_quick_menu_and_search(plugin):
    w = plugin.widget
    menu = w.context_menu(None)
    assert texts(menu) == ["Ribbon minimieren", "Ribbon anpassen …", "Anordnungen", "Einstellungen …", guide.MENU_TEXT]
    menu.deleteLater()
    w.quick.menu.aboutToShow.emit()
    entries = texts(w.quick.menu)
    assert entries[-2:] == ["Ribbon minimieren", "Einstellungen …"]
    assert not [t for t in entries if "Kürzel" in t or "Darstellung" in t or "Klassisch" in t]
    functions = w.function_menu()
    sub = functions.findChild(QMenu, "ribbon_settings_pages_menu")
    assert texts(sub) == ["Allgemein", "Darstellung", "Tastatur", "Attributtabelle", "Kartenreiter",
                          "Layout-Fenster"]
    functions.deleteLater()


def test_map_tab_and_layout_pages_apply_on_ok_only(plugin):
    user = plugin.user
    project = QgsProject.instance()
    plugin.widget.map_tabs_available = True                         # Attrappe hat keine Kartenmitte
    assert plugin.widget.layout_tabs_available
    dlg = plugin.widget.settings_dialog("map_tabs")
    page = dlg.page("map_tabs")
    page.filter.setChecked(True)
    page.auto_save.setChecked(True)
    layout = dlg.page("layout")
    assert layout.ask.isChecked() == layout_output.asks_before_overwrite(project)
    layout.ask.setChecked(False)
    layout.tabs.setChecked(False)
    assert not user.map_tabs_filter()                               # erst bei OK
    dlg.accept()
    try:
        assert user.map_tabs_filter() and user.map_tabs_auto_save()
        assert not layout_output.asks_before_overwrite(project)
        assert not user.layout_tabs()
    finally:
        layout_output.set_asks_before_overwrite(project, True)
        user.set_map_tabs_filter(False)
        user.set_map_tabs_auto_save(False)
        plugin.widget.layoutTabsToggled.emit(True)
    dlg.deleteLater()
    dlg = plugin.widget.settings_dialog("map_tabs")
    dlg.page("map_tabs").filter.setChecked(True)
    dlg.reject()                                                    # Abbrechen: nichts gespeichert
    assert not user.map_tabs_filter()
    dlg.deleteLater()


def test_table_page_saves_and_notifies(plugin):
    seen = []
    plugin.widget.tableNavChanged.connect(lambda: seen.append(1))
    dlg = plugin.widget.settings_dialog("table")
    nav = dlg.page("table").nav
    nav.margin.setValue(nav.margin.value() + 5)
    margin = nav.margin.value()
    dlg.accept()
    assert plugin.user.table_nav()["margin"] == margin and seen == [1]
    dlg.deleteLater()


def test_classic_button_leaves_the_dialog_first(plugin):
    """Der Knopf schließt nur den Dialog; umgeschaltet wird danach in ``open_settings``."""
    dlg = plugin.widget.settings_dialog("general")
    dlg.page("general").classic.click()
    assert dlg.classic_requested and dlg.result() == dlg.DialogCode.Accepted
    assert not plugin.user.classic()
    dlg.deleteLater()


def test_plain_ribbon_greys_out_pages_without_plugin(fake_iface, settings):
    from tests.qgis_app.test_bedienung import DEFINITION  # noqa: F401  (gleiche Testdefinition)
    from qgis_ribbon.core import config_loader
    from qgis_ribbon.kit.signals import SignalHub
    from qgis_ribbon.qgis_integration.action_resolver import ActionResolver
    from qgis_ribbon.qgis_integration.user_settings import UserSettings
    from qgis_ribbon.ui.ribbon_widget import RibbonWidget
    import copy
    w = RibbonWidget(config_loader.parse(copy.deepcopy(DEFINITION)), ActionResolver(fake_iface), SignalHub(),
                     fake_iface.mainWindow(), user=UserSettings(settings))
    try:
        dlg = w.settings_dialog("map_tabs")
        assert not dlg.is_available("map_tabs") and not dlg.is_available("table")
        assert dlg.current() == "general"                           # ausgegraute Seite nicht gewählt
        assert not dlg.page("general").designer.isEnabled()
        assert not dlg.page("layout").tabs.isEnabled() and dlg.page("layout").ask.isEnabled()
        dlg.reject()
        dlg.deleteLater()
    finally:
        w.close()
        w.deleteLater()
        settle()


def test_registered_page_is_listed(plugin):
    class Extra(settings_dialog.QWidget):
        applied = []

        def apply(self):
            Extra.applied.append(1)
            return True
    settings_dialog.register("extra", "Extra", lambda rw, parent: Extra(parent))
    try:
        dlg = plugin.widget.settings_dialog("extra")
        assert dlg.current() == "extra"
        dlg.accept()
        assert Extra.applied == [1]
        dlg.deleteLater()
    finally:
        settings_dialog.PAGES[:] = [p for p in settings_dialog.PAGES if p.id != "extra"]


def test_classic_waits_for_valid_keytips(plugin):
    """Kürzel-Konflikt: OK gesperrt, Klassisch schließt nicht und schaltet auch beim Abbrechen nicht um."""
    from qgis_ribbon.core import keytips
    if not APP_FILTER:
        pytest.skip("ohne KeyTips")
    dlg = plugin.widget.settings_dialog("general")
    page = dlg.page("keyboard").keytips
    page.set_override(keytips.tab_key("karte"), "M")
    page.set_override(keytips.tab_key("ansicht"), "M")
    assert dlg.problems() and not dlg.ok_button().isEnabled()
    dlg.page("general").classic.click()
    assert not dlg.classic_requested and dlg.result() != dlg.DialogCode.Accepted
    dlg.reject()
    assert not dlg.classic_requested
    dlg.deleteLater()


def test_dialog_follows_appearance_preview(plugin):
    dlg = plugin.widget.settings_dialog("design")
    before = dlg.styleSheet()
    page = dlg.page("design")
    page.mode.setCurrentIndex(page.mode.findData("dunkel"))
    assert dlg.styleSheet() != before
    dlg.reject()
    assert dlg.styleSheet() == before
    dlg.deleteLater()


def test_settings_action_objects(plugin):
    menu = plugin.widget.context_menu(None)
    assert menu.findChild(QAction, "ribbon_settings") is not None
    menu.deleteLater()
