"""Tastenkürzel eigener Befehle: Feld ``shortcut`` der Definition und Kollisionen mit QGIS."""
import json
import os

import pytest

from qgis_ribbon.core import config_loader

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
# Einzelbuchstaben, die QGIS belegt, aber das statische Inventar nicht kennt (Live-Sonde, georef_sonde)
QGIS_LETTERS = {"S", "R", "T"}


def norm(seq):
    return "+".join(part.strip().capitalize() for part in seq.split("+")) if seq else ""


def qgis_shortcuts():
    with open(os.path.join(ROOT, "docs", "qgis_inventory_static.json"), encoding="utf-8") as fh:
        inv = json.load(fh)
    keys = {norm(a.get("shortcut")) for a in inv["actions"] if a.get("shortcut")}
    keys |= {norm(s.get("key")) for s in inv["shortcuts"] if s.get("key") and "(" not in s["key"]}
    return keys | QGIS_LETTERS


def test_shipped_shortcuts():
    ribbon = config_loader.load()
    found = {cid: cmd.shortcut for cid, cmd in ribbon.commands.items() if cmd.shortcut}
    assert found == {"georef_passpunkt": "P", "georef_wischen": "W"}
    assert all(ribbon.commands[cid].source.type == "custom" for cid in found)


@pytest.mark.skipif(not os.path.exists(os.path.join(ROOT, "docs", "qgis_inventory_static.json")),
                    reason="statisches Inventar fehlt")
def test_shortcuts_do_not_collide_with_qgis():
    ribbon = config_loader.load()
    taken = qgis_shortcuts()
    mine = [norm(cmd.shortcut) for cmd in ribbon.commands.values() if cmd.shortcut]
    assert not set(mine) & taken
    assert len(mine) == len(set(mine))


def test_shortcut_only_for_own_commands():
    data = {"tabs": [], "commands": {
        "a": {"label": "A", "source": {"type": "qgis_action", "object_name": "mActionPan"}, "shortcut": "P"}}}
    with pytest.raises(config_loader.ConfigError) as err:
        config_loader.parse(data)
    assert "shortcut" in str(err.value)
