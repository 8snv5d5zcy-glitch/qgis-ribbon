"""Formwerkzeuge: Quelltyp ``qgis_shape``, Gruppe „Formen“, Auslösen über den Gruppenknopf.

Die Leiste ``mShapeDigitizeToolBar`` ist wie in QGIS nachgebaut: Gruppenknöpfe ohne objectName mit Menü,
Aktionen ohne objectName mit der Werkzeug-ID in ``data()``. Wie in QGIS wechselt die Form nur über das
Signal ``triggered`` des Knopfs; ``trigger()`` einer Menüaktion, die nicht Standardaktion ist, kommt dort
nicht an (gemessen in QGIS 3.44 und 4).
"""
import pytest
from qgis.PyQt import sip
from qgis.PyQt.QtWidgets import QAction, QMenu, QToolBar, QToolButton

from qgis_ribbon.plugin import RibbonPlugin
from qgis_ribbon.ui.controls.buttons import ProxyAction

from test_erweiterungen import native
from test_plugin import settle

GROUPS = (("circular-string-by-radius",),
          ("circle-from-2-points", "circle-from-3-points", "circle-from-3-tangents",
           "circle-from-2-tangents-1-point", "circle-by-a-center-point-and-another-point"),
          ("ellipse-center-2-points", "ellipse-center-point", "ellipse-from-extent", "ellipse-from-foci"),
          ("rectangle-from-center-and-a-point", "rectangle-from-extent", "rectangle-from-3-points-distance",
           "rectangle-from-3-points-projected"),
          ("regular-polygon-from-2-points", "regular-polygon-from-center-point",
           "regular-polygon-from-center-and-a-corner"))
ALL = [i for g in GROUPS for i in g]


class ShapeBar(object):
    """Nachbau der Formen-Leiste; ``current`` ist die gewählte Form wie ``digitizing/shape-map-tools/current``."""

    def __init__(self, mw):
        self.mw = mw
        self.current = None
        self.chosen = []
        self.bar = native(QToolBar("Formdigitalisierung", mw))
        self.bar.setObjectName("mShapeDigitizeToolBar")
        mw.addToolBar(self.bar)
        self.build()

    def build(self):
        self.actions = {}
        self.buttons = []
        for ids in GROUPS:
            button = native(QToolButton(self.bar))
            menu = native(QMenu(button))
            for shape_id in ids:
                act = native(QAction(shape_id, button))
                act.setData(shape_id)
                act.setCheckable(True)
                act.setEnabled(False)
                menu.addAction(act)
                self.actions[shape_id] = act
            button.setMenu(menu)
            button.setPopupMode(QToolButton.ToolButtonPopupMode.MenuButtonPopup)
            button.setDefaultAction(menu.actions()[0])
            button.triggered.connect(self._chosen)
            self.bar.addWidget(button)
            self.buttons.append(button)

    def _chosen(self, act):
        self.current = act.data()
        self.chosen.append(act.data())
        for other in self.actions.values():
            other.setChecked(other is act)

    def enable(self, on=True):
        for act in self.actions.values():
            act.setEnabled(on)

    def rebuild(self):
        """QGIS baut die Leiste neu auf: neue Knöpfe und Aktionen, die alten sind gelöscht."""
        old = self.buttons
        self.bar.clear()
        self.build()
        for button in old:
            sip.delete(button)
        settle()


@pytest.fixture
def shapes(fake_iface):
    bar = ShapeBar(fake_iface.mainWindow())
    yield bar
    fake_iface.mainWindow().removeToolBar(bar.bar)
    bar.bar.deleteLater()
    settle()


@pytest.fixture
def ribbon(fake_iface, settings, shapes):
    p = RibbonPlugin(fake_iface, settings=settings)
    p.initGui()
    settle()
    p.widget.select_tab("bearbeiten")
    settle()
    yield p
    p.unload()
    settle()


def proxies(p):
    out = {}
    for act in p.widget.findChildren(ProxyAction):
        if act.command.id.startswith("form_") and act.command.source.type == "qgis_shape":
            out.setdefault(act.command.source.get("id"), act)
    return out


def test_all_shape_tools_are_commands_in_group_shapes(ribbon):
    shape_cmds = [c for c in ribbon.base.commands.values() if c.source.type == "qgis_shape"]
    assert sorted(c.source.get("id") for c in shape_cmds) == sorted(ALL)
    group = next(g for g in ribbon.base.tab("bearbeiten").groups if g.id == "formen")
    ids = [g.id for g in ribbon.base.tab("bearbeiten").groups]
    assert ids.index("formen") == ids.index("konstruktion") + 1
    keys = [getattr(e, "key", None) for e in group.elements[:4]]
    assert keys == ["Kreis", "Ellipse", "Rechteck", "Regelmäßiges Polygon"]
    found = proxies(ribbon)
    assert sorted(found) == sorted(ALL)
    assert all(a.resolved.available for a in found.values())


def test_grey_until_qgis_enables_and_choice_goes_through_button(ribbon, shapes):
    found = proxies(ribbon)
    assert not found["ellipse-from-foci"].isEnabled()
    found["ellipse-from-foci"].trigger()          # grau: nichts geht an QGIS
    settle()
    assert shapes.current is None
    shapes.enable()
    settle()
    assert found["ellipse-from-foci"].isEnabled()
    for shape_id in ALL[::-1]:                    # auch die, die nicht Standardaktion sind
        found[shape_id].trigger()
        settle()
        assert shapes.current == shape_id
        assert [i for i, a in shapes.actions.items() if a.isChecked()] == [shape_id]
        assert found[shape_id].isChecked()


def test_chosen_shape_is_not_unchecked_by_second_click(ribbon, shapes):
    shapes.enable()
    found = proxies(ribbon)
    found["rectangle-from-extent"].trigger()
    settle()
    found["rectangle-from-extent"].trigger()
    settle()
    assert shapes.chosen == ["rectangle-from-extent"]
    assert shapes.actions["rectangle-from-extent"].isChecked() and found["rectangle-from-extent"].isChecked()


def test_menu_icon_follows_chosen_shape(ribbon, shapes):
    shapes.enable()
    found = proxies(ribbon)
    act = found["ellipse-from-extent"]
    button = next(b for b in ribbon.widget.findChildren(QToolButton)
                  if b.menu() is not None and act in b.menu().actions())
    act.trigger()
    settle()
    assert button.icon().cacheKey() == act.icon().cacheKey()


def test_rebuilt_toolbar_is_found_again(ribbon, shapes):
    shapes.enable()
    settle()
    shapes.rebuild()
    found = proxies(ribbon)
    assert not found["circle-from-3-points"].isEnabled()   # neue Aktionen, noch grau: Eintrag folgt ihnen
    shapes.enable()
    settle()
    assert found["circle-from-3-points"].isEnabled()
    found["circle-from-3-points"].trigger()
    settle()
    assert shapes.current == "circle-from-3-points"
    assert found["circle-from-3-points"].isChecked()


def test_without_shape_toolbar_unavailable(fake_iface, settings):
    p = RibbonPlugin(fake_iface, settings=settings)
    p.initGui()
    settle()
    try:
        cmd = p.base.commands["form_kreis_2_punkte"]
        res = p.widget.ctx.resolver.resolve(cmd)
        assert not res.available and "circle-from-2-points" in res.reason
    finally:
        p.unload()
        settle()


def test_search_finds_shape_tools(ribbon):
    label = ribbon.base.commands["form_ellipse_brennpunkte"].label
    hits = [e for e in ribbon.widget.search.results(label) if e.ribbon and e.ref[0].id == "form_ellipse_brennpunkte"]
    assert hits
    # Die Aktion der Formen-Leiste nicht noch einmal als QGIS-Aktion (trigger() käme bei QGIS nicht an)
    assert not [e for e in ribbon.widget.search.results("ellipse-from-foci") if not e.ribbon]
