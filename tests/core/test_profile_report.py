"""Auswertung des Leistungs-Mitschnitts (reines Python, ohne QGIS)."""
import json

import pytest

from qgis_ribbon.kit import i18n
from qgis_ribbon.core import profile_report as pr


@pytest.fixture(autouse=True)
def english():
    before = i18n.language()
    i18n.set_language("en")
    yield
    i18n.set_language(before)


def func(t, name, ms, **extra):
    return dict(k="func", t=t, name=name, ms=ms, **extra)


def stall(t, ms, owner="ribbon", place="qgis_ribbon/ui/x.py:build:10"):
    return dict(k="stall", t=t, ms=ms, samples=[{"n": 3, "owner": owner, "stack": [place]}])


SAMPLE = [
    {"k": "start", "t": 0.0, "qgis": "3.44", "qt": "5.15", "python": "3.12", "os": "Windows", "ribbon": "1.9.0",
     "wall": "2026-12-11T10:00:00"},
    {"k": "trigger", "t": 10.0, "src": "extensions.changed"},
    func(10.4, "RibbonPlugin._rebuild", 400.0, did=True),
    {"k": "trigger", "t": 20.0, "src": "arrangements.changed"},
    {"k": "trigger", "t": 20.0, "src": "extensions.changed"},
    func(20.3, "RibbonPlugin._rebuild", 300.0, did=True),
    func(25.0, "RibbonPlugin._rebuild", 0.5, did=False),
    func(10.3, "keep_foreign_wrappers", 60.0),
    stall(10.4, 380.0),
    stall(40.0, 150.0, owner="plugin:foo", place="plugins/foo/a.py:run:5"),
    stall(50.0, 120.0, owner="native", place="(native)"),
    {"k": "win_open", "t": 39.9, "cls": "QgsAttributeTableDialog"},
    {"k": "render", "t": 60.0, "ms": 800.0, "layers": 3},
    {"k": "gc", "t": 70.0, "ms": 25.0, "gen": 2, "collected": 5},
    {"k": "lagcount", "t": 10.0, "ticks": 200, "n50": 3, "n100": 2, "n250": 1, "max_ms": 400.0},
    {"k": "snap", "t": 0.0, "rss_mb": 500.0, "qobjects": 1000, "kept": 100, "layers": 5},
    {"k": "snap", "t": 3600.0, "rss_mb": 800.0, "qobjects": 2000, "kept": 100, "layers": 5},
]


def test_percentile_and_spread():
    assert pr.percentile([], 0.5) == 0.0
    assert pr.percentile([1, 2, 3, 4], 0.5) == 2.5
    assert pr.percentile([5], 0.9) == 5.0
    s = pr.spread([10, 20, 30])
    assert (s["n"], s["sum"], s["p50"], s["max"]) == (3, 60.0, 20.0, 30.0)
    assert pr.spread([])["n"] == 0


def test_rebuilds_ignore_skipped_calls():
    assert len(pr.rebuilds(SAMPLE)) == 2


def test_triggers_counted_per_rebuild():
    assert pr.triggers(SAMPLE) == {"extensions.changed": 2, "arrangements.changed": 1}


def test_stall_owners_and_places():
    owners = pr.stall_owners(SAMPLE)
    assert owners["ribbon"] == {"n": 1, "ms": 380.0}
    assert owners["plugin:foo"]["n"] == 1 and owners["native"]["n"] == 1
    places = pr.stall_places(SAMPLE)
    assert places[0][0].startswith("qgis_ribbon/ui/x.py") or places[0][1] == 3
    assert any(p[0] == "(native)" for p in places)


def test_explain_stalls_groups():
    ex = pr.explain_stalls(SAMPLE)
    assert ex["rebuild"]["n"] == 1             # Blockade bei 10,4 s liegt im Neuaufbau
    assert ex["win"]["n"] == 1                 # Fenster kurz davor
    assert ex["none"]["n"] == 1                # Blockade bei 50 s ohne Zuordnung


def test_windows_counts_and_trend():
    assert pr.windows(SAMPLE) == {"QgsAttributeTableDialog": 1}
    trend = pr.trend(SAMPLE)
    assert trend["qobjects"]["first"] == 1000 and trend["qobjects"]["last"] == 2000
    assert trend["rss_mb"]["per_hour"] == pytest.approx(300.0)
    assert pr.trend(SAMPLE[:2]) == {}


def test_report_contains_sections_and_verdict():
    text = pr.report(SAMPLE)
    for part in ("1. Ribbon rebuilds", "2. Main thread blocked", "3. Slowest functions",
                 "4. Windows and map", "5. Trend", "6. Assessment"):
        assert part in text
    assert "2 rebuilds" in text
    assert "extensions.changed" in text
    assert "possible leak" in text            # qobjects verdoppelt sich


def test_report_german():
    i18n.set_language("de")
    text = pr.report(SAMPLE)
    assert "Neuaufbauten" in text and "Auswertung des" not in text
    assert "1. Ribbon rebuilds" not in text


def test_report_empty_recording():
    text = pr.report([{"k": "start", "t": 0.0}])
    assert "No rebuild recorded" in text
    assert "No blockade above the threshold" in text


def test_load_skips_broken_lines(tmp_path):
    path = tmp_path / "p.jsonl"
    path.write_text(json.dumps({"k": "a", "t": 1}) + "\n\n{kaputt\n" + json.dumps({"k": "b", "t": 2}) + "\n[1]\n",
                    encoding="utf-8")
    assert [r["k"] for r in pr.load(str(path))] == ["a", "b"]
    assert pr.duration(pr.load(str(path))) == 2.0


def test_catalog_changes_count_keys_and_causes():
    records = [
        {"k": "trigger", "t": 1.0, "src": "extensions.changed",
         "diff": {"changed": {"toolbar/X/@b": ["description"]}, "bars": {"added": [], "removed": []}},
         "causes": ["ActionAdded QToolBar#X"]},
        {"k": "trigger", "t": 2.0, "src": "extensions.changed",
         "diff": {"changed": {"toolbar/X/@b": {"description": ["a", "b"]}}, "added": ["m/@n"]},
         "causes": ["ActionAdded QToolBar#X", "ChildAdded QDockWidget#D"]},
        {"k": "trigger", "t": 3.0, "src": "arrangements.changed"},
    ]
    entries, causes = pr.catalog_changes(records)
    assert entries == {"changed toolbar/X/@b (description)": 2, "bars": 1, "added m/@n": 1}
    assert causes == {"ActionAdded QToolBar#X": 2, "ChildAdded QDockWidget#D": 1}
    records += [{"k": "func", "t": 0.9, "name": "RibbonPlugin._rebuild", "ms": 100.0, "did": True},
                {"k": "func", "t": 2.5, "name": "RibbonPlugin._rebuild", "ms": 100.0, "did": True}]
    text = pr.report(records)
    assert "What changed in the extension catalog" in text and "2 x  changed toolbar/X/@b (description)" in text
    assert "Events before these scans:" in text
