import io
import os
import re
import sys

import pytest

from qgis_ribbon.core import config_loader
from qgis_ribbon.core import icons

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


@pytest.fixture(scope="module")
def ribbon():
    return config_loader.load()


@pytest.fixture(scope="module")
def shipped(ribbon):
    # Die Motive gelten auch für den Ribbon im Layout-Fenster
    return icons.load(command_ids=set(ribbon.commands) | set(config_loader.load(config_loader.LAYOUT_CONFIG).commands))


def test_every_command_has_a_motif(ribbon, shipped):
    assert set(ribbon.commands) - set(shipped.commands) == set()


def test_menus_without_command_have_a_motif(ribbon, shipped):
    from qgis_ribbon.core.model import Menu, SubMenu

    labels = set()

    def walk(items):
        for it in items:
            if isinstance(it, SubMenu):
                labels.add(it.label)
                walk(it.items)

    for tab in ribbon.tabs:
        for group in tab.groups:
            for el in group.elements:
                if isinstance(el, Menu):
                    labels.add(el.label)
                    walk(el.items)
    assert labels - set(shipped.menus) == set()


def test_ui_symbols(shipped):
    for name in ("launcher", "suchen", "minimieren", "anheften"):
        assert shipped.for_ui(name) in shipped.motifs



def test_runtime_motifs_per_provider(shipped):
    """Eigene Skripte ohne eigenes Icon: eigenes Motiv; Modelle und QGIS-Werkzeuge: keins."""
    assert shipped.for_provider("script") == "skript_werkzeug" in shipped.motifs
    assert shipped.for_provider("model") is None and shipped.for_provider("native") is None


def test_check_runtime_section():
    good = {"motive": {"gut": {"k": ['<path d="M0 0h1"/>']}}}
    assert icons.check(dict(good, laufzeit={"script": "gut"})) == []
    errors = "\n".join(icons.check(dict(good, laufzeit={"script": "fehlt", "Mein Anbieter": "gut"})))
    assert "laufzeit: script" in errors and "'fehlt'" in errors
    assert "'Mein Anbieter'" in errors


def test_qgis_icons_of_the_layer_panel(shipped):
    """Leiste des Layer-Bedienfelds: QGIS-Theme-Icon -> Motiv; das Auge ist auch „Kartenthema“."""
    for path in ("/propertyicons/symbology.svg", "/mActionAddGroup.svg", "/mActionShowAllLayers.svg",
                 "/mActionFilter2.svg", "/mIconExpressionFilter.svg", "/mActionExpandTree.svg",
                 "/mActionCollapseTree.svg", "/mActionRemoveLayer.svg"):
        assert shipped.for_qgis_icon(path) in shipped.motifs, path
    assert shipped.for_qgis_icon("/mActionShowAllLayers.svg") == shipped.for_command("kartenthema_galerie")
    assert shipped.for_qgis_icon("/mActionUnbekannt.svg") is None


def test_check_qgis_section():
    good = {"motive": {"gut": {"k": ['<path d="M0 0h1"/>']}}}
    assert icons.check(dict(good, qgis={"/mActionAddGroup.svg": "gut"})) == []
    errors = "\n".join(icons.check(dict(good, qgis={"mActionAddGroup": "gut", "/x.svg": "fehlt"})))
    assert "'mActionAddGroup'" in errors and "'fehlt'" in errors

def test_svg_has_colors_only_from_arguments(shipped):
    motif = shipped.motifs[shipped.for_command("puffer")]
    text = icons.svg(motif, "#111111", "#222222", "#333333")
    colors = set(re.findall(r"#[0-9A-Fa-f]{6}", text))
    assert colors == {"#111111", "#222222", "#333333"}
    assert "fill-opacity" in text
    # gesperrt: keine Fläche
    assert "#333333" not in icons.svg(motif, "#111111", "#222222", None)


def test_check_finds_errors():
    data = {
        "motive": {
            "gut": {"k": ['<path d="M0 0h1"/>']},
            "Farbe": {"k": ['<path d="M0 0" stroke="#ff0000"/>']},
            "leer": {"f": ['<rect x="1" y="1" width="2" height="2"/>']},
            "skript": {"k": ["<script>alert(1)</script>"]},
        },
        "befehle": {"x": "fehlt", "unbekannt": "gut"},
    }
    errors = icons.check(data, command_ids={"x"})
    text = "\n".join(errors)
    assert "Motivname ungültig: 'Farbe'" in text
    assert "Farbe oder Stil" in text
    assert "Motiv leer: keine Kontur" in text
    assert "Element ungültig" in text
    assert "unbekanntes Motiv 'fehlt'" in text
    assert "unbekannter Befehl 'unbekannt'" in text
    with pytest.raises(icons.IconError):
        icons.parse(data)


def test_shipped_file_matches_generator(tmp_path):
    """Die eingecheckte YAML-Datei ist das Ergebnis von tools/kontur_icons.py."""
    sys.path.insert(0, os.path.join(ROOT, "tools"))
    try:
        import kontur_icons
    finally:
        sys.path.pop(0)
    out = tmp_path / "kontur.yaml"
    kontur_icons.write(str(out))
    with io.open(icons.DEFAULT_ICONS, encoding="utf-8") as fh:
        assert out.read_text(encoding="utf-8") == fh.read()

