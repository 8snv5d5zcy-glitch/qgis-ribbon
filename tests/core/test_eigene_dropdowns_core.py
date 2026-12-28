"""Eigene Dropdowns aus dem Editor: Split, Menü und Galerie aus einem einzelnen Button."""
import copy
import json
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

from qgis_ribbon.core import config_loader, customization as cz  # noqa: E402
from qgis_ribbon.core.editor import EditError, Editor, Place  # noqa: E402
from qgis_ribbon.core.model import CommandRef, Menu, Split, iter_commands  # noqa: E402

from test_editor import DEFINITION  # noqa: E402

PUFFER = Place("analyse", 0, 0)


@pytest.fixture
def base():
    return config_loader.parse(copy.deepcopy(DEFINITION))


def group(b, arr, tab_id="analyse"):
    eff = cz.apply(b, arr)
    return eff.tab(tab_id).groups[0]


def roundtrip(arr, b):
    data = json.loads(json.dumps(cz.to_dict(arr, b)))
    again, warnings = cz.from_dict(data, b)
    assert not warnings
    return again, data


def test_split_from_single_button(base):
    e = Editor(base, cz.standard(base))
    e.make_dropdown(PUFFER, "split")
    item = e.item(PUFFER)
    assert item.own.form == "split" and item.own.command == "puffer" and item.own.items == []
    # Ohne Einträge bleibt es ein einfacher Button
    assert isinstance(group(base, e.arr).elements[0], CommandRef)
    target = cz.dropdown_of(base, item)
    assert target == ("own", item.own.id)
    assert e.can_add_to_dropdown(target, "puffer")            # Hauptbefehl schon da
    e.add_to_dropdown(target, "zoomen")
    e.add_to_dropdown(target, "rechteck")
    el = group(base, e.arr).elements[0]
    assert isinstance(el, Split) and el.command.id == "puffer"
    assert [c.id for c in el.items] == ["zoomen", "rechteck"]
    assert e.dropdown_label(target) == "Puffer"
    assert e.can_add_to_dropdown(target, "deckkraft")         # Steuerelement nicht
    e.undo()
    e.undo()
    e.undo()
    assert not e.dirty


def test_menu_and_gallery_with_own_label_icon_and_columns(base):
    e = Editor(base, cz.standard(base))
    e.make_dropdown(PUFFER, "menu")
    own_id = e.item(PUFFER).own.id
    target = ("own", own_id)
    e.add_to_dropdown(target, "zoomen")
    e.rename_dropdown(PUFFER, "Meine Werkzeuge")
    e.set_dropdown_icon(PUFFER, "zoomen")
    el = group(base, e.arr).elements[0]
    assert isinstance(el, Menu) and el.label == "Meine Werkzeuge"
    assert el.icon == "cmd:zoomen" and el.key == "own:" + own_id
    assert [c.id for c in el.items] == ["puffer", "zoomen"]
    with pytest.raises(EditError):
        e.set_dropdown_icon(PUFFER, "rechteck")              # kein Eintrag
    with pytest.raises(EditError):
        e.rename_dropdown(PUFFER, "  ")
    # Galerie: Kacheln im Dropdown
    e.make_dropdown(PUFFER, "gallery")
    e.set_dropdown_columns(PUFFER, 3)
    el = group(base, e.arr).elements[0]
    assert isinstance(el, CommandRef) and el.command.id == cz.OWN_GALLERY_PREFIX + own_id
    gal = el.command
    assert gal.label == "Meine Werkzeuge" and gal.gallery.display == "dropdown" and gal.gallery.columns == 3
    assert [c.id for c in gal.gallery.items] == ["puffer", "zoomen"]
    assert gal.source.get("icon_from") == "zoomen"
    assert gal.id in cz.apply(base, e.arr).commands          # für Suche und Auflösen
    with pytest.raises(EditError):
        e.set_dropdown_columns(PUFFER, 9)
    # Zurück zum Split: Hauptbefehl ist der Eintrag mit dem Icon
    e.make_dropdown(PUFFER, "split")
    el = group(base, e.arr).elements[0]
    assert isinstance(el, Split) and el.command.id == "zoomen" and [c.id for c in el.items] == ["puffer"]


def test_dropdown_content_needs_one_item(base):
    e = Editor(base, cz.standard(base))
    e.make_dropdown(PUFFER, "menu")
    target = cz.dropdown_of(base, e.item(PUFFER))
    with pytest.raises(EditError):
        e.set_dropdown(target, [])
    e.make_dropdown(PUFFER, "split")
    target = cz.dropdown_of(base, e.item(PUFFER))
    with pytest.raises(EditError):
        e.set_dropdown(target, ["puffer"])    # nur der Hauptbefehl: leer
    e.set_dropdown(target, ["zoomen"])
    assert e.dropdown_ids(target) == ["zoomen"]


def test_dropping_onto_single_button_combines_in_one_step(base):
    e = Editor(base, cz.standard(base))
    e.insert_command("analyse", 0, 1, "zoomen")
    place = e.combine(Place("analyse", 0, 1), "split", "puffer", src=PUFFER)
    assert place == PUFFER
    items = cz.group_items(base, e.arr.tab("analyse").groups[0])
    assert len(items) == 1 and items[0].own.command == "zoomen" and items[0].own.items == ["puffer"]
    e.undo()
    assert len(cz.group_items(base, e.arr.tab("analyse").groups[0])) == 2
    e.combine(PUFFER, "gallery", "rechteck")
    own = e.item(PUFFER).own
    assert own.form == "gallery" and own.items == ["puffer", "rechteck"] and own.label == "Puffer"
    with pytest.raises(EditError):
        e.combine(Place("analyse", 0, 1), "menu", "zoomen")


def test_only_single_buttons_become_dropdowns(base):
    e = Editor(base, cz.standard(base))
    with pytest.raises(EditError):
        e.make_dropdown(Place("karte", 1, 0), "menu")         # Split der Definition
    with pytest.raises(EditError):
        e.make_dropdown(Place("vektor", 0, 0), "split")       # Steuerelement
    assert not e.dirty


def test_unmake_dropdown_keeps_items_as_buttons(base):
    e = Editor(base, cz.standard(base))
    e.make_dropdown(PUFFER, "menu")
    target = cz.dropdown_of(base, e.item(PUFFER))
    e.add_to_dropdown(target, "zoomen")
    e.add_to_dropdown(target, "rechteck")
    e.set_dropdown_icon(PUFFER, "zoomen")
    e.unmake_dropdown(PUFFER)
    ids = [i.command for i in cz.group_items(base, e.arr.tab("analyse").groups[0])]
    assert ids == ["zoomen", "puffer", "rechteck"]
    e.undo()
    e.unmake_dropdown(PUFFER, keep_items=False)
    assert [i.command for i in cz.group_items(base, e.arr.tab("analyse").groups[0])] == ["zoomen"]


def test_move_single_button_into_own_dropdown(base):
    e = Editor(base, cz.standard(base))
    e.insert_command("analyse", 0, 1, "zoomen")
    e.make_dropdown(Place("analyse", 0, 1), "split")
    target = cz.dropdown_of(base, e.item(Place("analyse", 0, 1)))
    e.move_into_dropdown(PUFFER, target)
    items = cz.group_items(base, e.arr.tab("analyse").groups[0])
    assert len(items) == 1 and items[0].own.command == "zoomen" and items[0].own.items == ["puffer"]
    with pytest.raises(EditError):
        e.move_into_dropdown(Place("analyse", 0, 0), target)   # sich selbst nicht


def test_saved_and_read_again_also_in_bundle(base):
    e = Editor(base, cz.standard(base))
    e.make_dropdown(PUFFER, "gallery")
    target = cz.dropdown_of(base, e.item(PUFFER))
    e.add_to_dropdown(target, "zoomen")
    e.set_dropdown_columns(PUFFER, 2)
    again, data = roundtrip(e.arr, base)
    own = data["tabs"][1]["groups"][0]["items"][0]["own"]
    assert own == {"id": "1", "form": "gallery", "items": ["puffer", "zoomen"], "label": "Puffer",
                   "icon": "puffer", "columns": 2}
    assert again == e.arr
    bundle = cz.read_bundle(json.loads(json.dumps(cz.make_bundle(data))))
    arr2, warnings = cz.from_dict(bundle.layout, base)
    assert not warnings and cz.to_dict(arr2, base) == data


def test_unknown_entries_are_dropped_with_warning(base):
    data = {"tabs": [{"tab": "karte"}, {"tab": "analyse", "groups": [{"group": "analyse/werkzeuge", "items": [
        {"own": {"id": "1", "form": "menu", "items": ["weg", "puffer"]}, "size": "large"},
        {"own": {"id": "1", "form": "menu", "items": ["weg"]}, "size": "large"},
        {"own": {"id": "x", "form": "kreis", "items": ["puffer"]}}]}]}]}
    arr, warnings = cz.from_dict(data, base)
    items = arr.tab("analyse").groups[0].items
    assert len(items) == 1 and items[0].own.items == ["puffer"]
    assert len(warnings) == 4   # zweimal „weg“, zwei unbrauchbare Dropdowns


def test_copies_get_their_own_id_and_removed_commands_leave(base):
    e = Editor(base, cz.standard(base))
    e.make_dropdown(PUFFER, "menu")
    item = e.item(PUFFER)
    e.add_to_dropdown(cz.dropdown_of(base, item), "zoomen")
    e.insert_item("karte", 0, 0, e.item(PUFFER))
    ids = [i.own.id for _t, _g, i in cz.iter_own(e.arr)]
    assert len(set(ids)) == 2
    e.run("weg", lambda: cz.set_dropdown_ids(e.arr, base, ("own", ids[0]), ["zoomen"]))
    from qgis_ribbon.core.editor import remove_commands
    remove_commands(e.arr, base, None, ["zoomen"])
    assert [i.own.id for _t, _g, i in cz.iter_own(e.arr)] == [ids[1]]   # leeres Menü fällt weg
    assert "zoomen" not in {c.id for c in iter_commands(cz.apply(base, e.arr).tabs[1])}


def test_copies_of_several_dropdowns_get_distinct_ids(base):
    e = Editor(base, cz.standard(base))
    e.insert_command("analyse", 0, 1, "zoomen")
    e.make_dropdown(PUFFER, "menu")
    e.make_dropdown(Place("analyse", 0, 1), "menu")
    e.move_group("analyse", 0, "karte", 0)
    ids = [i.own.id for _t, _g, i in cz.iter_own(e.arr)]
    assert len(ids) == 4 and len(set(ids)) == 4


def test_unmake_keeps_group_free_of_duplicates(base):
    e = Editor(base, cz.standard(base))
    e.insert_command("analyse", 0, 1, "zoomen")
    e.make_dropdown(PUFFER, "menu")
    e.add_to_dropdown(cz.dropdown_of(base, e.item(PUFFER)), "zoomen")
    e.set_dropdown_icon(PUFFER, "zoomen")           # Icon-Eintrag steht schon als Button in der Gruppe
    e.unmake_dropdown(PUFFER)
    ids = [i.command for i in cz.group_items(base, e.arr.tab("analyse").groups[0])]
    assert sorted(ids) == ["puffer", "zoomen"]


def test_saved_runtime_items_are_found_for_placeholders():
    from qgis_ribbon.core import extensions as ext
    data = {"tabs": [{"id": "t", "groups": [{"id": "g", "items": [
        {"own": {"id": "1", "form": "split", "command": "verarbeitung:native:buffer",
                 "items": ["verarbeitung:native:clip"]}}]}]}]}
    assert {"verarbeitung:native:buffer", "verarbeitung:native:clip"} <= ext.referenced_ids(data)


def test_drop_last_is_not_redoable(base):
    e = Editor(base, cz.standard(base))
    e.make_dropdown(PUFFER, "split")
    e.drop_last()
    assert not e.dirty and not e.can_redo and not e.can_undo
