"""Zuletzt verwendet: Reihenfolge, Höchstzahl, Doppelte, verschwundene Einträge."""
from types import SimpleNamespace

from qgis_ribbon.core.search import ACTION_MARK, RECENT_LIMIT, Entry, entry_key, recent_entries, remember


def cmd(cid):
    return SimpleNamespace(id=cid)


def test_remember_puts_newest_first_without_duplicates():
    recent = []
    for k in ("a", "b", "c", "b"):
        recent = remember(recent, k)
    assert recent == ["b", "c", "a"]
    assert remember(recent, "") == recent


def test_remember_keeps_at_most_eight():
    recent = []
    for i in range(12):
        recent = remember(recent, "c%d" % i)
    assert len(recent) == RECENT_LIMIT == 8
    assert recent[0] == "c11" and recent[-1] == "c4"


def test_entry_keys():
    assert entry_key(Entry("Puffer", (cmd("puffer"), "analyse"))) == "puffer"
    action = Entry("Neu", object(), path="QGIS: Projekt", ribbon=False)
    assert entry_key(action) == ACTION_MARK + "QGIS: Projekt › Neu"


def test_recent_entries_in_order_and_skips_missing_and_orphans():
    a = Entry("A", (cmd("a"), "karte"))
    a_pool = Entry("A", (cmd("a"), None))
    b = Entry("B", (cmd("b"), "karte"))
    orphan = Entry("O", (cmd("plugin:weg"), "erweiterungen"))
    entries = [a, b, orphan, a_pool]
    hits = recent_entries(["b", "geloescht", "plugin:weg", "a"], entries, skip=lambda e: e is orphan)
    assert hits == [b, a]           # erster Eintrag je Befehl (mit Ort vor Befehlsvorrat)
