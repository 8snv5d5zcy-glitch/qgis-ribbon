"""Befehle der Gruppe „Kartenthemen“ (Tab Karte): Thema des aktiven Kartenreiters wählen, speichern,
anlegen, umbenennen, löschen; neuer Kartenreiter; Reiter als zusätzliche Kartenansicht öffnen.

Alle Befehle arbeiten über den laufenden ``MapTabController`` (``map_tabs.running()``); ohne ihn
(klassische Oberfläche, Mittelteil unbekannt) sind sie nicht verfügbar. Grau/aktiv steuern die
Bedingungen ``map_tab_unsaved`` und ``map_tab_themed`` in der Definition.
"""

from qgis.core import QgsProject
from qgis.PyQt.QtWidgets import QInputDialog, QMessageBox

from ..features.map_tabs import core
from ..kit.i18n import tr
from . import custom_commands
from ..features.map_tabs import controller as map_tabs
from .custom_commands import GalleryEntry, Unavailable
from ..features.map_tabs.controller import theme_layouts  # noqa

NO_TABS = tr("Map tabs are not available.")


def _ask(env, title, label, text=""):
    name, ok = QInputDialog.getText(env.iface.mainWindow(), title, label, text=text)
    name = name.strip()
    return name if ok and name else None


def _command(run):
    """Fabrik für einen Knopf, der den laufenden Controller braucht."""
    def factory(env, command):
        if map_tabs.running() is None:
            return Unavailable(NO_TABS)

        def call():
            controller = map_tabs.running()
            if controller is not None:
                run(env, controller)
        return call
    return factory


def _has_theme(name):
    return name is not None and QgsProject.instance().mapThemeCollection().hasMapTheme(name)


def _taken(env, name):
    """Name schon vergeben: Hinweis statt still „Name 2“ anzulegen."""
    if QgsProject.instance().mapThemeCollection().hasMapTheme(name):
        env.iface.messageBar().pushWarning(tr("Map Themes"), tr("A map theme named “%s” already exists.") % name)
        return True
    return False


def save(env, c):
    tab = c.model.current()
    if _has_theme(tab.theme):
        c.save_theme()
        return
    name = _ask(env, tr("Save Map Theme"), tr("Name of the new map theme:"), c.free_theme_name(tab.name))
    if name and not _taken(env, name):
        c.save_theme(name=name)


def new(env, c):
    name = _ask(env, tr("New Map Theme"), tr("Name of the new map theme:"),
                c.free_theme_name(c.model.current().name))
    if name and not _taken(env, name):
        c.new_theme(name)


def rename(env, c):
    old = c.model.current().theme
    if not _has_theme(old):
        return
    name = _ask(env, tr("Rename Map Theme"), tr("New name:"), old)
    if not name or name == old or _taken(env, name):
        return
    QgsProject.instance().mapThemeCollection().renameMapTheme(old, name)       # Reiter folgen über ``mapThemeRenamed``


def delete(env, c):
    theme = c.model.current().theme
    if not _has_theme(theme):
        return
    text = tr("Delete the map theme “%s”?") % theme
    layouts = theme_layouts(theme)
    if layouts:
        text += "\n\n" + (tr("These layouts use it: %s. Their maps will no longer follow a map theme.")
                          % ", ".join(layouts))
    answer = QMessageBox.question(env.iface.mainWindow(), tr("Delete Map Theme"), text,
                                  QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                                  QMessageBox.StandardButton.No)
    if answer == QMessageBox.StandardButton.Yes:
        QgsProject.instance().mapThemeCollection().removeMapTheme(theme)   # Reiter ohne Thema (mapThemesChanged)


def new_tab(env, c):
    c.add()


def open_view(env, c):
    """Aktiven Reiter als zusätzliche Kartenansicht von QGIS öffnen (Thema, Ausdehnung, Drehung)."""
    tab = c.model.current()
    main = env.iface.mapCanvas()
    name = core.free_name(tab.name, [canvas.objectName() for canvas in env.iface.mapCanvases()])
    canvas = env.iface.createNewMapCanvas(name)
    if canvas is None:
        return None
    canvas.setDestinationCrs(main.mapSettings().destinationCrs())
    if _has_theme(tab.theme):
        canvas.setTheme(tab.theme)
    canvas.setRotation(main.rotation())
    canvas.setExtent(main.extent())
    canvas.refresh()
    return canvas


def kartenthema_galerie(env, command):
    def entries():
        c = map_tabs.running()
        if c is None:
            return []
        active = c.model.active
        current = c.model.current().theme
        out = [GalleryEntry(tr("No Map Theme"), lambda: c.set_theme(active, None), checked=current is None)]
        for name in c.theme_names():
            out.append(GalleryEntry(name, (lambda n=name: c.set_theme(active, n)), checked=name == current,
                                    section=tr("Map Themes")))
        return out
    return entries


BUTTONS = {
    "ribbon.kartenthema_speichern": _command(save),
    "ribbon.kartenthema_neu": _command(new),
    "ribbon.kartenthema_umbenennen": _command(rename),
    "ribbon.kartenthema_loeschen": _command(delete),
    "ribbon.kartenreiter_neu": _command(new_tab),
    "ribbon.als_kartenansicht": _command(open_view),
}
GALLERIES = {"ribbon.kartenthema_galerie": kartenthema_galerie}


def register_all():
    for cid, factory in BUTTONS.items():
        custom_commands.register(cid, factory, "button")
    for cid, factory in GALLERIES.items():
        custom_commands.register(cid, factory, "gallery")


def unregister_all():
    for cid in list(BUTTONS) + list(GALLERIES):
        custom_commands.unregister(cid)
