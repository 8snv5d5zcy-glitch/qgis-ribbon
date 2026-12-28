"""Tastenkürzel als Tabelle: Schreibweise, Konflikte, Filter (ohne QGIS)."""
from qgis_ribbon.core import shortcut_table as st
from qgis_ribbon.core.shortcut_table import Entry


def test_normalize_unifies_spelling_and_order():
    assert st.normalize("shift+ctrl+s") == "Ctrl+Shift+S"
    assert st.normalize("Strg+Umschalt+Entf") == "Ctrl+Shift+Del"
    assert st.normalize("ctrl+k, ctrl+c") == "Ctrl+K, Ctrl+C"
    assert st.normalize("f5") == "F5"
    assert st.normalize("Ctrl+,") == "Ctrl+,"
    assert st.normalize("Ctrl++") == "Ctrl++"
    assert st.normalize("p") == "P"
    assert st.normalize("") == "" and st.normalize(None) == ""
    assert st.normalize("Hyper+X") is None


def test_single_key_and_reserved():
    assert st.single_key("P") and st.single_key("Shift+P")
    assert not st.single_key("Ctrl+P") and not st.single_key("") and not st.single_key("Alt+P")
    assert st.reserved("Ctrl+Q", mac=True) and not st.reserved("Ctrl+Q")
    assert st.reserved("alt+f4")


def E(key, seq, window=st.WINDOW_MAIN, context="", **kw):
    return Entry(key=key, label=kw.pop("label", key), sequence=seq, window=window, context=context, **kw)


def test_conflicts_by_window_context_and_prefix():
    entries = [E("a", "Ctrl+S"), E("b", "ctrl+s"), E("c", "P", context=st.CONTEXT_GEOREF), E("d", "P"),
               E("e", "Ctrl+S", window=st.WINDOW_LAYOUT), E("f", "Ctrl+K"), E("g", "Ctrl+K, Ctrl+C"),
               E("h", "W", context=st.CONTEXT_GEOREF), E("i", "W", context="other"), E("j", "")]
    found = st.conflicts(entries)
    assert found["a"] == [("b", st.HARD)] and found["b"] == [("a", st.HARD)]
    assert found["c"] == [("d", st.CONTEXT)]
    assert "e" not in found                        # anderes Fenster
    assert found["f"] == [("g", st.HARD)]          # Folge beginnt mit einem anderen Kürzel
    assert "h" not in found and "j" not in found   # verschiedene Kontexte, ohne Kürzel
    assert st.worst(found["c"]) == st.CONTEXT and st.worst(found["a"] + found["c"]) == st.HARD


def test_clashes_with_names_the_entries_a_new_key_would_hit():
    entries = [E("a", "Ctrl+S", label="Save"), E("b", "")]
    hits = st.clashes_with(entries, "b", "Ctrl+S")
    assert [(e.label, level) for e, level in hits] == [("Save", st.HARD)]
    assert st.clashes_with(entries, "a", "Ctrl+S") == []      # mit sich selbst nie


def test_filter_and_search():
    entries = [E("a", "Ctrl+S", label="Projekt speichern", place="Projekt › Speichern"),
               E("b", "", label="Löschen"), E("c", "P", label="Passpunkt", default="P", place="Georef › Punkte"),
               E("d", "Ctrl+D", label="Duplizieren", default="Ctrl+Shift+D", owner="Value Tool")]
    found = st.conflicts(entries)
    assert [e.key for e in st.filtered(entries, "strg+s")] == ["a"]
    assert [e.key for e in st.filtered(entries, "loschen")] == ["b"]
    assert [e.key for e in st.filtered(entries, "value")] == ["d"]
    assert [e.key for e in st.filtered(entries, show=st.SHOW_ASSIGNED)] == ["a", "c", "d"]
    assert [e.key for e in st.filtered(entries, show=st.SHOW_RIBBON)] == ["a", "c"]
    assert [e.key for e in st.filtered(entries, show=st.SHOW_CHANGED)] == ["a", "d"]
    assert st.filtered(entries, show=st.SHOW_CONFLICTS, found=found) == []
    assert [e.key for e in sorted(entries, key=st.sort_key)] == ["d", "c", "a", "b"]


def test_with_changes_and_check():
    entries = [E("a", "Ctrl+S", label="Save"), E("b", ""), E("c", "P", context=st.CONTEXT_GEOREF)]
    changed = st.with_changes(entries, {"b": "ctrl+e", "a": ""})
    assert [(e.key, e.sequence) for e in changed] == [("a", ""), ("b", "Ctrl+E"), ("c", "P")]
    error, hits, hint = st.check(entries, "b", "Ctrl+S")
    assert error is None and [(e.key, lvl) for e, lvl in hits] == [("a", st.HARD)] and hint is None
    error, hits, hint = st.check(entries, "b", "P")
    assert [(e.key, lvl) for e, lvl in hits] == [("c", st.CONTEXT)] and hint
    assert st.check(entries, "b", "Ctrl+Q", mac=True)[0]
    assert st.check(entries, "b", "Hyper+X")[0]
    assert st.check(entries, "b", "") == (None, [], None)


def test_changed_map_and_differences():
    entries = [E("a", "Ctrl+S", default="Ctrl+S"), E("b", "Ctrl+E", default=""), E("c", "", default="F5")]
    assert st.changed_map(entries) == {"b": "Ctrl+E", "c": ""}
    diff = st.differences(entries, {"a": "Ctrl+Shift+S", "x": "F9"})
    assert [(e.key, now, then) for e, now, then in diff] == [("a", "Ctrl+S", "Ctrl+Shift+S"),
                                                             ("b", "Ctrl+E", ""), ("c", "", "F5")]
    assert st.differences(entries, st.changed_map(entries)) == []


def test_xml_round_trip_and_qgis_files():
    entries = [E("shortcuts/mActionSave", "Ctrl+S", label="Save & <close>", default="Ctrl+S"),
               E("shortcuts/mActionX", "Ctrl+E", label="X")]
    text = st.to_xml(entries, "de_DE")
    assert text.startswith("<!DOCTYPE shortcuts>") and 'locale="de_DE"' in text
    assert st.from_xml(text) == [("shortcuts/mActionSave", "Save & <close>", "Ctrl+S"),
                                 ("shortcuts/mActionX", "X", "Ctrl+E")]
    assert [k for k, _n, _s in st.from_xml(st.to_xml(entries, changed_only=True))] == ["shortcuts/mActionX"]
    qgis = ('<?xml version="1.0"?>\n<!DOCTYPE shortcuts>\n<qgsshortcuts version="1.0" locale="de_DE">\n'
            '    <action name="mActionSave" shortcut="Strg+Umschalt+S"/>\n'
            '    <action name="kaputt" shortcut="Hyper+X"/>\n</qgsshortcuts>\n')
    assert st.from_xml(qgis) == [("mActionSave", "mActionSave", "Ctrl+Shift+S")]
    import pytest
    with pytest.raises(st.XmlError):
        st.from_xml("<andere/>")
    with pytest.raises(st.XmlError):
        st.from_xml("kein xml")


def test_plan_import_frees_taken_keys_and_reports_unknown():
    entries = [E("s/a", "Ctrl+S"), E("s/b", ""), E("s/c", "F5")]
    changes, unknown = st.plan_import(entries, [("s/b", "B", "Ctrl+S"), ("s/z", "Zett", "F2"),
                                                ("old", "old", "F6")], keys_of={"old": "s/c"})
    assert changes == {"s/b": "Ctrl+S", "s/c": "F6", "s/a": ""}
    assert unknown == ["Zett"]
