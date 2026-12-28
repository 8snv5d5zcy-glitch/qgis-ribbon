"""Layout-Reiter: Nachfolger und Reihenfolge."""

from qgis_ribbon.features.layout_tabs import core


def test_core_neighbor_and_moved():
    assert core.neighbor(1, 0) is None
    assert core.neighbor(3, 0) == 0 and core.neighbor(3, 1) == 1 and core.neighbor(3, 2) == 1
    assert core.neighbor(3, 5) is None
    assert core.moved(["a", "b", "c"], 0, 2) == ["b", "c", "a"]
    assert core.moved(["a", "b"], 0, 9) == ["a", "b"]
