"""Eigene Dropdowns: im Editor anlegen, im Ribbon bedienen, über einen Neustart behalten."""
from qgis.PyQt.QtWidgets import QAction, QLineEdit, QPushButton, QToolButton

from qgis_ribbon.core import customization as cz
from qgis_ribbon.core.editor import Place
from qgis_ribbon.plugin import RibbonPlugin
from qgis_ribbon.ui.controls.buttons import ProxyAction

from test_anpassung import config, plugin, settle  # noqa: F401 (Fixtures)
from test_ribbon_editor import close, drag_over, drop, open_editor

VERSCHIEBEN = Place("karte", 0, 0)


class FakeDialog(object):
    """Inhaltsdialog mit festem Ergebnis (``None`` = Abbrechen)."""

    def __init__(self, ids):
        self.result_ids = ids

    def exec(self):
        return self.result_ids is not None

    def deleteLater(self):
        pass


def _center(card, i):
    return card.tiles[i].geometry().translated(card.body.pos()).center()


def own_buttons(widget):
    return [b for b in widget.findChildren(QToolButton) if b.property("ribbon_own")]


def make_menu(dlg):
    dlg.gallery_dialog = lambda key, target=None: FakeDialog(["verschieben", "speichern"])
    assert dlg.make_dropdown(("item", VERSCHIEBEN), "menu")


def test_menu_made_in_editor_works_in_ribbon_and_after_restart(plugin, fake_iface, settings, config):  # noqa: F811
    dlg = open_editor(plugin.widget)
    try:
        n_undo = len(dlg.editor._undo)
        make_menu(dlg)
        own = dlg.editor.item(VERSCHIEBEN).own
        assert own.form == "menu" and own.items == ["verschieben", "speichern"]
        assert len(dlg.editor._undo) == n_undo + 1                       # Anlegen und Befüllen: ein Schritt
        assert "ist jetzt ein Menü" in dlg.status.text()
        # Eigenschaften: Beschriftung, Form, Icon, wieder Einzelbutton
        names = {w.objectName() for w in dlg.props.findChildren((QPushButton, QLineEdit))}
        assert {"ribbon_editor_label", "ribbon_editor_unmake", "ribbon_editor_gallery"} <= names
        dlg.commit_label(("item", VERSCHIEBEN), "Bewegen")
        assert dlg.editor.item(VERSCHIEBEN).own.label == "Bewegen"
        assert dlg.card(0).tiles[0].label == "Bewegen" and dlg.card(0).tiles[0].menu
        assert dlg.save()
    finally:
        close(dlg)
    settle()
    plugin.widget.select_tab("karte")
    settle()
    buttons = own_buttons(plugin.widget.page("karte"))
    assert len(buttons) == 1 and buttons[0].text().startswith("Bewegen")
    acts = [a for a in buttons[0].menu().actions() if isinstance(a, ProxyAction)]
    assert [a.command.id for a in acts] == ["verschieben", "speichern"]
    fired = []
    fake_iface.mainWindow().findChild(QAction, "mActionSaveProject").triggered.connect(lambda *_a: fired.append(1))
    acts[1].trigger()
    settle()
    assert fired == [1]
    # Rechtsklick im Ribbon: Dropdown anpassen
    menu = plugin.widget.context_menu(buttons[0])
    assert any(a.objectName() == "ribbon_customize_own" for a in menu.actions())
    menu.deleteLater()
    # Suche findet die Einträge
    hits = [e for e in plugin.widget.search.results("Speichern") if e.ribbon]
    assert hits
    # Neustart: aus den Einstellungen wieder da
    plugin.unload()
    settle()
    again = RibbonPlugin(fake_iface, config_path=config, settings=settings)
    again.initGui()
    settle()
    try:
        again.widget.select_tab("karte")
        settle()
        assert len(own_buttons(again.widget.page("karte"))) == 1
    finally:
        again.unload()
        settle()
        plugin.initGui()   # Fixture entlädt am Ende noch einmal
        settle()


def test_cancel_takes_the_new_dropdown_back(plugin):  # noqa: F811
    dlg = open_editor(plugin.widget)
    try:
        dlg.gallery_dialog = lambda key, target=None: FakeDialog(None)
        assert dlg.make_dropdown(("item", VERSCHIEBEN), "split") is None
        assert dlg.editor.item(VERSCHIEBEN).own is None and not dlg.editor.dirty
    finally:
        close(dlg)


def test_context_menu_and_back_to_single_button(plugin):  # noqa: F811
    dlg = open_editor(plugin.widget)
    try:
        tile = dlg.card(0).tiles[0]
        texts = [a.text() for a in dlg.item_menu(tile).actions()]
        assert texts[:3] == ["Als Dropdown …", "Als Menü …", "Als Galerie …"]
        # Menüeintrag auslösen (triggered liefert checked mit)
        dlg.gallery_dialog = lambda key, target=None: FakeDialog(["verschieben", "speichern"])
        next(a for a in dlg.item_menu(tile).actions() if a.text() == "Als Menü …").trigger()
        settle()
        assert dlg.editor.item(VERSCHIEBEN).own.form == "menu"
        form = next(a for a in dlg.item_menu(dlg.card(0).tiles[0]).actions() if a.menu() is not None)
        next(a for a in form.menu().actions() if a.text() == "Galerie").trigger()
        settle()
        assert dlg.editor.item(VERSCHIEBEN).own.form == "gallery"
        dlg.editor.undo()
        dlg.editor.undo()
        dlg.refresh()
        settle()
        make_menu(dlg)
        texts = [a.text() for a in dlg.item_menu(dlg.card(0).tiles[0]).actions()]
        assert "Wieder Einzelbutton" in texts and "Als Menü …" not in texts
        dlg.ask_keep_items = lambda count: True
        dlg.unmake_dropdown(("item", VERSCHIEBEN))
        assert [t.label for t in dlg.card(0).tiles] == ["Verschieben", "Speichern", "Hineinzoomen"]
    finally:
        close(dlg)


def test_drop_onto_single_button_asks_and_combines(plugin):  # noqa: F811
    dlg = open_editor(plugin.widget)
    try:
        answers = []
        dlg.ask_combine = lambda label, dropped, can_insert=True: answers.pop(0)
        card = dlg.card(0)
        dlg.begin_drag(("command", "speichern"))
        assert drag_over(card, _center(card, 0))
        assert card.tiles[0].drop_into
        answers.append("split")
        assert drop(card, _center(card, 0))
        own = dlg.editor.item(VERSCHIEBEN).own
        assert own.form == "split" and own.command == "verschieben" and own.items == ["speichern"]
        dlg.undo()
        # „Daneben einfügen“: wie bisher eine Kachel mehr
        card = dlg.card(0)
        dlg.begin_drag(("command", "speichern"))
        answers.append("beside")
        assert drop(card, _center(card, 0))
        assert [t.item.own for t in dlg.card(0).tiles] == [None, None, None]
        assert len(dlg.card(0).tiles) == 3
        # Kachel aus derselben Gruppe auf die andere: daraus wird eine Galerie, ein Schritt
        dlg.undo()
        card = dlg.card(0)
        n_undo = len(dlg.editor._undo)
        dlg.begin_drag(("item", card.tiles[1].sel[1]))
        answers.append("gallery")
        assert drop(card, _center(card, 0))
        tiles = dlg.card(0).tiles
        assert len(tiles) == 1 and tiles[0].item.own.form == "gallery"
        assert tiles[0].item.own.items == ["verschieben", "zoomen"] and len(dlg.editor._undo) == n_undo + 1
    finally:
        close(dlg)


def test_own_gallery_in_ribbon(plugin, fake_iface):  # noqa: F811
    from qgis.core import QgsApplication
    # Icon der Galerie = Icon des gewählten Eintrags
    zoom = fake_iface.mainWindow().findChild(QAction, "mActionZoomIn")
    zoom.setIcon(QgsApplication.getThemeIcon("/mActionZoomIn.svg"))
    dlg = open_editor(plugin.widget)
    try:
        dlg.gallery_dialog = lambda key, target=None: FakeDialog(["verschieben", "zoomen"])
        assert dlg.make_dropdown(("item", VERSCHIEBEN), "gallery")
        own = dlg.editor.item(VERSCHIEBEN).own
        dlg.do(dlg.editor.set_dropdown_icon, VERSCHIEBEN, "zoomen")
        assert dlg.save()
    finally:
        close(dlg)
    settle()
    plugin.widget.select_tab("karte")
    settle()
    btn = plugin.widget.page("karte").findChild(QToolButton, "ribbon_gallery_btn_" + cz.OWN_GALLERY_PREFIX + own.id)
    assert btn is not None and btn.property("ribbon_own") == own.id
    assert not btn.icon().isNull()
