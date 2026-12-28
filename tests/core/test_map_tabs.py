import json

from qgis_ribbon.features.map_tabs import core
from qgis_ribbon.features.map_tabs.core import MapTab, MapTabs, theme_signature


def test_default_has_one_tab_without_theme():
    tabs = MapTabs()
    assert tabs.names() == ["Map"] and tabs.active == 0
    assert tabs.current().theme is None and tabs.is_default()


def test_json_roundtrip():
    tabs = MapTabs([MapTab("A", "Thema A", (0, 0, 10, 5), 15.0), MapTab("B")], active=1)
    again = MapTabs.from_json(tabs.to_json())
    assert again.tabs == tabs.tabs and again.active == 1
    assert json.loads(tabs.to_json())["version"] == 1


def test_broken_json_gives_default():
    for text in ("", "kein json", "[]", json.dumps({"tabs": "x"}), json.dumps({"tabs": [{"name": ""}]})):
        tabs = MapTabs.from_json(text)
        assert tabs.names() == ["Map"] and tabs.active == 0


def test_invalid_entries_are_cleaned():
    text = json.dumps({"active": 9, "tabs": [{"name": "A", "extent": [5, 0, 1, 1], "rotation": "x"},
                                             {"name": "B", "extent": [0, 0, 1], "theme": ""}, "kaputt"]})
    tabs = MapTabs.from_json(text)
    assert tabs.names() == ["A", "B"] and tabs.active == 1
    assert tabs.tabs[0].extent is None and tabs.tabs[0].rotation == 0.0
    assert tabs.tabs[1].extent is None and tabs.tabs[1].theme is None


def test_new_names_are_unique():
    tabs = MapTabs([MapTab("Map"), MapTab("Map 2")])
    assert tabs.new_name() == "Map 3"
    assert tabs.new_name("Plan") == "Plan"
    assert tabs.add(MapTab("Map")) == 2 and tabs.names()[2] == "Map 3" and tabs.active == 2
    assert tabs.add(MapTab("X"), select=False) == 3 and tabs.active == 2


def test_capture_and_select():
    tabs = MapTabs([MapTab("A"), MapTab("B", extent=(1, 1, 2, 2))])
    tabs.capture((0, 0, 4, 3), 30)
    assert tabs.tabs[0].extent == (0.0, 0.0, 4.0, 3.0) and tabs.tabs[0].rotation == 30.0
    assert tabs.select(0) is None and tabs.select(5) is None
    assert tabs.select(1).extent == (1, 1, 2, 2) and tabs.active == 1
    tabs.capture(None, None)
    assert tabs.current().extent is None and tabs.current().rotation == 0.0


def test_duplicate_keeps_active_tab():
    tabs = MapTabs([MapTab("A", "T"), MapTab("B")], active=1)
    assert tabs.duplicate(0) == 1
    assert tabs.names() == ["A", "A 2", "B"] and tabs.tabs[1].theme == "T" and tabs.active == 2
    assert tabs.duplicate(7) is None


def test_remove_keeps_last_and_moves_active():
    tabs = MapTabs([MapTab("A"), MapTab("B"), MapTab("C")], active=1)
    assert tabs.remove(0) is False and tabs.active == 0 and tabs.current().name == "B"
    assert tabs.remove(1) is False and tabs.names() == ["B"]
    tabs = MapTabs([MapTab("A"), MapTab("B"), MapTab("C")], active=2)
    assert tabs.remove(2) is True and tabs.current().name == "B"
    assert tabs.remove(0) is False and tabs.current().name == "B"
    assert tabs.remove(0) is False and tabs.names() == ["B"]      # letzter bleibt
    assert tabs.remove(3) is False


def test_move_keeps_active_tab():
    tabs = MapTabs([MapTab("A"), MapTab("B"), MapTab("C")], active=0)
    assert tabs.move(0, 2) and tabs.names() == ["B", "C", "A"] and tabs.active == 2
    assert not tabs.move(1, 1) and not tabs.move(0, 9)


def test_rename_and_theme():
    tabs = MapTabs([MapTab("A"), MapTab("B")])
    assert tabs.rename(0, " Plan ") and tabs.names()[0] == "Plan"
    assert not tabs.rename(0, "") and not tabs.rename(0, "Plan") and not tabs.rename(9, "X")
    assert tabs.rename(0, "B") and tabs.names()[0] == "B 2"
    assert tabs.set_theme(1, "T") and tabs.tabs[1].theme == "T"
    assert not tabs.set_theme(1, "T") and tabs.set_theme(1, "") and tabs.tabs[1].theme is None
    assert not tabs.set_theme(5, "T")


def test_theme_renamed_follows_name():
    tabs = MapTabs([MapTab("Alt", "Alt"), MapTab("Eigener Name", "Alt"), MapTab("C", "Anders")])
    assert tabs.theme_renamed("Alt", "Neu")
    assert [(t.name, t.theme) for t in tabs.tabs] == [("Neu", "Neu"), ("Eigener Name", "Neu"), ("C", "Anders")]
    assert not tabs.theme_renamed("Fehlt", "X")


def test_deleted_theme_is_dropped():
    tabs = MapTabs([MapTab("A", "T1"), MapTab("B", "T2"), MapTab("C")])
    assert tabs.themes_changed(["T2"])
    assert [t.theme for t in tabs.tabs] == [None, "T2", None] and tabs.names() == ["A", "B", "C"]
    assert not tabs.themes_changed(["T2"])


def test_default_detection():
    assert not MapTabs([MapTab("Map", "T")]).is_default()
    assert not MapTabs([MapTab("Map"), MapTab("Map 2")]).is_default()
    assert MapTabs.from_json(MapTabs().to_json()).is_default()


def test_signature_ignores_order_and_compares_content():
    a = theme_signature([("l1", True, "default", None), ("l2", False, "", ["x"])], ["g"])
    b = theme_signature([("l2", False, None, ["x"]), ("l1", 1, "default", None)], ["g"])
    c = theme_signature([("l1", False, "default", None), ("l2", False, "", ["x"])], ["g"])
    assert a == b and a != c
    assert a != theme_signature([("l1", True, "default", None), ("l2", False, "", ["x"])], [])


def test_free_name():
    assert core.free_name("Karte", []) == "Karte"
    assert core.free_name("Karte", ["Karte", "Karte 2"]) == "Karte 3"


def test_shares_style_only_when_another_theme_uses_the_same_name():
    styles = {"A": "default", "B": "default", "C": "eigen", "D": None}
    assert core.shares_style("A", "default", styles)
    assert not core.shares_style("C", "eigen", styles)
    assert not core.shares_style("A", "eigen", styles)        # Thema nutzt den Stil gar nicht
    assert not core.shares_style("D", None, styles)
    assert not core.shares_style("A", "default", {"A": "default", "D": None})
