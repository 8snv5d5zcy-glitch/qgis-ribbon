from qgis_ribbon.core.table_nav import ZoomSettings, plan, step_row, with_margin


def test_margin_grows_each_side():
    assert with_margin((0, 0, 100, 50), 10) == (-10, -5, 110, 55)
    assert with_margin((0, 0, 100, 50), 0) == (0, 0, 100, 50)
    assert with_margin((0, 0, 100, 50), -5) == (0, 0, 100, 50)


def test_extent_with_margin_and_min_scale():
    kind, ext, limit = plan((0, 0, 100, 100), ZoomSettings(margin=20, min_scale=1000), 5000)
    assert kind == "extent" and ext == (-20, -20, 120, 120) and limit == 1000


def test_fixed_scale_centres():
    assert plan((0, 0, 100, 50), ZoomSettings(fixed_scale=2500), 9000) == ("scale", (50, 25), 2500)


def test_point_keeps_scale_but_not_closer_than_limit():
    assert plan((5, 5, 5, 5), ZoomSettings(min_scale=500), 10000) == ("scale", (5, 5), 10000)
    assert plan((5, 5, 5, 5), ZoomSettings(min_scale=500), 100) == ("scale", (5, 5), 500)
    assert plan((5, 5, 5, 5), ZoomSettings(min_scale=0), 100) == ("scale", (5, 5), 100)


def test_straight_line_gets_square_extent():
    kind, ext, _ = plan((0, 0, 0, 100), ZoomSettings(margin=0), 1000)
    assert kind == "extent" and ext == (-50, 0, 50, 100)


def test_step_row():
    assert step_row(0, 5, 1) == 1
    assert step_row(4, 5, 1) is None
    assert step_row(0, 5, -1) is None
    assert step_row(None, 5, 1) == 0
    assert step_row(-1, 5, -1) == 4
    assert step_row(2, 0, 1) is None
