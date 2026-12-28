"""Seite Tastatur: Kürzel live aus der Kürzelverwaltung von QGIS, Konflikte, KeyTips-Schalter.

Die Tests nutzen eine eigene Kürzelverwaltung unter einem Testschlüssel: Die von QGIS schreibt in das
echte QGIS-Profil.
"""
import pytest
from qgis.core import QgsApplication, QgsSettings
from qgis.gui import QgsShortcutsManager
from qgis.PyQt.QtCore import QObject
from qgis.PyQt.QtWidgets import QAction

from qgis_ribbon.core import shortcut_table as st
from qgis_ribbon.qgis_integration import shortcut_xml
from qgis_ribbon.plugin import RibbonPlugin
from qgis_ribbon.qgis_integration import shortcut_source
from qgis_ribbon.qgis_integration.user_settings import KEY_KEYTIPS_ON
from qgis_ribbon.kit import theme
from qgis_ribbon.ui.qt_compat import APP_FILTER

ROOT = "qgis_ribbon_test/shortcuts/"


def settle():
    for _ in range(3):
        QgsApplication.processEvents()


@pytest.fixture
def manager(monkeypatch):
    QgsSettings().remove("qgis_ribbon_test")
    owner = QObject()
    mgr = QgsShortcutsManager(owner, ROOT)
    monkeypatch.setattr(shortcut_source, "main_manager", lambda: mgr)
    yield mgr
    QgsSettings().remove("qgis_ribbon_test")
    owner.deleteLater()


@pytest.fixture
def plugin(fake_iface, settings, manager):
    p = RibbonPlugin(fake_iface, settings=settings)
    p.initGui()
    settle()
    yield p
    p.unload()
    settle()
    theme._set_current(theme.themes().tokens("hell"), {"mode": "auto", "whole": False})


def page_of(plugin):
    dlg = plugin.widget.settings_dialog("keyboard")
    return dlg, dlg.page("keyboard")


def test_table_reads_qgis_shortcuts_with_place_and_origin(plugin, fake_iface, manager):
    mw = fake_iface.mainWindow()
    save = mw.findChild(QAction, "mActionSaveProject")
    manager.registerAction(save, "Ctrl+S")
    plugin_act = QAction("Messen", mw)
    plugin_act.setObjectName("vermessung_messen")
    manager.registerAction(plugin_act, "Ctrl+M")
    dlg, page = page_of(plugin)
    entries = {e.key: e for e in page.table.entries}
    e = entries[manager.objectSettingKey(save)]
    assert (e.label, e.sequence, e.default, e.origin) == ("Speichern", "Ctrl+S", "Ctrl+S", st.ORIGIN_QGIS)
    assert e.place and e.command_id == "projekt_speichern"
    m = entries[manager.objectSettingKey(plugin_act)]
    assert m.origin in (st.ORIGIN_PLUGIN, st.ORIGIN_QGIS) and m.place == ""
    # Suche nach dem Kürzel, Auswahl „im Ribbon“
    page.table.search.setText("ctrl+s")
    # QGIS 4.2 meldet selbst ein weiteres Ctrl+S an („Run Script“, Tests-Workflow 16.12.): Speichern muss dabei sein
    assert "Speichern" in [page.table.tree.topLevelItem(i).text(0)
                           for i in range(page.table.tree.topLevelItemCount())]
    page.table.search.clear()
    page.table.show_box.setCurrentIndex(page.table.show_box.findData(st.SHOW_RIBBON))
    shown = [page.table.tree.topLevelItem(i).text(0) for i in range(page.table.tree.topLevelItemCount())]
    assert "Speichern" in shown and "Messen" not in shown
    dlg.reject()
    dlg.deleteLater()
    manager.unregisterAction(save)
    manager.unregisterAction(plugin_act)


def test_twice_used_shortcut_is_red_and_counted(plugin, fake_iface, manager):
    mw = fake_iface.mainWindow()
    a, b = QAction("Eins", mw), QAction("Zwei", mw)
    a.setObjectName("test_eins")
    b.setObjectName("test_zwei")
    manager.registerAction(a, "Ctrl+Alt+J")
    manager.registerAction(b, "Ctrl+Alt+J")
    dlg, page = page_of(plugin)
    key_a = manager.objectSettingKey(a)
    assert page.table.found[key_a] == [(manager.objectSettingKey(b), st.HARD)]
    page.table.show_box.setCurrentIndex(page.table.show_box.findData(st.SHOW_CONFLICTS))
    assert page.table.tree.topLevelItemCount() == 2
    item = page.table._items[key_a]
    assert item.foreground(1).color().red() == 220
    assert "Zwei" in item.toolTip(1)
    assert "2 " in page.table.status.text()
    dlg.reject()
    dlg.deleteLater()
    manager.unregisterAction(a)
    manager.unregisterAction(b)


def test_georef_shortcuts_conflict_only_in_context(plugin, fake_iface, manager):
    """P des Georeferenzierens gegen ein immer aktives P: gelber Kontextkonflikt, nur im Reiter Georeferenzieren."""
    mw = fake_iface.mainWindow()
    # Die Georef-Kürzel hängen am echten Manager; hier am Testmanager nachbilden
    p_act = plugin.shortcuts.actions["georef_passpunkt"]
    manager.registerAction(p_act, "P")
    other = QAction("Pinsel", mw)
    other.setObjectName("test_pinsel")
    manager.registerAction(other, "P")
    dlg, page = page_of(plugin)
    key = manager.objectSettingKey(p_act)
    assert [e.key for e in page.georef_table.entries if e.sequence] == [key]   # dazu belegbare ohne Kürzel
    assert page.georef_table.found[key] == [(manager.objectSettingKey(other), st.CONTEXT)]
    assert key not in {e.key for e in page.table.entries}
    dlg.reject()
    dlg.deleteLater()
    manager.unregisterAction(p_act)
    manager.unregisterAction(other)


def test_layout_tab_explains_when_no_layout_is_open(plugin):
    dlg, page = page_of(plugin)
    assert page.layout_table.entries == []
    assert "layout" in page.layout_table.status.text().lower()
    dlg.reject()
    dlg.deleteLater()


def test_keytips_switch_installs_and_removes_keytips(plugin, settings):
    if not APP_FILTER:
        pytest.skip("ohne KeyTips")
    assert plugin.keytips is not None
    dlg, page = page_of(plugin)
    assert page.keytips_on.isChecked() and not page.keytips.isVisible()
    page.keytips_button.setChecked(True)
    assert not page.keytips.isHidden()
    page.keytips_on.setChecked(False)
    dlg.accept()
    settle()
    assert plugin.keytips is None and settings.value(KEY_KEYTIPS_ON) == "false"
    dlg.deleteLater()
    dlg, page = page_of(plugin)
    assert not page.keytips_on.isChecked()
    page.keytips_on.setChecked(True)
    dlg.accept()
    settle()
    assert plugin.keytips is not None and settings.value(KEY_KEYTIPS_ON) is None
    dlg.deleteLater()


def test_keytips_off_survives_rebuild(plugin, settings):
    if not APP_FILTER:
        pytest.skip("ohne KeyTips")
    plugin.keytips_toggled(False)
    plugin.request_rebuild()
    settle()
    assert plugin.widget is not None and plugin.keytips is None


# -- Bearbeiten ----------------------------------------------------------------------

def two_actions(fake_iface, manager):
    mw = fake_iface.mainWindow()
    a, b = QAction("Eins", mw), QAction("Zwei", mw)
    a.setObjectName("test_eins")
    b.setObjectName("test_zwei")
    manager.registerAction(a, "Ctrl+Alt+J")
    manager.registerAction(b, "")
    return a, b


def test_change_is_written_to_qgis_only_with_ok(plugin, fake_iface, manager):
    a, b = two_actions(fake_iface, manager)
    key_b = manager.objectSettingKey(b)
    dlg, page = page_of(plugin)
    assert page.table.set_sequence(key_b, "ctrl+alt+k")
    assert page.pending[st.WINDOW_MAIN] == {key_b: "Ctrl+Alt+K"}
    assert b.shortcut().isEmpty()                              # noch nicht in QGIS
    assert page.table._items[key_b].text(1) and page.table._items[key_b].font(1).bold()
    dlg.reject()
    dlg.deleteLater()
    assert b.shortcut().isEmpty() and QgsSettings().value(key_b) is None
    dlg, page = page_of(plugin)
    assert page.table.set_sequence(key_b, "ctrl+alt+k")
    dlg.accept()
    settle()
    assert b.shortcut().toString() == "Ctrl+Alt+K"
    assert QgsSettings().value(key_b) == "Ctrl+Alt+K"          # gespeichert wie vom QGIS-Dialog
    dlg.deleteLater()
    manager.unregisterAction(a)
    manager.unregisterAction(b)


def test_taken_shortcut_asks_and_moves(plugin, fake_iface, manager, monkeypatch):
    from qgis_ribbon.ui import shortcut_table as ui_table
    a, b = two_actions(fake_iface, manager)
    key_a, key_b = manager.objectSettingKey(a), manager.objectSettingKey(b)
    questions = []
    monkeypatch.setattr(ui_table, "ask", lambda _p, _t, text: questions.append(text) or False)
    dlg, page = page_of(plugin)
    assert not page.table.set_sequence(key_b, "Ctrl+Alt+J")
    assert questions and "Eins" in questions[0] and page.pending[st.WINDOW_MAIN] == {}
    monkeypatch.setattr(ui_table, "ask", lambda *_a: True)
    assert page.table.set_sequence(key_b, "Ctrl+Alt+J")
    assert page.pending[st.WINDOW_MAIN] == {key_a: "", key_b: "Ctrl+Alt+J"}
    assert key_a not in page.table.found
    dlg.accept()
    settle()
    assert a.shortcut().isEmpty() and b.shortcut().toString() == "Ctrl+Alt+J"
    dlg.deleteLater()
    # Standard: zurück auf das Kürzel, das QGIS vorgibt
    dlg, page = page_of(plugin)
    page.table.show_box.setCurrentIndex(page.table.show_box.findData(st.SHOW_ALL))
    page.table.tree.setCurrentItem(page.table._items[key_a])
    assert page.table.default_button.isEnabled()
    page.table.default_button.click()
    # Standard kollidiert mit „Zwei“: Rückfrage (hier ja), dort entfernt
    assert page.pending[st.WINDOW_MAIN] == {key_a: "Ctrl+Alt+J", key_b: ""}
    assert key_a not in page.table.found
    dlg.reject()
    dlg.deleteLater()
    manager.unregisterAction(a)
    manager.unregisterAction(b)


def test_reserved_key_is_refused_and_capture_dialog_names_the_clash(plugin, fake_iface, manager, monkeypatch):
    from qgis.PyQt.QtGui import QKeySequence
    from qgis_ribbon.ui import shortcut_table as ui_table
    a, b = two_actions(fake_iface, manager)
    key_b = manager.objectSettingKey(b)
    warned = []
    monkeypatch.setattr(ui_table, "warn", lambda _p, _t, text: warned.append(text))
    dlg, page = page_of(plugin)
    assert not page.table.set_sequence(key_b, "Alt+F4") and warned
    capture = ui_table.KeyCaptureDialog(page.table.entry(key_b), page.table.all_entries, page)
    capture.edit.setKeySequence(QKeySequence("Ctrl+Alt+J"))
    assert "Eins" in capture.hint.text() and capture.sequence() == "Ctrl+Alt+J"
    capture.edit.setKeySequence(QKeySequence("Q"))
    assert capture.hint.text()                                  # Einzeltaste: Hinweis
    capture.deleteLater()
    dlg.reject()
    dlg.deleteLater()
    manager.unregisterAction(a)
    manager.unregisterAction(b)


def test_georef_change_shows_in_general_tab(plugin, fake_iface, manager, monkeypatch):
    from qgis_ribbon.ui import shortcut_table as ui_table
    monkeypatch.setattr(ui_table, "ask", lambda *_a: True)
    mw = fake_iface.mainWindow()
    p_act = plugin.shortcuts.actions["georef_passpunkt"]
    manager.registerAction(p_act, "P")
    other = QAction("Pinsel", mw)
    other.setObjectName("test_pinsel")
    manager.registerAction(other, "Ctrl+Alt+P")
    dlg, page = page_of(plugin)
    key_p, key_o = manager.objectSettingKey(p_act), manager.objectSettingKey(other)
    assert page.georef_table.set_sequence(key_p, "Ctrl+Alt+P")    # gleicher Kontext? nein: Kontextkonflikt
    assert page.pending[st.WINDOW_MAIN] == {key_p: "Ctrl+Alt+P"}  # Kontextkonflikt fragt nicht
    assert page.table.found[key_o] == [(key_p, st.CONTEXT)]       # Allgemein zeigt ihn gelb
    dlg.reject()
    dlg.deleteLater()
    manager.unregisterAction(p_act)
    manager.unregisterAction(other)


# -- Stellvertreter für Ribbon-Befehle ohne Aktion -----------------------------------------------

@pytest.fixture
def stand_in_plugin(fake_iface, settings, manager, monkeypatch):
    import types
    from qgis_ribbon.qgis_integration import command_shortcuts
    monkeypatch.setattr(command_shortcuts, "QgsGui", types.SimpleNamespace(shortcutsManager=lambda: manager))
    p = RibbonPlugin(fake_iface, settings=settings)
    p.initGui()
    settle()
    yield p
    p.unload()
    settle()
    theme._set_current(theme.themes().tokens("hell"), {"mode": "auto", "whole": False})


def test_ribbon_command_without_action_gets_a_shortcut(stand_in_plugin, manager):
    plugin = stand_in_plugin
    dlg, page = page_of(plugin)
    new = [e for e in page.table.entries if e.origin == st.ORIGIN_RIBBON and not e.sequence and e.place
           and manager.objectForSettingKey(e.key) is None]
    assert new, "keine belegbaren Ribbon-Befehle ohne Aktion"
    entry = new[0]
    assert entry.key == shortcut_source.new_key(manager, entry.command_id)
    assert page.table.set_sequence(entry.key, "Ctrl+Alt+Y")
    dlg.accept()
    settle()
    dlg.deleteLater()
    assert plugin.user.shortcut_commands() == [entry.command_id]
    settle()                                                       # Neuaufbau nach OK
    act = plugin.shortcuts.actions.get(entry.command_id)
    assert act is not None and act.shortcut().toString() == "Ctrl+Alt+Y"
    cmd = plugin.ribbon.commands.get(entry.command_id) or plugin.base.commands[entry.command_id]
    assert plugin.resolver.resolve(cmd).shortcut                   # Tooltip nennt das Kürzel
    # Entfernen: Stellvertreter fällt beim nächsten Aufbau weg
    dlg, page = page_of(plugin)
    assert page.table.set_sequence(entry.key, "")
    dlg.accept()
    settle()
    dlg.deleteLater()
    settle()
    assert plugin.user.shortcut_commands() == []
    assert entry.command_id not in plugin.shortcuts.actions


def test_xml_export_and_import_round_trip(plugin, fake_iface, manager, monkeypatch, tmp_path):
    from qgis_ribbon.ui import shortcut_io
    a, b = two_actions(fake_iface, manager)
    key_b = manager.objectSettingKey(b)
    manager.setObjectKeySequence(b, "Ctrl+Alt+K")
    dlg, page = page_of(plugin)
    path = str(tmp_path / "kuerzel.xml")
    assert page.export_shortcuts(page.table, True, path=path) == path
    text = open(path, encoding="utf-8").read()
    assert text.startswith("<!DOCTYPE") or "<qgsshortcuts" in text
    assert "test_zwei" in text and "test_eins" not in text      # nur geänderte
    dlg.reject()
    dlg.deleteLater()
    # Zurücksetzen, dann einlesen: Rückfrage zeigt die Änderung, OK schreibt
    manager.setObjectKeySequence(b, "")
    asked = []
    monkeypatch.setattr(shortcut_io, "ask", lambda _p, _t, text: asked.append(text) or True)
    dlg, page = page_of(plugin)
    assert page.import_shortcuts(page.table, path=path) == 1
    assert asked and "Zwei" in asked[0]
    assert page.pending[st.WINDOW_MAIN] == {key_b: "Ctrl+Alt+K"}
    dlg.accept()
    settle()
    assert b.shortcut().toString() == "Ctrl+Alt+K" and a.shortcut().toString() == "Ctrl+Alt+J"
    dlg.deleteLater()
    # Zweites Einlesen: nichts anders, keine Rückfrage
    asked.clear()
    from qgis_ribbon.ui import settings_dialog
    monkeypatch.setattr(settings_dialog.QMessageBox, "information", lambda *_a: None)
    dlg, page = page_of(plugin)
    assert page.import_shortcuts(page.table, path=path) == 0 and not asked
    dlg.reject()
    dlg.deleteLater()
    manager.unregisterAction(a)
    manager.unregisterAction(b)


def test_import_frees_a_taken_key(plugin, fake_iface, manager, monkeypatch, tmp_path):
    from qgis_ribbon.ui import shortcut_io
    a, b = two_actions(fake_iface, manager)
    key_a, key_b = manager.objectSettingKey(a), manager.objectSettingKey(b)
    path = tmp_path / "fremd.xml"
    path.write_text('<!DOCTYPE shortcuts>\n<qgsshortcuts version="1.1" locale="de_DE">\n'
                    '  <action name="Zwei" shortcut="Ctrl+Alt+J" setting="test_zwei"/>\n'
                    '  <action name="Fehlt" shortcut="Ctrl+Alt+X" setting="gibt_es_nicht"/>\n'
                    '</qgsshortcuts>\n', encoding="utf-8")
    asked = []
    monkeypatch.setattr(shortcut_io, "ask", lambda _p, _t, text: asked.append(text) or True)
    dlg, page = page_of(plugin)
    assert page.import_shortcuts(page.table, path=str(path)) == 2
    assert page.pending[st.WINDOW_MAIN] == {key_a: "", key_b: "Ctrl+Alt+J"}
    assert "gibt_es_nicht" in asked[0] or "Fehlt" in asked[0]
    dlg.reject()
    dlg.deleteLater()
    manager.unregisterAction(a)
    manager.unregisterAction(b)


def test_arrangement_keeps_shortcuts_and_asks_only_when_they_differ(plugin, fake_iface, manager, monkeypatch):
    from qgis_ribbon.ui import arrangement_menu, shortcut_io
    a, b = two_actions(fake_iface, manager)
    key_b = manager.objectSettingKey(b)
    rw = plugin.widget
    arr = rw.arrangements
    manager.setObjectKeySequence(b, "Ctrl+Alt+K")
    arr.save_as("Mit Kürzel")
    assert arr.user.saved()["Mit Kürzel"]["shortcuts"] == {key_b: "Ctrl+Alt+K"}
    assert arr.active_name() == "Mit Kürzel" and not arr.is_modified()
    assert arr.is_standard()                                    # Kürzel stören den Vergleich nicht
    asked = []
    monkeypatch.setattr(shortcut_io, "ask", lambda _p, _t, text: asked.append(text) or True)
    # Gleiche Kürzel: keine Frage
    arr.load("Mit Kürzel")
    assert not shortcut_io.offer_arrangement_shortcuts(rw) and not asked
    # Kürzel geändert: die Anordnung gilt als geändert, Laden fragt und übernimmt
    manager.setObjectKeySequence(b, "")
    assert arr.is_modified()
    changed = []
    rw.shortcutsChanged.connect(lambda: changed.append(1))
    monkeypatch.setattr(arrangement_menu, "_may_discard", lambda *_a: True)
    monkeypatch.setattr(arrangement_menu, "_report", lambda *_a: None)
    monkeypatch.setattr(arr, "active_name", lambda: None)
    assert arrangement_menu.load(rw, "Mit Kürzel")
    assert asked and "Zwei" in asked[0] and changed
    assert b.shortcut().toString() == "Ctrl+Alt+K"
    # Abgelehnt: bleibt
    manager.setObjectKeySequence(b, "")
    monkeypatch.setattr(shortcut_io, "ask", lambda *_a: False)
    assert not shortcut_io.offer_arrangement_shortcuts(rw)
    assert b.shortcut().isEmpty()
    manager.unregisterAction(a)
    manager.unregisterAction(b)


def E(key, seq, window=st.WINDOW_MAIN, context="", **kw):
    return st.Entry(key=key, label=kw.pop("label", key), sequence=seq, window=window, context=context, **kw)


def test_xml_round_trip_and_qgis_files():
    entries = [E("shortcuts/mActionSave", "Ctrl+S", label="Save & <close>", default="Ctrl+S"),
               E("shortcuts/mActionX", "Ctrl+E", label="X")]
    text = shortcut_xml.to_xml(entries, "de_DE")
    assert text.startswith("<!DOCTYPE shortcuts>") and 'locale="de_DE"' in text
    assert shortcut_xml.from_xml(text) == [("shortcuts/mActionSave", "Save & <close>", "Ctrl+S"),
                                 ("shortcuts/mActionX", "X", "Ctrl+E")]
    assert [k for k, _n, _s in shortcut_xml.from_xml(shortcut_xml.to_xml(entries, changed_only=True))] == ["shortcuts/mActionX"]
    qgis = ('<?xml version="1.0"?>\n<!DOCTYPE shortcuts>\n<qgsshortcuts version="1.0" locale="de_DE">\n'
            '    <action name="mActionSave" shortcut="Strg+Umschalt+S"/>\n'
            '    <action name="kaputt" shortcut="Hyper+X"/>\n</qgsshortcuts>\n')
    assert shortcut_xml.from_xml(qgis) == [("mActionSave", "mActionSave", "Ctrl+Shift+S")]
    with pytest.raises(shortcut_xml.XmlError):
        shortcut_xml.from_xml("<andere/>")
    with pytest.raises(shortcut_xml.XmlError):
        shortcut_xml.from_xml("kein xml")
