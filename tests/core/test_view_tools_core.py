"""Werkzeuge in zusätzlichen Kartenansichten: Zuordnung und Einheiten."""

from qgis_ribbon.core import view_tools as core


def test_core_kinds_and_parts():
    assert core.kind_for_action("mActionIdentify") == core.IDENTIFY
    assert core.kind_for_action("mActionSelectPolygon") == core.SELECT
    assert core.kind_for_action("mActionMeasureArea") == core.MEASURE_AREA
    assert core.kind_for_action("mActionAddFeature") is None
    assert core.kind_for_action(None) is None
    assert core.is_click((10, 10), (12, 9)) and not core.is_click((10, 10), (20, 10))
    assert core.length_parts(999.0) == (999.0, 2, "m")
    assert core.length_parts(1500.0) == (1.5, 3, "km")
    assert core.area_parts(5000.0) == (5000.0, 1, "m²")
    assert core.area_parts(2500000.0) == (2.5, 3, "km²")
