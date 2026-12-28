"""Projektansicht: Schalter vor den Reitern, Vollfläche, Zuletzt-Liste, Befehle, Entladen."""
import time

import pytest
from qgis.core import QgsApplication, QgsProject
from qgis.PyQt.QtCore import QEvent, QSettings, Qt
from qgis.PyQt.QtWidgets import QApplication, QCheckBox, QFrame, QListWidget, QToolButton

from qgis_ribbon.core.backstage import RecentEntry
from qgis_ribbon.plugin import RibbonPlugin
from qgis_ribbon.qgis_integration import recent_projects
from qgis_ribbon.kit.i18n import tr
from qgis_ribbon.ui.backstage_page import ROLE_DATE, ROLE_MISSING, ROLE_PATH, ROLE_PINNED, ProjectSwitch

from test_plugin import settle, snapshot  # noqa: E402 (gleicher Ordner, ohne Paket)


def flush_deletes():
    QgsApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    settle()


@pytest.fixture
def plugin(fake_iface, settings):
    fake_iface.mainWindow().resize(1400, 900)
    fake_iface.mainWindow().show()
    p = RibbonPlugin(fake_iface, settings=settings)
    p.initGui()
    settle()
    yield p
    p.unload()
    settle()


ENTRIES = [RecentEntry("C:/Daten/wald.qgz", "Waldkarte"), RecentEntry("C:/Daten/stadt.qgz", "Stadt", pinned=True)]


def panel(p):
    return p.backstage.panel


def test_switch_stands_left_of_the_tabs(plugin):
    sw = plugin.widget.project_switch
    assert isinstance(sw, ProjectSwitch) and sw.text() in ("Project", "Projekt")
    left = sw.mapTo(plugin.widget, sw.rect().topLeft()).x()
    tabs = plugin.widget.tabbar.mapTo(plugin.widget, plugin.widget.tabbar.rect().topLeft()).x()
    assert left < tabs
    assert sw.height() == plugin.widget.tabbar.HEIGHT
    assert not sw.isChecked() and panel(plugin).isHidden()


def test_click_opens_and_closes_below_the_header(plugin, monkeypatch):
    monkeypatch.setattr(recent_projects, "read", lambda settings=None: list(ENTRIES))
    mw = plugin.iface.mainWindow()
    plugin.widget.project_switch.click()
    settle()
    p = panel(plugin)
    assert p.isVisible() and plugin.widget.project_switch.isChecked() and plugin.backstage.is_open
    top = plugin.widget.header.mapTo(mw, plugin.widget.header.rect().bottomLeft()).y()
    assert p.geometry().top() == top and p.geometry().width() == mw.width()
    plugin.widget.project_switch.click()          # zweiter Klick schließt
    settle()
    assert p.isHidden() and not plugin.widget.project_switch.isChecked()


def test_escape_and_back_button_and_tab_click_close(plugin, monkeypatch):
    monkeypatch.setattr(recent_projects, "read", lambda settings=None: [])
    ctl = plugin.backstage
    for how in ("escape", "back", "tab"):
        ctl.open()
        assert ctl.is_open
        if how == "escape":
            ctl.panel.shortcut.activated.emit()
        elif how == "back":
            ctl.panel.back.click()
        else:
            plugin.widget.tabbar.tabBarClicked.emit(0)
        assert not ctl.is_open and ctl.panel.isHidden(), how
    assert plugin.widget.tabbar.currentIndex() == 0   # der Reiter blieb, wie er war


def test_panel_follows_main_window_size(plugin, monkeypatch):
    monkeypatch.setattr(recent_projects, "read", lambda settings=None: [])
    plugin.backstage.open()
    mw = plugin.iface.mainWindow()
    mw.resize(1200, 800)
    settle()
    assert panel(plugin).geometry().width() == 1200


def test_recent_list_sorted_pinned_first_and_filtered(plugin, monkeypatch):
    monkeypatch.setattr(recent_projects, "read", lambda settings=None: list(ENTRIES))
    plugin.backstage.open()
    page = panel(plugin).current_page()
    lst = page.recent
    assert [lst.item(i).data(Qt.ItemDataRole.UserRole) for i in range(lst.count())] == \
        ["C:/Daten/stadt.qgz", "C:/Daten/wald.qgz"]
    page.search.setText("wald")
    assert lst.count() == 1 and page.empty.isHidden()
    page.search.setText("xyz")
    assert lst.count() == 0 and not page.empty.isHidden()


def test_empty_list_shows_hint(plugin, monkeypatch):
    monkeypatch.setattr(recent_projects, "read", lambda settings=None: [])
    plugin.backstage.open()
    page = panel(plugin).current_page()
    assert page.recent.isHidden() and not page.empty.isHidden()


def test_opening_a_recent_project_closes_and_opens_it(plugin, monkeypatch, fake_iface):
    QgsProject.instance().setDirty(False)
    opened = []
    fake_iface.addProject = lambda path: opened.append(path) or True
    monkeypatch.setattr(recent_projects, "read", lambda settings=None: list(ENTRIES))
    plugin.backstage.open()
    lst = panel(plugin).current_page().recent
    lst.itemActivated.emit(lst.item(1))
    assert not plugin.backstage.is_open and opened == []     # erst nach dem Schließen, nicht sofort
    settle()
    assert opened == ["C:/Daten/wald.qgz"]


def test_unsaved_changes_are_asked_before_opening(fake_iface):
    opened, asked = [], []
    fake_iface.addProject = lambda path: opened.append(path) or True
    fake_iface.newProject = lambda prompt: asked.append(prompt) or False   # Abbruch im Dialog
    project = QgsProject.instance()
    project.setDirty(True)
    try:
        assert recent_projects.open_project(fake_iface, "C:/x.qgz") is False
        assert asked == [True] and opened == []
        fake_iface.newProject = lambda prompt: asked.append(prompt) or True   # gespeichert oder verworfen
        assert recent_projects.open_project(fake_iface, "C:/x.qgz") is True
        assert opened == ["C:/x.qgz"]
        project.setDirty(False)
        asked.clear()
        recent_projects.open_project(fake_iface, "C:/y.qgz")
        assert asked == []                    # sauberes Projekt: keine Nachfrage
    finally:
        project.setDirty(False)


def test_tab_stays_inside_the_panel(plugin, monkeypatch):
    monkeypatch.setattr(recent_projects, "read", lambda settings=None: list(ENTRIES))
    plugin.backstage.open()
    p = panel(plugin)
    if QApplication.focusWidget() is None or not p.isAncestorOf(QApplication.focusWidget()):
        pytest.skip("Fenster nicht aktiv (kein Fokus ohne Anzeige)")
    for forward in (True, False) * 8:
        p.focusNextPrevChild(forward)
        assert p.isAncestorOf(QApplication.focusWidget())


def test_focus_returns_after_closing(plugin, monkeypatch):
    monkeypatch.setattr(recent_projects, "read", lambda settings=None: [])
    target = plugin.widget.guide_button   # nicht das Suchfeld: sein Fokus startet einen Timer
    target.setFocus()
    if QApplication.focusWidget() is not target:
        pytest.skip("Fenster nicht aktiv (kein Fokus ohne Anzeige)")
    plugin.backstage.open()
    plugin.backstage.close()
    assert QApplication.focusWidget() is target


def test_action_runs_command_after_closing(plugin, monkeypatch):
    monkeypatch.setattr(recent_projects, "read", lambda settings=None: [])
    seen = []
    monkeypatch.setattr(plugin.resolver, "trigger", lambda cmd: seen.append(cmd.label))
    plugin.backstage.open()
    page = panel(plugin).current_page()
    assert len(page.actions) == 3
    page.actions[0].click()
    assert not plugin.backstage.is_open and seen == []
    settle()
    assert seen == [page.actions[0].text()]


def test_read_recent_projects_from_settings(tmp_path):
    ini = QSettings(str(tmp_path / "r.ini"), QSettings.Format.IniFormat)
    ini.setValue("UI/recentProjects/2/path", "C:\\Daten\\b.qgz")
    ini.setValue("UI/recentProjects/2/title", "")
    ini.setValue("UI/recentProjects/10/path", "C:/Daten/c.qgz")
    ini.setValue("UI/recentProjects/10/pin", "true")
    ini.setValue("UI/recentProjects/1/path", "C:/Daten/a.qgz")
    ini.setValue("UI/recentProjects/1/title", "Projekt A")
    ini.setValue("UI/recentProjects/3/title", "ohne Pfad")
    got = recent_projects.read(ini)
    assert [e.path for e in got] == ["C:/Daten/a.qgz", "C:/Daten/b.qgz", "C:/Daten/c.qgz"]
    assert got[0].name == "Projekt A" and got[1].name == "b" and got[2].pinned and not got[0].pinned
    assert recent_projects.read(QSettings(str(tmp_path / "leer.ini"), QSettings.Format.IniFormat)) == []


def test_rebuild_and_classic_keep_one_panel_and_remove_it(plugin):
    mw = plugin.iface.mainWindow()
    plugin._rebuild()
    settle()
    flush_deletes()
    assert len(mw.findChildren(QFrame, "ribbon_backstage")) == 1
    plugin.set_classic(True)
    settle()
    flush_deletes()
    assert plugin.backstage is None and not mw.findChildren(QFrame, "ribbon_backstage")
    plugin.set_classic(False)
    settle()
    assert plugin.backstage is not None


def test_unload_restores_main_window(fake_iface, settings, monkeypatch):
    monkeypatch.setattr(recent_projects, "read", lambda settings=None: list(ENTRIES))
    mw = fake_iface.mainWindow()
    settle()
    before = snapshot(mw)
    p = RibbonPlugin(fake_iface, settings=settings)
    p.initGui()
    settle()
    p.backstage.open()
    settle()
    p.unload()
    settle()
    flush_deletes()
    assert not mw.findChildren(QFrame, "ribbon_backstage")
    assert not mw.findChildren(QToolButton, "ribbon_project_switch")
    assert not mw.findChildren(QListWidget, "backstage_recent")
    assert len(p.hub) == 0
    after = snapshot(mw)
    for key in before:
        assert after[key] == before[key], key


def wait_until(condition, seconds=5.0):
    end = time.time() + seconds
    while time.time() < end:
        settle()
        if condition():
            return True
        time.sleep(0.02)
    return condition()


def test_pin_and_remove_change_the_list_and_the_settings(plugin, monkeypatch):
    monkeypatch.setattr(recent_projects, "read", lambda settings=None: list(ENTRIES))
    calls = []
    monkeypatch.setattr(recent_projects, "set_pinned", lambda path, pinned, settings=None: calls.append(("pin", path, pinned)))
    monkeypatch.setattr(recent_projects, "remove", lambda path, settings=None: calls.append(("remove", path)))
    plugin.backstage.open()
    page = panel(plugin).current_page()
    page.toggle_pin("C:/Daten/wald.qgz")
    assert calls == [("pin", "C:/Daten/wald.qgz", True)]
    assert page.recent.item(0).data(ROLE_PINNED) and page.recent.item(1).data(ROLE_PINNED)
    page.toggle_pin("C:/Daten/stadt.qgz")        # angeheftet -> gelöst
    assert calls[-1] == ("pin", "C:/Daten/stadt.qgz", False)
    page.recent.setCurrentRow(0)
    page.remove_current()
    assert calls[-1][0] == "remove" and page.recent.count() == 1


def test_settings_pin_and_remove_roundtrip(tmp_path):
    ini = QSettings(str(tmp_path / "r.ini"), QSettings.Format.IniFormat)
    ini.setValue("UI/recentProjects/1/path", "C:/Daten/a.qgz")
    ini.setValue("UI/recentProjects/1/previewImage", "None")
    ini.setValue("UI/recentProjects/2/path", "C:/Daten/b.qgz")
    assert recent_projects.set_pinned("C:\\Daten\\b.qgz", True, ini) is True
    assert recent_projects.set_pinned("C:/Daten/fehlt.qgz", True, ini) is False
    got = recent_projects.read(ini)
    assert [(e.path, e.pinned, e.preview) for e in got] == [("C:/Daten/a.qgz", False, ""), ("C:/Daten/b.qgz", True, "")]
    assert recent_projects.remove("C:/Daten/a.qgz", ini) is True
    assert [e.path for e in recent_projects.read(ini)] == ["C:/Daten/b.qgz"]
    assert recent_projects.remove("C:/Daten/a.qgz", ini) is False


def test_missing_file_is_marked_and_can_be_removed(plugin, monkeypatch, tmp_path):
    here = tmp_path / "da.qgz"
    here.write_text("x")
    gone = str(tmp_path / "weg.qgz").replace("\\", "/")
    entries = [RecentEntry(gone, "Weg"), RecentEntry(str(here).replace("\\", "/"), "Da")]
    monkeypatch.setattr(recent_projects, "read", lambda settings=None: list(entries))
    removed, opened = [], []
    monkeypatch.setattr(recent_projects, "remove", lambda path, settings=None: removed.append(path))
    monkeypatch.setattr(recent_projects, "open_project", lambda iface, path: opened.append(path))
    plugin.backstage.open()
    page = panel(plugin).current_page()
    assert wait_until(lambda: all(page.recent.item(i).data(ROLE_MISSING) is not None for i in range(2)))
    rows = {page.recent.item(i).data(ROLE_PATH): page.recent.item(i) for i in range(2)}
    assert rows[gone].data(ROLE_MISSING) is True and rows[gone].data(ROLE_DATE) == ""
    present = rows[str(here).replace("\\", "/")]
    assert present.data(ROLE_MISSING) is False and present.data(ROLE_DATE) == tr("Today")
    page.recent.itemActivated.emit(rows[gone])
    assert page.note.isVisible() and opened == []
    page.note_remove.click()
    assert removed == [gone] and page.recent.count() == 1 and not page.note.isVisible()


def test_delete_key_removes_the_current_entry(plugin, monkeypatch):
    monkeypatch.setattr(recent_projects, "read", lambda settings=None: list(ENTRIES))
    removed = []
    monkeypatch.setattr(recent_projects, "remove", lambda path, settings=None: removed.append(path))
    plugin.backstage.open()
    page = panel(plugin).current_page()
    page.recent.setCurrentRow(1)
    page.remove_current()
    assert removed == ["C:/Daten/wald.qgz"]


def test_templates_page_lists_and_opens_a_template(plugin, monkeypatch, tmp_path):
    (tmp_path / "Wald_Karte.qgz").write_text("x")
    (tmp_path / "alt.qgs").write_text("x")
    (tmp_path / "notiz.txt").write_text("x")
    monkeypatch.setattr(recent_projects, "templates_dir", lambda: str(tmp_path))
    monkeypatch.setattr(recent_projects, "read", lambda settings=None: [])
    opened = []
    monkeypatch.setattr(recent_projects, "open_template", lambda iface, path: opened.append(path))
    plugin.backstage.open("vorlagen")
    page = panel(plugin).current_page()
    assert page.list.count() == 2 and page.empty.isHidden()
    assert [page.list.item(i).text() or page.list.item(i).data(Qt.ItemDataRole.UserRole + 1) for i in range(2)]         == ["alt", "Wald Karte"]
    page.list.itemActivated.emit(page.list.item(1))
    assert not plugin.backstage.is_open and opened == []
    settle()
    assert opened and opened[0].endswith("Wald_Karte.qgz")


def test_templates_page_empty_shows_folder_and_hint(plugin, monkeypatch, tmp_path):
    monkeypatch.setattr(recent_projects, "templates_dir", lambda: str(tmp_path / "gibt_es_nicht"))
    plugin.backstage.open("vorlagen")
    page = panel(plugin).current_page()
    assert page.list.isHidden() and not page.empty.isHidden() and "gibt_es_nicht" in page.where.text()


def test_open_template_reads_it_without_a_file_name(fake_iface, tmp_path):
    project = QgsProject.instance()
    template = str(tmp_path / "vorlage.qgz")
    project.setTitle("Aus Vorlage")
    assert project.write(template)
    asked = []
    fake_iface.newProject = lambda prompt: asked.append(prompt) or True
    try:
        assert recent_projects.open_template(fake_iface, template) is True
        assert asked == [True] and project.fileName() == "" and project.isDirty()
        fake_iface.newProject = lambda prompt: False          # Abbruch bei ungespeicherten Änderungen
        assert recent_projects.open_template(fake_iface, template) is False
    finally:
        project.clear()
        project.setDirty(False)


def test_all_pages_open_and_have_content(plugin, monkeypatch):
    monkeypatch.setattr(recent_projects, "read", lambda settings=None: [])
    ids = [p.id for p in plugin.base.backstage.pages]
    assert ids == ["start", "vorlagen", "speichern", "eigenschaften", "ausgabe", "einstellungen", "info"]
    assert panel(plugin).pages_list.count() == len(ids)
    for page_id in ids:
        plugin.backstage.open(page_id)
        page = panel(plugin).current_page()
        assert page is not None and page.isVisible(), page_id
        plugin.backstage.close()


def test_sidebar_click_switches_pages(plugin, monkeypatch):
    monkeypatch.setattr(recent_projects, "read", lambda settings=None: [])
    plugin.backstage.open()
    lst = panel(plugin).pages_list
    lst.setCurrentRow(2)
    assert panel(plugin).state.current == "speichern" and panel(plugin).current_page().isVisible()


def test_save_and_properties_pages_show_the_project(plugin, monkeypatch):
    from qgis_ribbon.qgis_integration import project_info
    monkeypatch.setattr(recent_projects, "read", lambda settings=None: [])
    monkeypatch.setattr(project_info, "summary", lambda project=None: {
        "title": "Mein Projekt", "path": "C:\\Daten\\p.qgz", "crs": "EPSG:25832", "crs_name": "ETRS89 / UTM 32N",
        "layers": 3, "dirty": True, "modified": "2026-11-20 08:15"})
    plugin.backstage.open("speichern")
    values = panel(plugin).current_page().values
    assert values["path"].text() == "C:/Daten/p.qgz" and values["modified"].text() == "2026-11-20 08:15"
    assert values["dirty"].text() == tr("Yes")
    plugin.backstage.open("eigenschaften")
    values = panel(plugin).current_page().values
    assert values["title"].text() == "Mein Projekt" and values["layers"].text() == "3"
    assert values["crs"].text().startswith("EPSG:25832")


def test_unsaved_project_shows_a_hint(plugin, monkeypatch):
    monkeypatch.setattr(recent_projects, "read", lambda settings=None: [])
    QgsProject.instance().setFileName("")
    plugin.backstage.open("speichern")
    assert panel(plugin).current_page().values["path"].text() == tr("Not saved yet")


def test_output_page_runs_its_commands_after_closing(plugin, monkeypatch):
    monkeypatch.setattr(recent_projects, "read", lambda settings=None: [])
    seen = []
    monkeypatch.setattr(plugin.resolver, "trigger", lambda cmd: seen.append(cmd.id))
    plugin.backstage.open("ausgabe")
    page = panel(plugin).current_page()
    assert len(page.actions) >= 3
    page.actions[0].click()
    assert not plugin.backstage.is_open and seen == []
    settle()
    assert len(seen) == 1


def test_settings_and_info_pages_call_the_ribbon_functions(plugin, monkeypatch):
    monkeypatch.setattr(recent_projects, "read", lambda settings=None: [])
    seen = []
    monkeypatch.setattr(plugin.widget, "open_settings", lambda page=None: seen.append("settings"))
    monkeypatch.setattr(plugin.widget, "open_customize_dialog", lambda *a: seen.append("customize"))
    monkeypatch.setattr(plugin.widget, "open_help", lambda topic: seen.append("help:%s" % topic))
    for page_id, ident in (("einstellungen", "ribbon_settings"), ("einstellungen", "ribbon_customize"),
                           ("info", "ribbon_help")):
        plugin.backstage.open(page_id)
        panel(plugin).current_page().builtins[ident].click()
        assert not plugin.backstage.is_open
        settle()
    assert seen == ["settings", "customize", "help:index"]
    plugin.backstage.open("info")
    assert panel(plugin).current_page().values["version"].text() not in ("", "-")


def start_plugin(fake_iface, settings, monkeypatch):
    from qgis_ribbon import plugin as plugin_module
    monkeypatch.setattr(plugin_module, "START_VIEW_DELAY_MS", 0)
    monkeypatch.setattr(recent_projects, "read", lambda settings=None: [])
    mw = fake_iface.mainWindow()
    mw.resize(1400, 900)
    mw.hide()
    p = RibbonPlugin(fake_iface, settings=settings)
    p.initGui()
    mw.show()
    return p


def test_start_view_opens_after_startup_without_a_project(fake_iface, settings, monkeypatch):
    QgsProject.instance().clear()
    QgsProject.instance().setDirty(False)
    p = start_plugin(fake_iface, settings, monkeypatch)
    try:
        fake_iface.initializationCompleted.emit()
        settle()
        assert p.backstage.is_open and p.backstage.panel.state.current == "start"
    finally:
        p.unload()
        settle()


def test_start_view_survives_a_rebuild(fake_iface, settings, monkeypatch):
    """Bugliste 14: Ein Neuaufbau nach dem Start (z. B. spät geladenes Plugin) schloss die Projektansicht."""
    QgsProject.instance().clear()
    QgsProject.instance().setDirty(False)
    p = start_plugin(fake_iface, settings, monkeypatch)
    try:
        fake_iface.initializationCompleted.emit()
        settle()
        assert p.backstage.is_open
        p.request_rebuild()
        settle()
        assert p.backstage.is_open and p.backstage.panel.state.current == "start"
        assert p.widget.project_switch.isChecked()
    finally:
        p.unload()
        settle()


def test_layer_styling_closed_at_startup(fake_iface, settings, monkeypatch):
    """Bugliste Nr. 5: Layer-Gestaltung aus der letzten Sitzung beim QGIS-Start schließen."""
    from qgis.PyQt.QtWidgets import QDockWidget
    QgsProject.instance().clear()
    QgsProject.instance().setDirty(False)
    p = start_plugin(fake_iface, settings, monkeypatch)
    dock = QDockWidget(fake_iface.mainWindow())
    dock.setObjectName("LayerStyling")
    dock.show()
    try:
        fake_iface.initializationCompleted.emit()
        settle()
        assert dock.isHidden()
    finally:
        p.unload()
        dock.setParent(None)
        dock.deleteLater()
        settle()


def test_start_view_stays_closed_when_switched_off_or_project_loaded(fake_iface, settings, monkeypatch):
    from qgis_ribbon.qgis_integration.user_settings import UserSettings
    UserSettings(settings).set_backstage_start(False)
    p = start_plugin(fake_iface, settings, monkeypatch)
    try:
        fake_iface.initializationCompleted.emit()
        settle()
        assert not p.backstage.is_open
    finally:
        p.unload()
        settle()
    UserSettings(settings).set_backstage_start(True)
    project = QgsProject.instance()
    project.setFileName("C:/Daten/schon_da.qgz")
    try:
        p = start_plugin(fake_iface, settings, monkeypatch)
        fake_iface.initializationCompleted.emit()
        settle()
        assert not p.backstage.is_open
        p.unload()
        settle()
    finally:
        project.setFileName("")
        project.setDirty(False)


def test_start_view_not_opened_when_plugin_loaded_later(fake_iface, settings, monkeypatch):
    """Nachträglich geladen (Fenster schon sichtbar): kein Aufspringen der Projektansicht."""
    from qgis_ribbon import plugin as plugin_module
    monkeypatch.setattr(plugin_module, "START_VIEW_DELAY_MS", 0)
    monkeypatch.setattr(recent_projects, "read", lambda settings=None: [])
    fake_iface.mainWindow().show()
    p = RibbonPlugin(fake_iface, settings=settings)
    p.initGui()
    settle()
    try:
        assert p.backstage is not None and not p.backstage.is_open
    finally:
        p.unload()
        settle()


def test_start_setting_checkbox_in_settings_dialog(plugin):
    dlg = plugin.widget.settings_dialog()
    try:
        box = dlg.findChild(QCheckBox, "ribbon_backstage_start")
        assert box is not None and box.isChecked() and box.isEnabled()
        box.setChecked(False)
        dlg.accept()
        assert plugin.user.backstage_start() is False
    finally:
        dlg.deleteLater()


def test_pin_and_remove_survive_qgis_rewriting_its_list(tmp_path):
    """QGIS löscht beim Öffnen oder Speichern die ganze Gruppe und schreibt sie aus dem Speicher neu."""
    ini = QSettings(str(tmp_path / "r.ini"), QSettings.Format.IniFormat)
    for i, name in enumerate(("a", "b", "c"), 1):
        ini.setValue("UI/recentProjects/%d/path" % i, "C:/Daten/%s.qgz" % name)
    recent_projects.set_pinned("C:/Daten/c.qgz", True, ini)
    recent_projects.remove("C:/Daten/a.qgz", ini)
    ini.remove("UI/recentProjects")                       # QGIS schreibt neu, ohne pin und mit allen Einträgen
    for i, name in enumerate(("a", "b", "c", "d"), 1):
        ini.setValue("UI/recentProjects/%d/path" % i, "C:/Daten/%s.qgz" % name)
    got = recent_projects.read(ini)
    assert [(e.path, e.pinned) for e in got] == [("C:/Daten/b.qgz", False), ("C:/Daten/c.qgz", True),
                                                 ("C:/Daten/d.qgz", False)]
    recent_projects.set_pinned("C:/Daten/c.qgz", False, ini)
    assert not any(e.pinned for e in recent_projects.read(ini))
    recent_projects.unhide("C:/Daten/a.qgz", ini)
    assert "C:/Daten/a.qgz" in [e.path for e in recent_projects.read(ini)]


def test_broken_template_keeps_the_user_informed(fake_iface, tmp_path):
    bad = tmp_path / "kaputt.qgz"
    bad.write_text("kein Projekt")
    messages = []
    fake_iface.newProject = lambda prompt: True
    bar = fake_iface.messageBar()
    monkey = bar.pushMessage
    bar.pushMessage = lambda *args, **kwargs: messages.append(args)
    try:
        assert recent_projects.open_template(fake_iface, str(bad)) is False
    finally:
        bar.pushMessage = monkey
        QgsProject.instance().clear()
        QgsProject.instance().setDirty(False)
    assert messages and str(bad) in messages[0][1]


def test_opening_a_page_loads_it_once(plugin, monkeypatch):
    calls = []
    monkeypatch.setattr(recent_projects, "read", lambda settings=None: calls.append(1) or [])
    plugin.backstage.open("start")
    assert len(calls) == 1
    plugin.backstage.close()
    calls.clear()
    plugin.backstage.open("vorlagen")
    assert len(calls) == 1


def test_project_tab_can_be_switched_off(fake_iface, settings):
    """Einstellung „Reiter Projekt zeigen“: aus = kein Schalter, keine Ansicht; an = beides wieder da."""
    fake_iface.mainWindow().resize(1400, 900)
    fake_iface.mainWindow().show()
    p = RibbonPlugin(fake_iface, settings=settings)
    p.initGui()
    settle()
    assert p.widget.project_switch is not None and p.backstage is not None
    dlg = p.widget.settings_dialog("general")
    page = dlg.page("general")
    assert page.project_tab.isChecked() and page.start_view.isEnabled()
    page.project_tab.setChecked(False)
    assert not page.start_view.isEnabled()
    assert page.apply()
    dlg.reject()
    dlg.deleteLater()
    time.sleep(0.05)
    settle()
    settle()
    assert not p.user.project_view()
    assert p.widget.project_switch is None and p.backstage is None
    assert not fake_iface.mainWindow().findChildren(QToolButton, "ribbon_project_switch")
    p.user.set_project_view(True)
    p.request_rebuild()
    settle()
    settle()
    assert p.widget.project_switch is not None and p.backstage is not None
    p.unload()
    settle()
