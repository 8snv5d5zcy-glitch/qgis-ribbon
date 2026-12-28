"""Einzel-Plugins (tools/build_features.py): ZIP bauen, entpacken, laden; Vorrang des Gesamtplugins; Entladen."""
import importlib
import json
import os
import sys
import zipfile

import pytest

from qgis_ribbon.kit import claims

from test_kartenreiter import central, project  # noqa: F401 (Fixtures: Mittelteil wie in QGIS, Projekt)
from test_plugin import settle  # noqa: E402 (gleicher Ordner, ohne Paket)

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import build_features  # noqa: E402

with open(os.path.join(ROOT, "packaging", "plugins.json"), encoding="utf-8") as fh:
    ENTRIES = json.load(fh)["plugins"]


@pytest.fixture
def installed(tmp_path, monkeypatch):
    """Gebautes ZIP entpackt und importierbar; Aufräumen: Module und Suchpfad zurück."""
    made = []

    def install(entry):
        zip_path = build_features.build(entry, str(tmp_path / "dist"))
        folder = tmp_path / "profile"
        with zipfile.ZipFile(zip_path) as zf:
            zf.extractall(folder)
        monkeypatch.syspath_prepend(str(folder))
        made.append(entry["id"])
        return importlib.import_module(entry["id"])

    yield install
    for name in list(sys.modules):
        if any(name == m or name.startswith(m + ".") for m in made):
            del sys.modules[name]


@pytest.fixture
def menus(fake_iface):
    entries = []
    fake_iface.addPluginToMenu = lambda title, action: entries.append(action)
    fake_iface.removePluginMenu = lambda title, action: entries.remove(action)
    return entries


@pytest.mark.parametrize("entry", ENTRIES, ids=[e["id"] for e in ENTRIES])
def test_standalone_runs_yields_to_ribbon_and_unloads(entry, installed, fake_iface, menus, central, project):  # noqa: F811
    module = installed(entry)
    plugin = module.classFactory(fake_iface)
    plugin.initGui()
    settle()
    feature = entry["feature"]
    assert claims.holder(feature) == entry["id"]
    assert plugin.feature is not None and plugin.feature.running
    assert len(menus) >= 1

    # Gesamtplugin meldet sich: Einzel-Plugin räumt ab
    assert claims.claim(feature, "qgis_ribbon", claims.GESAMT)
    settle()
    assert plugin.feature is None
    assert menus == []

    # Gesamtplugin geht: Einzel-Plugin startet wieder
    claims.release(feature, "qgis_ribbon")
    for _ in range(5):
        settle()
    assert plugin.feature is not None and plugin.feature.running
    assert len(menus) >= 1

    plugin.unload()
    settle()
    assert claims.is_empty()
    assert menus == []


@pytest.mark.parametrize("entry", ENTRIES, ids=[e["id"] for e in ENTRIES])
def test_standalone_stays_quiet_while_ribbon_holds_the_function(entry, installed, fake_iface, menus, central, project):  # noqa: F811
    assert claims.claim(entry["feature"], "qgis_ribbon", claims.GESAMT)
    try:
        plugin = installed(entry).classFactory(fake_iface)
        plugin.initGui()
        settle()
        assert plugin.feature is None and menus == []
        assert claims.holder(entry["feature"]) == "qgis_ribbon"
        plugin.unload()
    finally:
        claims.release_all("qgis_ribbon")
    assert claims.is_empty()
