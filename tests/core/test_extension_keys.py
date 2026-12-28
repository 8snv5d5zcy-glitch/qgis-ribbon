"""Stabile Plugin-Schlüssel: Teil aus dem objectName, Umschreiben alter Schlüssel (Texte bis 1.8)."""
from qgis_ribbon.core import extensions as ext

P = ext.PLUGIN_PREFIX


def test_stable_part_only_for_unique_names():
    counts = ext.name_counts(["actionA", "dup", "dup", "", None])
    assert ext.stable_part("actionA", "Text", counts) == "@actionA"
    assert ext.stable_part("dup", "Text", counts) == "Text"
    assert ext.stable_part("", "Text", counts) == "Text"


def test_aliases_skip_equal_and_current():
    legacy = {"m/Tool/Run": "m/Tool/@run", "m/Tool/Same": "m/Tool/Same", "m/Tool/Both": "m/Tool/@both"}
    current = {"m/Tool/@run", "m/Tool/Same", "m/Tool/@both", "m/Tool/Both"}
    assert ext.key_aliases(legacy, current) == {"m/Tool/Run": "m/Tool/@run"}


def test_migrate_id_alias_current_and_unknown():
    aliases = {"m/Tool/Run": "m/Tool/@run"}
    current = {"m/Tool/@run", "m/Other/Go"}
    assert ext.migrate_id(P + "m/Tool/Run", aliases, current) == P + "m/Tool/@run"
    assert ext.migrate_id(P + "m/Other/Go", aliases, current) == P + "m/Other/Go"
    assert ext.migrate_id(P + "m/Gone/Away", aliases, current) == P + "m/Gone/Away"   # Platzhalter bleibt
    assert ext.migrate_id("karte_zoom", aliases, current) == "karte_zoom"


def test_fallback_same_root_depth_and_name_part_only_if_unique():
    current = {"mPluginMenu/@tools/@run", "mPluginMenu/Werkzeug/@stop", "mPluginMenu/A/@about", "mPluginMenu/B/@about"}
    # Untermenü ohne objectName hat jetzt einen anderen Titel (Sprache): gleicher letzter Teil, eindeutig
    assert ext.fallback_key("mPluginMenu/Tool/@stop", current) == "mPluginMenu/Werkzeug/@stop"
    assert ext.fallback_key("mPluginMenu/X/@about", current) is None         # mehrdeutig
    assert ext.fallback_key("mPluginMenu/Tool/Stop", current) is None        # Text: kein Rückfall
    assert ext.fallback_key("toolbar/Tool/@stop", current) is None           # andere Wurzel
    assert ext.fallback_key("mPluginMenu/@stop", current) is None            # andere Tiefe


def test_migrate_layout_quick_access_keytips_and_bundles():
    aliases = {"m/Tool/Run": "m/Tool/@run", "m/Tool/Sub": "m/Tool/@sub"}
    current = {"m/Tool/@run", "m/Tool/@sub"}
    layout = {"tabs": [{"id": "erweiterungen", "groups": [{"items": [{"command": P + "m/Tool/Run"},
                                                                     {"command": "karte_zoom"}]}]}],
              "galleries": {"g": [P + "m/Tool/Run"]},
              "menus": {P + "m/Tool/Sub": [P + "m/Tool/Run"]}}
    new = ext.migrate_stored(layout, aliases, current)
    assert new["tabs"][0]["groups"][0]["items"][0]["command"] == P + "m/Tool/@run"
    assert new["tabs"][0]["groups"][0]["items"][1]["command"] == "karte_zoom"
    assert new["galleries"]["g"] == [P + "m/Tool/@run"]
    assert new["menus"] == {P + "m/Tool/@sub": [P + "m/Tool/@run"]}
    assert ext.migrate_stored("karte_zoom," + P + "m/Tool/Run", aliases, current) == "karte_zoom," + P + "m/Tool/@run"
    keytips = {"tab:erweiterungen": "X", "erweiterungen/" + P + "m/Tool/Run": "R"}
    assert ext.migrate_stored(keytips, aliases, current) == {"tab:erweiterungen": "X",
                                                      "erweiterungen/" + P + "m/Tool/@run": "R"}
    saved = {"Meine": {"layout": layout, "quick_access": [P + "m/Tool/Run"], "keytips": keytips}}
    out = ext.migrate_stored(saved, aliases, current)
    assert out["Meine"]["quick_access"] == [P + "m/Tool/@run"]
    assert ext.referenced_ids(out) == {P + "m/Tool/@run"}


def test_migrate_unchanged_returns_same_object():
    data = {"tabs": [], "quick": [P + "m/Tool/@run"]}
    assert ext.migrate_stored(data, {"m/Tool/Run": "m/Tool/@run"}, {"m/Tool/@run"}) is data


def test_fallback_never_crosses_object_name_parts_or_taken_keys():
    current = {"mPluginMenu/@pluginB/@settings", "mPluginMenu/Neu/@go"}
    assert ext.fallback_key("mPluginMenu/@pluginA/@settings", current) is None     # anderes Plugin
    assert ext.fallback_key("mPluginMenu/Alt/@go", current) == "mPluginMenu/Neu/@go"
    assert ext.fallback_key("mPluginMenu/Alt/@go", current, taken={"mPluginMenu/Neu/@go"}) is None
    data = [P + "mPluginMenu/Alt/@go", P + "mPluginMenu/Neu/@go"]
    assert ext.migrate_stored(data, {}, current) is data                                    # nicht doppelt


def test_placeholder_label_without_mark():
    assert ext.placeholder(P + "mPluginMenu/Weg/@vm_messen").label == "vm_messen"


def test_fallback_can_be_switched_off():
    current = {"mPluginMenu/Neu/@go"}
    data = [P + "mPluginMenu/Alt/@go"]
    assert ext.migrate_stored(data, {}, current, fallback=False) is data
    assert ext.migrate_stored(data, {}, current) == [P + "mPluginMenu/Neu/@go"]


def test_dict_key_already_migrated_keeps_existing_value():
    aliases = {"m/T/Run": "m/T/@run"}
    data = {"t/" + P + "m/T/Run": "A", "t/" + P + "m/T/@run": "B"}
    assert ext.migrate_stored(data, aliases, {"m/T/@run"}) == {"t/" + P + "m/T/@run": "B"}
