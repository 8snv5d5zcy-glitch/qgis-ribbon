"""Bau der Einzel-Plugins ohne QGIS: Inhalt, Einfuhren, Metadaten, Katalog."""
import json
import os
import sys
import zipfile

import pytest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import build_features  # noqa: E402

with open(os.path.join(ROOT, "packaging", "plugins.json"), encoding="utf-8") as fh:
    ENTRIES = json.load(fh)["plugins"]


@pytest.mark.parametrize("entry", ENTRIES, ids=[e["id"] for e in ENTRIES])
def test_zip_is_complete_and_self_contained(entry, tmp_path):
    path = build_features.build(entry, str(tmp_path))
    with zipfile.ZipFile(path) as zf:
        names = set(zf.namelist())
    top = entry["id"] + "/"
    for needed in ("__init__.py", "plugin.py", "feature_def.py", "metadata.txt", "icon.png", "LICENSE",
                   "kit/__init__.py", "kit/claims.py", "features/%s/feature.py" % entry["feature"],
                   "i18n/de.json", "config/themes/kontur.yaml"):
        assert top + needed in names, needed
    assert not [n for n in names if "/core/" in n or "/ui/" in n or "/qgis_integration/" in n]
    other = [e for e in ENTRIES if e is not entry]
    for e in other:
        assert not [n for n in names if "features/%s/" % e["feature"] in n]


def test_features_do_not_reach_into_the_ribbon():
    """Die Quelle von ``kit/`` und ``features/`` im Gesamtplugin gilt dieselbe Regel wie im ZIP."""
    src = os.path.join(ROOT, "qgis_ribbon")
    problems = []
    for part in ("kit", "features"):
        for base, _dirs, files in os.walk(os.path.join(src, part)):
            for name in files:
                if name.endswith(".py"):
                    problems += [p for p in build_features.import_problems(os.path.join(base, name), src)]
    assert problems == []


def test_catalog_has_german_texts(tmp_path):
    entry = ENTRIES[0]
    path = build_features.build(entry, str(tmp_path))
    with zipfile.ZipFile(path) as zf:
        catalog = json.loads(zf.read(entry["id"] + "/i18n/de.json").decode("utf-8"))
    assert catalog and all(isinstance(v, str) for v in catalog.values())
