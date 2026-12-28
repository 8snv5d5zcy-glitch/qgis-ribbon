"""Bedingung ``single_layer``: Befehle für genau den aktiven Layer sperren bei Mehrfachauswahl."""
from qgis_ribbon.core import config_loader
from qgis_ribbon.core.conditions import Snapshot, all_true, changed_fields, depending_on, evaluate

LOCKED = ("layereigenschaften", "eigenschaften_symbolisierung", "symbolisierung", "renderer_galerie",
          "beschriftung_schrift", "beschriftungsfeld", "platzierung_galerie", "felder", "feld_hinzufuegen")
# QGIS wendet diese selbst auf alle gewählten Layer an (Paul, 2026-11-18)
FREE = ("attributtabelle", "bearbeiten", "layer_entfernen", "layer_kbs_setzen")


def test_condition_follows_snapshot_field():
    one, many = Snapshot("vector"), Snapshot("vector", several_layers=True)
    assert evaluate("single_layer", one) and not evaluate("single_layer", many)
    assert evaluate("single_layer", Snapshot())
    assert depending_on(changed_fields(one, many)) == {"single_layer"}
    assert not all_true(["active_layer", "single_layer"], many)


def test_layer_commands_need_a_single_layer():
    ribbon = config_loader.load()
    for cid in LOCKED:
        assert "single_layer" in ribbon.commands[cid].enabled_when, cid
    for cid in FREE:
        if cid in ribbon.commands:
            assert "single_layer" not in ribbon.commands[cid].enabled_when, cid
    assert sum("single_layer" in c.enabled_when for c in ribbon.commands.values()) == 60
