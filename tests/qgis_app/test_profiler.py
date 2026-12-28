"""Leistungs-Mitschnitt: nimmt Neuaufbau und Blockade auf und stellt QGIS danach unverändert zurück."""
import json
import time

import pytest

from qgis.core import QgsApplication
from qgis.PyQt.QtCore import QTimer

from qgis_ribbon.kit import i18n
from qgis_ribbon.core import profile_report
from qgis_ribbon.plugin import RibbonPlugin
from qgis_ribbon.qgis_integration import profiler as prof


def settle(n=4):
    for _ in range(n):
        QgsApplication.processEvents()
    QgsApplication.sendPostedEvents(None, 0)
    QgsApplication.processEvents()


def wait(seconds):
    end = time.perf_counter() + seconds
    while time.perf_counter() < end:
        QgsApplication.processEvents()
        time.sleep(0.005)


@pytest.fixture
def english():
    """Englisch nur für diesen Test: Alle späteren Tests prüfen deutsche Texte (ohne Zurücksetzen waren unter
    QGIS 4.2 im Gesamtlauf 30 Tests danach rot, Tests-Workflow 16.12.)."""
    before = i18n.language()
    i18n.set_language("en")
    yield
    i18n.set_language(before)


def test_profile_records_and_restores(fake_iface, settings, tmp_path, english):
    plugin = RibbonPlugin(fake_iface, settings=settings)
    plugin.initGui()
    settle()
    original = {
        "rebuild": RibbonPlugin.__dict__["_rebuild"],
        "build": RibbonPlugin.__dict__["_build"],
    }
    path = prof.start(folder=str(tmp_path), iface=fake_iface, plugin=plugin, stall_ms=100)
    assert prof.running()
    assert RibbonPlugin.__dict__["_rebuild"] is not original["rebuild"]   # Hülle aktiv

    plugin.catalog.changed.emit()      # Auslöser, wie ihn ein Plugin mit neuen Aktionen auslöst
    settle()
    wait(0.1)
    plugin.catalog.changed.emit()      # der Katalog ist neu: der Mitschnitt hat sich neu verbunden
    settle()
    # Blockade des Hauptthreads aus Python des Ribbons heraus (Stapel enthält diese Datei, nicht das Plugin)
    QTimer.singleShot(0, lambda: time.sleep(0.4))
    wait(0.9)
    fake_iface.set_active_layer(None)
    wait(0.2)

    paths = prof.stop()
    assert not prof.running()
    assert paths[0] == path
    assert RibbonPlugin.__dict__["_rebuild"] is original["rebuild"]       # zurückgesetzt
    assert RibbonPlugin.__dict__["_build"] is original["build"]

    records = profile_report.load(path)
    kinds = [r["k"] for r in records]
    assert kinds[0] == "start" and kinds[-1] == "stop"
    assert "snap" in kinds
    rebuilds = profile_report.rebuilds(records)
    assert len(rebuilds) == 2 and rebuilds[0]["ms"] > 0
    assert profile_report.triggers(records) == {"extensions.changed": 2}
    assert not any("qgis_integration/profiler.py" in frame for s in profile_report.stalls(records)
                   for sample in s["samples"] for frame in sample["stack"])
    stalls = profile_report.stalls(records)
    assert stalls and max(s["ms"] for s in stalls) >= 300
    assert stalls[0]["samples"], "Stichprobe vom Stapel des Hauptthreads fehlt"
    with open(paths[1], encoding="utf-8") as fh:
        text = fh.read()
    assert "1. Ribbon rebuilds" in text
    # Kein Name aus dem Projekt, keine Heimatpfade im Mitschnitt
    with open(path, encoding="utf-8") as fh:
        raw = fh.read()
    assert str(tmp_path) not in raw
    for line in raw.splitlines():
        json.loads(line)
    plugin.unload()


def test_second_start_changes_nothing_and_unload_stops(fake_iface, settings, tmp_path):
    plugin = RibbonPlugin(fake_iface, settings=settings)
    plugin.initGui()
    settle()
    first = prof.start(folder=str(tmp_path), iface=fake_iface, plugin=plugin)
    assert prof.start(folder=str(tmp_path), iface=fake_iface, plugin=plugin) == first
    plugin.unload()                      # beendet die Aufnahme und stellt die Hüllen zurück
    assert not prof.running()


def test_classify_stack_owners():
    import sys
    owner, stack = prof.classify_stack(sys._getframe())
    assert owner == "python" and stack and "test_profiler.py" in stack[0]
    assert prof.classify_stack(None) == ("native", [])
    assert prof._owner_of_path("C:/Users/x/AppData/QGIS3/profiles/default/python/plugins/foo/a.py") == "plugin:foo"
    assert prof._owner_of_path("C:/p/qgis_ribbon/ui/a.py") == "ribbon"
    assert prof._owner_of_path("C:/OSGeo4W/apps/qgis/python/plugins/processing/x.py") == "python"
    assert prof._short_path("C:\\Users\\paul\\a\\b\\c.py") == "a/b/c.py"
