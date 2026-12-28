"""Beschriftung der Befehle: Ribbon-Namen, QGIS-Namen oder gekürzte QGIS-Namen (Einstellung „Beschriftung“)."""
import copy

import pytest
import yaml
from qgis.PyQt.QtWidgets import QAction, QToolButton

from qgis_ribbon.core import config_loader, labels
from qgis_ribbon.kit import i18n
from qgis_ribbon.plugin import RibbonPlugin
from qgis_ribbon.ui.controls import buttons
from qgis_ribbon.ui.controls.buttons import ProxyAction
from qgis_ribbon.ui.editor_widgets import ROLE

from test_anpassung import DEFINITION, settle
from test_plugin import snapshot


@pytest.fixture
def config(tmp_path):
    data = copy.deepcopy(DEFINITION)
    data["commands"]["verschieben"]["qgis_short"] = "Move map"   # nicht im Katalog (sonst übersetzt)
    # Split ohne eigene Beschriftung: Hauptbefehl bekommt den QGIS-Namen
    data["tabs"][0]["groups"][0]["items"].append({"split": "neu", "items": ["speichern"], "size": "large"})
    path = tmp_path / "ribbon.yaml"
    path.write_text(yaml.safe_dump(data, allow_unicode=True), encoding="utf-8")
    return str(path)


@pytest.fixture
def plugin(fake_iface, settings, config):
    p = RibbonPlugin(fake_iface, config_path=config, settings=settings)
    p.initGui()
    settle()
    yield p
    p.unload()
    settle()


def action(plugin, cid, tab="karte"):
    plugin.widget.select_tab(tab)
    settle()
    for btn in plugin.widget.page(tab).findChildren(QToolButton):
        act = btn.defaultAction()
        if isinstance(act, ProxyAction) and act.command.id == cid:
            return act
    raise AssertionError(cid)


def switch(plugin, mode):
    plugin.widget.set_label_mode(mode)
    settle()
    settle()


def test_modes_change_the_buttons_and_keep_the_other_name_in_the_tooltip(plugin):
    act = action(plugin, "verschieben")
    assert act.text() == "Verschieben"
    assert "QGIS: Karte verschieben" in act.toolTip() and "Ribbon:" not in act.toolTip()
    switch(plugin, "qgis")
    act = action(plugin, "verschieben")
    assert act.text() == "Karte verschieben" and plugin.user.label_mode() == "qgis"
    assert "Ribbon: Verschieben" in act.toolTip() and "QGIS:" not in act.toolTip()
    # Befehl ohne QGIS-Gegenstück behält seinen Namen (Hineinzoomen heißt in QGIS gleich)
    assert action(plugin, "zoomen").text() == "Hineinzoomen"
    switch(plugin, "qgis_short")
    act = action(plugin, "verschieben")
    assert act.text() == "Move map"
    assert "QGIS: Karte verschieben" in act.toolTip() and "Ribbon: Verschieben" in act.toolTip()
    # Suche: zeigt die gewählte Beschriftung und findet alle Namen
    for text in ("Move map", "Karte verschieben", "Verschieben"):
        hits = [e for e in plugin.widget.search.results(text) if e.ribbon and e.ref[0].id == "verschieben"]
        assert hits and hits[0].label == "Move map", text
    switch(plugin, "qgis")
    plugin.widget.select_tab("karte")
    settle()
    split = plugin.widget.page("karte").findChild(QToolButton, "ribbon_split_bottom")
    assert split is not None and split.text().startswith("Neu ")   # QGIS: „&Neu“, Ribbon: „Neues Projekt“
    assert split.parent().action.text() == "Neu" and "Ribbon: Neues Projekt" in split.toolTip()
    switch(plugin, "ribbon")
    assert action(plugin, "verschieben").text() == "Verschieben"
    assert plugin.user.settings.value("qgis_ribbon/beschriftung") is None   # Standard wird nicht gespeichert


def test_setting_survives_restart_and_unload_restores(plugin, fake_iface, settings, config):
    switch(plugin, "qgis")
    plugin.unload()
    settle()
    before = snapshot(fake_iface.mainWindow())
    again = RibbonPlugin(fake_iface, config_path=config, settings=settings)
    again.initGui()
    settle()
    try:
        assert action(again, "verschieben").text() == "Karte verschieben"
    finally:
        again.unload()
        settle()
    assert snapshot(fake_iface.mainWindow()) == before
    plugin.initGui()   # Fixture entlädt am Ende noch einmal
    settle()


@pytest.fixture
def long_pan(fake_iface):
    """QGIS-Name, der breiter ist als jede Ribbon-Beschriftung der Attrappe (auch umbrochen)."""
    act = fake_iface.mainWindow().findChild(QAction, "mActionPan")
    old = act.text()
    act.setText("Kartenausschnitt verschieben")
    yield
    act.setText(old)


def test_settings_page_counts_long_labels_and_offers_short_names(long_pan, plugin):
    dlg = plugin.widget.settings_dialog("general")
    try:
        page = dlg.page("general")
        assert page.label_mode() == "ribbon" and page.long_note.isHidden()
        page.labels.setCurrentIndex(page.labels.findData("qgis"))
        # „Karte verschieben“ ist breiter als jede Ribbon-Beschriftung der Attrappe
        assert plugin.widget.long_labels("qgis") == ["verschieben"]
        assert not page.long_note.isHidden() and "1" in page.long_note.text()
        assert not page.shorten.isHidden()
        page.shorten.click()
        assert page.label_mode() == "qgis_short"
        assert plugin.user.label_mode() == "ribbon"              # erst bei OK
        dlg.accept()
        settle()
        settle()
        assert plugin.user.label_mode() == "qgis_short"
        assert action(plugin, "verschieben").text() == "Move map"
    finally:
        dlg.deleteLater()


def test_editor_palette_shows_the_chosen_label(plugin):
    from test_ribbon_editor import close, open_editor
    switch(plugin, "qgis")
    dlg = open_editor(plugin.widget)
    try:
        lst = dlg.palette_box.list
        items = [lst.item(i) for i in range(lst.count())]
        item = next(i for i in items if i.data(ROLE) == ("command", "verschieben"))
        assert item.text() == "Karte verschieben"
        assert "Ribbon: Verschieben" in item.toolTip()
    finally:
        close(dlg)


@pytest.mark.parametrize("language", ["de", "en"])
def test_short_forms_fit_beside_the_ribbon_labels(plugin, language):
    """Jede Kurzform ist höchstens so breit wie die breiteste Ribbon-Beschriftung derselben Größe."""
    i18n.set_language(language)
    try:
        base = config_loader.parse(config_loader.read_yaml(config_loader.DEFAULT_CONFIG))
        probe = QToolButton(plugin.widget)
        buttons.set_size(probe, "large")
        probe.ensurePolished()
        placed = labels.placed(base)
        limits = {}
        for cmd, sizes in placed.values():
            for size in sizes:
                limits[size] = max(limits.get(size, 0), buttons.button_width(probe, size, cmd.label))
        shorts = [(cmd, sizes) for cmd, sizes in placed.values() if cmd.qgis_short]
        assert len(shorts) >= 10
        too_wide = [(cmd.id, cmd.qgis_short) for cmd, sizes in shorts
                    if any(buttons.button_width(probe, s, cmd.qgis_short) > limits[s] for s in sizes)]
        assert too_wide == []
        probe.deleteLater()
    finally:
        i18n.set_language("de")
