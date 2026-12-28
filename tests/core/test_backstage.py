from qgis_ribbon.core import backstage as bs
from qgis_ribbon.core.model import BackstagePage


def entry(path, title="", pinned=False, **kw):
    return bs.RecentEntry(path=path, title=title, pinned=pinned, **kw)


def test_name_prefers_title_then_file_name():
    assert entry("C:/a/b/karte.qgz", "Mein Projekt").name == "Mein Projekt"
    assert entry("C:/a/b/karte.qgz", "  ").name == "karte"
    assert entry("C:/a/b/karte.qgz").folder == "C:/a/b"


def test_sort_puts_pinned_first_and_keeps_order():
    items = [entry("1"), entry("2", pinned=True), entry("3"), entry("4", pinned=True)]
    assert [e.path for e in bs.sort_entries(items)] == ["2", "4", "1", "3"]


def test_filter_needs_all_words_in_name_or_path():
    items = [entry("C:/Daten/Wald/karte.qgz", "Waldkarte"), entry("D:/x/stadt.qgz", "Stadt")]
    assert [e.name for e in bs.filter_entries(items, "wald")] == ["Waldkarte"]
    assert [e.name for e in bs.filter_entries(items, "daten karte")] == ["Waldkarte"]
    assert [e.name for e in bs.filter_entries(items, "D:\\x")] == ["Stadt"]
    assert len(bs.filter_entries(items, "  ")) == 2
    assert bs.filter_entries(items, "gibtesnicht") == []


def test_visible_entries_limits_after_sorting():
    items = [entry(str(i), pinned=(i == 59)) for i in range(60)]
    shown = bs.visible_entries(items, limit=5)
    assert [e.path for e in shown] == ["59", "0", "1", "2", "3"]
    assert len(bs.visible_entries(items)) == bs.MAX_RECENT


def pages():
    return [BackstagePage("start", "Start"), BackstagePage("vorlagen", "Vorlagen")]


def test_state_opens_and_closes():
    s = bs.BackstageState(pages())
    assert s.current == "start" and not s.is_open
    assert s.close() is False
    s.open()
    assert s.is_open and s.close() is True and not s.is_open


def test_state_toggle_and_select():
    s = bs.BackstageState(pages(), first="vorlagen")
    assert s.current == "vorlagen"
    assert s.toggle() is True and s.toggle() is False
    assert s.select("start") and s.current == "start"
    assert not s.select("fehlt") and s.current == "start"
    s.open(page="vorlagen")
    assert s.current == "vorlagen"
    s.open(page="fehlt")
    assert s.current == "vorlagen"


def test_state_without_pages():
    s = bs.BackstageState([])
    assert s.current is None and not s.select("x")


def test_day_label_today_yesterday_and_date():
    from datetime import date, datetime
    today = date(2026, 11, 20)

    def stamp(d):
        return datetime(d.year, d.month, d.day, 12).timestamp()
    assert bs.day_label(stamp(today), today) == ("today", "2026-11-20")
    assert bs.day_label(stamp(date(2026, 11, 19)), today) == ("yesterday", "2026-11-19")
    assert bs.day_label(stamp(date(2026, 10, 1)), today) == ("date", "2026-10-01")
    assert bs.day_label(None, today) is None
    assert bs.day_label(1e30, today) is None


def test_file_info_reports_missing_and_present(tmp_path):
    f = tmp_path / "a.qgz"
    f.write_text("x")
    ok, mtime = bs.file_info(str(f))
    assert ok and mtime > 0
    assert bs.file_info(str(tmp_path / "gibt_es_nicht.qgz")) == (False, None)


def test_without_and_with_pin_treat_slashes_alike():
    items = [bs.RecentEntry("C:/a/x.qgz", "X"), bs.RecentEntry("C:/a/y.qgz", "Y")]
    assert [e.path for e in bs.without(items, "C:\\a\\x.qgz")] == ["C:/a/y.qgz"]
    pinned = bs.with_pin(items, "C:\\a\\y.qgz", True)
    assert [e.pinned for e in pinned] == [False, True]
    assert [e.path for e in bs.visible_entries(pinned)] == ["C:/a/y.qgz", "C:/a/x.qgz"]


def test_template_name_from_file_name():
    assert bs.template_name("C:/t/Wald_Karte.qgz") == "Wald Karte"


def test_visible_entries_budget_with_many_entries():
    import time
    items = [bs.RecentEntry("C:/Daten/p%d.qgz" % i, "Projekt %d" % i, pinned=i % 50 == 0) for i in range(5000)]
    t0 = time.perf_counter()
    shown = bs.visible_entries(items, "projekt 4")
    assert time.perf_counter() - t0 < 0.5
    assert len(shown) == bs.MAX_RECENT
