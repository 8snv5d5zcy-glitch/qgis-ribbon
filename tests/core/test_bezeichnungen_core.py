"""Beschriftung der Befehle: Ribbon-Name, QGIS-Name oder gekürzter QGIS-Name (ohne QGIS)."""
import os

import yaml

from qgis_ribbon.core import config_loader, labels
from qgis_ribbon.kit import i18n

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
YAML = os.path.join(ROOT, "qgis_ribbon", "config", "ribbon_arcgis.yaml")


def test_shown_follows_the_mode_and_falls_back():
    assert labels.shown("Verschieben", "Karte verschieben", "Pan", "ribbon") == "Verschieben"
    assert labels.shown("Verschieben", "Karte verschieben", "Pan", "qgis") == "Karte verschieben"
    assert labels.shown("Verschieben", "Karte verschieben", "Pan", "qgis_short") == "Pan"
    # ohne Kurzform der QGIS-Name, ohne QGIS-Gegenstück der Ribbon-Name
    assert labels.shown("Verschieben", "Karte verschieben", None, "qgis_short") == "Karte verschieben"
    assert labels.shown("Deckkraft", None, None, "qgis") == "Deckkraft"
    assert labels.shown("Deckkraft", "", "x", "qgis_short") == "Deckkraft"
    # unbekannter Modus: Standard
    assert labels.normalize("kaputt") == labels.DEFAULT == "ribbon"
    assert labels.shown("A", "B", None, "kaputt") == "A"
    assert set(labels.mode_labels()) == set(labels.MODES)


def test_tooltip_lines_name_only_what_the_button_does_not_show():
    i18n.set_language("en")
    try:
        assert labels.tooltip_lines("Verschieben", "Verschieben", "Karte verschieben") == ["QGIS: Karte verschieben"]
        assert labels.tooltip_lines("Karte verschieben", "Verschieben", "Karte verschieben") == ["Ribbon: Verschieben"]
        assert labels.tooltip_lines("Pan", "Verschieben", "Karte verschieben") == [
            "QGIS: Karte verschieben", "Ribbon: Verschieben"]
        assert labels.tooltip_lines("Gleich", "Gleich", "Gleich") == []
        assert labels.tooltip_lines("Deckkraft", "Deckkraft", None) == []
    finally:
        i18n.set_language("de")


DEFINITION = {
    "version": 1,
    "commands": {
        "kurz": {"label": "Kurz", "source": {"type": "qgis_action", "object_name": "a"}},
        "lang": {"label": "Mittel", "qgis_short": "Kurzform", "source": {"type": "qgis_action", "object_name": "b"}},
        "ohne": {"label": "Ohne QGIS", "source": {"type": "custom", "id": "ribbon.deckkraft"}, "kind": "control"},
        "klein": {"label": "Klein", "source": {"type": "qgis_action", "object_name": "c"}},
    },
    "tabs": [{"id": "t", "label": "T", "groups": [{"id": "g", "label": "G", "items": [
        {"command": "kurz"}, {"command": "lang"}, {"command": "klein", "size": "small"}]}]}],
}


def test_long_ids_compare_with_the_widest_ribbon_label_of_the_size():
    ribbon = config_loader.parse(DEFINITION)
    names = {"kurz": "Kurz", "lang": "Ein sehr langer QGIS-Name", "klein": "Ein noch viel längerer Name"}

    def qgis_text(cmd):
        return names.get(cmd.id)

    def width(size, text):
        return len(text)
    placed = labels.placed(ribbon)
    assert {cid: sizes for cid, (_c, sizes) in placed.items()} == {"kurz": {"large"}, "lang": {"large"}}
    assert labels.long_ids(ribbon, qgis_text, width, "ribbon") == []
    assert labels.long_ids(ribbon, qgis_text, width, "qgis") == ["lang"]   # klein: ohne Beschriftung
    assert labels.long_ids(ribbon, qgis_text, width, "qgis_short") == ["lang"]   # „Kurzform“ > „Mittel“


def test_short_forms_are_translated():
    with open(YAML, encoding="utf-8") as fh:
        raw = yaml.safe_load(fh)
    shorts = {cid: c["qgis_short"] for cid, c in raw["commands"].items() if "qgis_short" in c}
    assert len(shorts) >= 10
    catalog = i18n.load_catalog("de")
    assert [cid for cid, text in shorts.items() if text not in catalog] == []
