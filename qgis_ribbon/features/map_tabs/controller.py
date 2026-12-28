"""Kartenreiter an Projekt, Kartenthemen, Hauptkarte und Layerbaum.

Alle Reiter teilen sich die Hauptkarte (QGIS-Werkzeuge arbeiten nur dort). Ein Wechsel merkt
Ausdehnung und Drehung des alten Reiters, wendet das Thema des neuen mit
``QgsMapThemeCollection.applyTheme`` auf den Layerbaum an (Haken, Stil; die Karte folgt dem
Layerbaum) und stellt seine Ausdehnung her. Ein Reiter ohne Thema lässt die Haken, wie sie sind.

- Projekt: JSON im Eintrag ``qgis_ribbon/kartenreiter`` (``core.map_tabs``). Geschrieben wird beim
  Speichern (``writeProject``, vorher die Ausdehnung des aktiven Reiters) und nach jeder Änderung
  an den Reitern selbst; ein reiner Wechsel macht das Projekt nicht geändert.
- Abweichung: Weicht der Layerbaum vom Thema des aktiven Reiters ab (Haken, Stil, Legendenhaken,
  nicht das Aufklappen), meldet ``dirtyChanged``. Geprüft wird nach ``visibilityChanged`` des
  Layerbaums und Änderungen am Thema, gebündelt über einen Null-Timer (kein Polling).
- Filter „nur Layer des Themas“: verbirgt Zeilen der Layerliste (``setRowHidden``); das Modell von
  QGIS bleibt unberührt. ``stop()`` zeigt alles wieder.
- Tempo: ``applyTheme`` meldet jede Haken- und Stiländerung einzeln an die Layerliste, und
  ``QTreeView.dataChanged`` misst dabei jedes Mal die sichtbaren Zeilen neu (bei 70 Layern rund
  6.700 Größenabfragen, 150 ms; mit dem Optionsfeld-Stil des Ribbons, der in Python läuft, 225 ms).
  Ist ein Neuaufbau der Liste schon angemeldet, überspringt Qt das. ``_defer_layout`` meldet ihn
  vorher an (``setRowHidden`` mit unverändertem Wert); der eine Neuaufbau danach kostet 15-25 ms.
- Startseite: Solange QGIS seine Willkommensseite statt der Karte zeigt, gilt ``map_shown()`` als
  falsch (Leiste aus, Befehle grau); ein Wechsel meldet ``changed``. QGIS 3.44 legt die Seite in den
  Stapel der Hauptkarte (``currentChanged``), QGIS 4 legt ein eigenes ``QgsWelcomeScreen`` über den
  Mittelteil und blendet es mit dem ersten Layer aus (Ereignisfilter auf Show/Hide).
"""
from qgis.core import QgsLayoutItemMap, QgsMapThemeCollection, QgsProject, QgsRectangle
from qgis.PyQt.QtCore import QEvent, QModelIndex, QObject, QPersistentModelIndex, Qt, QTimer, pyqtSignal
from qgis.PyQt.QtWidgets import QStackedWidget, QWidget

from . import core
from ...kit.i18n import tr
from .styles import TabStyles
from ...kit.signals import SignalHub

SCOPE = "qgis_ribbon"
KEY = "kartenreiter"
WELCOME_SCREEN = "QgsWelcomeScreen"   # Willkommensseite von QGIS 4 (Kind des Mittelteils)
_running = None      # laufender Controller (Befehle der Gruppe Kartenthemen greifen über ``running()`` zu)


def running():
    """Der gestartete ``MapTabController`` oder None."""
    return _running


def theme_layouts(theme):
    """Namen der Drucklayouts, deren Karten dem Thema ``theme`` folgen."""
    out = []
    for layout in QgsProject.instance().layoutManager().printLayouts():
        for item in layout.items():
            if (isinstance(item, QgsLayoutItemMap) and item.followVisibilityPreset()
                    and item.followVisibilityPresetName() == theme):
                out.append(layout.name())
                break
    return sorted(out)


def _record_signature(record):
    """``core.theme_signature`` eines ``MapThemeRecord``."""
    layers = []
    for rec in record.layerRecords():
        layer = rec.layer()
        if layer is None:
            continue
        style = rec.currentStyle if rec.usingCurrentStyle else ""
        items = set(rec.checkedLegendItems) if rec.usingLegendItems else None
        layers.append((layer.id(), rec.isVisible, style, items))
    groups = ()
    if hasattr(record, "hasCheckedStateInfo") and record.hasCheckedStateInfo():
        groups = record.checkedGroupNodes()
    return core.theme_signature(layers, groups)


class MapTabController(QObject):
    changed = pyqtSignal()            # Reiter, Namen oder aktiver Reiter
    dirtyChanged = pyqtSignal(bool)
    ownStyleCreated = pyqtSignal(str, str)   # Layername, neuer Stilname (eigener Stil des Reiters)

    def __init__(self, iface, user, parent=None):
        QObject.__init__(self, parent)
        self.iface = iface
        self.user = user
        self.hub = SignalHub()
        self.model = core.MapTabs(default_name=tr("Map"))
        self.dirty = False
        self._applying = False
        self._themes = None
        self._own = set()            # Themen, die „+“ in dieser Sitzung angelegt hat (``close`` räumt sie weg)
        self._hidden = []            # verborgene Zeilen (QPersistentModelIndex, überlebt Löschen)
        self._check = QTimer(self)
        self._check.setSingleShot(True)
        self._check.setInterval(0)
        self._check.timeout.connect(self._check_dirty)
        self._started = False
        self._stack = None           # Stapel von Hauptkarte und Willkommensseite (QGIS 3.44)
        self._welcome = None         # Willkommensseite über dem Mittelteil (QGIS 4)
        self._shown = True
        self.styles = TabStyles(self)

    # Ein- und Ausschalten
    def start(self):
        global _running
        if self._started:
            return
        self._started = True
        _running = self
        project = QgsProject.instance()
        self.hub.connect(project, "readProject", self._project_read)
        self.hub.connect(project, "cleared", self._project_cleared)
        self.hub.connect(project, "writeProject", self._project_writing)
        self.hub.connect(project, "mapThemeCollectionChanged", self._watch_themes)
        self.hub.connect(project, "layersAdded", self._layers_changed)
        self.hub.connect(project, "layersRemoved", self._layers_changed)
        self.hub.connect(project.layerTreeRoot(), "visibilityChanged", self._schedule)
        self._stack = self._map_stack()
        if self._stack is not None:
            self.hub.connect(self._stack, "currentChanged", self._page_changed)
        self._watch_welcome()
        self._shown = self._map_on_top()
        self._watch_themes()
        self._load()
        self.styles.start()

    def stop(self):
        global _running
        if not self._started:
            return
        self._started = False
        if _running is self:
            _running = None
        self._check.stop()
        self.styles.stop()
        self.show_all_rows()
        self.hub.disconnect_all()
        self._themes = None
        self._own = set()
        self._unwatch_welcome()
        self._stack = None
        self._shown = True

    # Karte oder Startseite
    def _map_stack(self):
        central = self.iface.mainWindow().centralWidget()
        if central is None:
            return None
        canvas = self.iface.mapCanvas()
        return next((w for w in central.findChildren(QStackedWidget) if w.indexOf(canvas) >= 0), None)

    def _welcome_screen(self):
        central = self.iface.mainWindow().centralWidget()
        if central is None:
            return None
        return next((w for w in central.findChildren(QWidget, "", Qt.FindChildOption.FindDirectChildrenOnly)
                     if w.metaObject().className() == WELCOME_SCREEN), None)

    def _watch_welcome(self):
        """Willkommensseite (QGIS 4) suchen und beobachten; auch nach „Projekt geleert“, falls QGIS
        sie neu anlegt."""
        screen = self._welcome_screen()
        if screen is None or screen is self._welcome:
            return
        self._unwatch_welcome()
        self._welcome = screen
        screen.installEventFilter(self)
        self.hub.connect(screen, "destroyed", self._welcome_gone)

    def _unwatch_welcome(self):
        if self._welcome is not None:
            try:
                self._welcome.removeEventFilter(self)
                self.hub.disconnect(self._welcome, "destroyed", self._welcome_gone)
            except (RuntimeError, TypeError):
                pass
        self._welcome = None

    def _map_on_top(self):
        try:
            if self._welcome is not None and not self._welcome.isHidden():
                return False
            stack = self._stack
            return stack is None or stack.currentIndex() == stack.indexOf(self.iface.mapCanvas())
        except RuntimeError:         # schon gelöscht (QGIS beendet)
            return True

    def eventFilter(self, obj, event):  # noqa: N802 (Qt)
        if obj is self._welcome and event.type() in (QEvent.Type.Show, QEvent.Type.Hide):
            self._page_changed()
        return False

    def _welcome_gone(self, *_args):
        self._welcome = None
        self._page_changed()

    def map_shown(self):
        """Die Hauptkarte ist zu sehen (nicht die Willkommensseite von QGIS)."""
        return self._shown

    def _page_changed(self, *_args):
        shown = self._map_on_top()
        if shown != self._shown:
            self._shown = shown
            self.changed.emit()

    def _watch_themes(self):
        themes = QgsProject.instance().mapThemeCollection()
        if self._themes is not None:
            for name, slot in self._theme_slots():
                self.hub.disconnect(self._themes, name, slot)
        self._themes = themes
        for name, slot in self._theme_slots():
            self.hub.connect(themes, name, slot)

    def _theme_slots(self):
        return (("mapThemesChanged", self._themes_changed), ("mapThemeRenamed", self._theme_renamed),
                ("mapThemeChanged", self._theme_changed))

    # Projekt
    def _load(self):
        self._own = set()
        text, _ok = QgsProject.instance().readEntry(SCOPE, KEY, "")
        self.model = core.MapTabs.from_json(text, default_name=tr("Map"))
        self.model.themes_changed(self.theme_names())
        self._set_dirty(False)
        self._check_dirty()
        self.apply_filter()
        self.changed.emit()

    def _project_read(self, *_args):
        self._load()

    def _project_cleared(self):
        self.show_all_rows()
        self.model = core.MapTabs(default_name=tr("Map"))
        self._own = set()
        self._set_dirty(False)
        self._watch_welcome()
        self._shown = self._map_on_top()
        self.changed.emit()

    def _project_writing(self, *_args):
        self._capture()
        self._store()

    def _store(self):
        project = QgsProject.instance()
        text, _ok = project.readEntry(SCOPE, KEY, "")
        if self.model.is_default():
            if text:
                project.removeEntry(SCOPE, KEY)
            return
        new = self.model.to_json()
        if new != text:
            project.writeEntry(SCOPE, KEY, new)

    def _edited(self):
        """Reiter selbst geändert (Name, Thema, Reihenfolge …): ins Projekt und melden."""
        self._store()
        self.changed.emit()

    # Themen
    def theme_names(self):
        return list(QgsProject.instance().mapThemeCollection().mapThemes())

    def _themes_changed(self):
        self._own &= set(self.theme_names())     # anders gelöscht: Name ist frei für Themen des Nutzers
        if self.model.themes_changed(self.theme_names()):
            self._edited()
        self._schedule()

    def _theme_changed(self, name):
        """Thema geändert (auch über „Ins Thema übernehmen“): Abweichung prüfen, Filter folgt dem Thema."""
        self._schedule()
        if name == self.model.current().theme:
            self.apply_filter()

    def _theme_renamed(self, old, new):
        self._own.discard(old)       # umbenannt: der Nutzer will es behalten
        if self.model.theme_renamed(old, new):
            self._edited()

    def _layer_tree_model(self):
        view = self.iface.layerTreeView()
        return view.layerTreeModel() if view is not None else None

    def current_state(self):
        root = QgsProject.instance().layerTreeRoot()
        return QgsMapThemeCollection.createThemeFromCurrentState(root, self._layer_tree_model())

    # Abweichung vom Thema
    def _schedule(self, *_args):
        if not self._applying:
            self._check.start()

    def _check_dirty(self):
        theme = self.model.current().theme
        themes = QgsProject.instance().mapThemeCollection()
        if theme is None or not themes.hasMapTheme(theme):
            self._set_dirty(False)
            return
        same = _record_signature(self.current_state()) == _record_signature(themes.mapThemeState(theme))
        self._set_dirty(not same)

    def _set_dirty(self, on):
        on = bool(on)
        if on != self.dirty:
            self.dirty = on
            self.dirtyChanged.emit(on)

    # Ausdehnung
    def _capture(self):
        canvas = self.iface.mapCanvas()
        rect = canvas.extent()
        if rect.isEmpty():
            return
        self.model.capture((rect.xMinimum(), rect.yMinimum(), rect.xMaximum(), rect.yMaximum()),
                           canvas.rotation())

    # Reiter wechseln und bearbeiten
    def select(self, index):
        """Reiter ``index`` zeigen -> True, wenn gewechselt wurde."""
        if self._applying or not 0 <= index < len(self.model) or index == self.model.active:
            return False
        self._leaving()
        tab = self.model.select(index)
        self._apply(tab)
        self.changed.emit()
        return True

    def _leaving(self):
        """Vor dem Verlassen des aktiven Zustands: Abweichung ggf. ins Thema (Einstellung), Ausdehnung merken."""
        self._check.stop()
        if self.dirty and self.user is not None and self.user.map_tabs_auto_save():
            self.save_theme(self.model.active)
        self._capture()

    def _apply(self, tab):
        canvas = self.iface.mapCanvas()
        themes = QgsProject.instance().mapThemeCollection()
        self._applying = True
        try:
            if tab.theme is not None and themes.hasMapTheme(tab.theme):
                model = self._layer_tree_model()
                if model is not None:
                    self._defer_layout()
                    themes.applyTheme(tab.theme, QgsProject.instance().layerTreeRoot(), model)
            if tab.extent is not None:
                if canvas.rotation() != tab.rotation:
                    canvas.setRotation(tab.rotation)
                canvas.setExtent(QgsRectangle(*tab.extent))
            canvas.refresh()
        finally:
            self._applying = False
        self._set_dirty(False)
        self.apply_filter()
        self.styles.refresh()

    @property
    def applying(self):
        """Ein Thema wird gerade angewendet (Stiländerungen kommen von QGIS, nicht vom Nutzer)."""
        return self._applying

    def _defer_layout(self):
        """Neuaufbau der Layerliste anmelden, damit sie nicht jede Einzeländerung nachmisst (Modultext)."""
        view = self.iface.layerTreeView()
        if view is None:
            return
        top = QModelIndex()
        view.setRowHidden(0, top, view.isRowHidden(0, top))

    def add(self):
        """Neuer Reiter mit eigenem Kartenthema aus der aktuellen Karte (Layerbaum, Ausdehnung).

        Hat der aktive Reiter noch kein Thema, bekommt er zuerst eins: sonst zeigte er nach dem
        Zurückwechseln, was im neuen Reiter eingestellt wurde. Reiter mit gemeinsamem Thema gibt es
        nur über „Duplizieren“."""
        self._capture()
        if not self.has_theme():
            self.model.set_theme(self.model.active, self._insert_theme(self.model.current().name, own=True))
        current = self.model.current()
        index = self.model.add(core.MapTab(self.model.new_name(), None, current.extent,
                                           current.rotation), select=False)
        self.model.set_theme(index, self._insert_theme(self.model.tabs[index].name, own=True))
        self.model.active = index
        self._set_dirty(False)
        self._check_dirty()
        self._edited()
        return index

    def duplicate(self, index):
        self._capture()
        new = self.model.duplicate(index)
        if new is not None:
            self._edited()
        return new

    def close(self, index):
        """Reiter schließen. Themen, die „+“ für ihn (und den ersten Reiter) angelegt hat, gehen mit,
        wenn sie nichts anderes nutzt: ein „+“ und Schließen lässt das Projekt wie vorher."""
        if len(self.model) <= 1:
            return False
        if index == self.model.active:
            self._leaving()
        theme = self.model.tabs[index].theme
        if self.model.remove(index):
            self._apply(self.model.current())
        self._drop_own(theme)
        last = self.model.tabs[0].theme if len(self.model) == 1 else None
        if self._droppable(last, ignore_tabs=True):
            self.model.set_theme(0, None)
            self._drop_own(last)
            self._check_dirty()
            self.apply_filter()
        self._edited()
        return True

    def move(self, src, dst):
        if self.model.move(src, dst):
            self._edited()

    def rename(self, index, name):
        if self.model.rename(index, name):
            self._edited()

    def set_theme(self, index, theme):
        """Thema eines Reiters wählen; beim aktiven Reiter gleich anwenden."""
        if index == self.model.active and 0 <= index < len(self.model) and self.model.tabs[index].theme != theme:
            self._leaving()
        before = self.model.tabs[index].theme if 0 <= index < len(self.model) else None
        if not self.model.set_theme(index, theme):
            return
        if index == self.model.active:
            self._apply(self.model.current())
        self._drop_own(before)
        self._edited()

    def save_theme(self, index=None, name=None):
        """Layerbaum ins Thema des Reiters schreiben; ohne Thema ein neues (``name``, sonst nach dem Reiter)."""
        index = self.model.active if index is None else index
        tab = self.model.tabs[index]
        themes = QgsProject.instance().mapThemeCollection()
        state = self.current_state()
        if tab.theme is not None and themes.hasMapTheme(tab.theme):
            themes.update(tab.theme, state)
        else:
            name = self.free_theme_name((name or "").strip() or tab.name)
            themes.insert(name, state)
            self._own.discard(name)
            self.model.set_theme(index, name)
            self._edited()
        if index == self.model.active:
            self._set_dirty(False)

    def has_theme(self):
        """Der aktive Reiter hat ein (vorhandenes) Kartenthema."""
        theme = self.model.current().theme
        return theme is not None and QgsProject.instance().mapThemeCollection().hasMapTheme(theme)

    def new_theme(self, name):
        """Neues Thema aus dem Layerbaum für den aktiven Reiter (freier Name nach ``name``) -> Name."""
        name = self._insert_theme((name or "").strip() or self.model.current().name)
        self._own.discard(name)
        self.model.set_theme(self.model.active, name)
        self._set_dirty(False)
        self._edited()
        return name

    def _insert_theme(self, base, own=False):
        """Thema aus dem Layerbaum unter freiem Namen nach ``base`` anlegen -> Name.

        ``own``: von „+“ angelegt; schließt man den Reiter wieder, verschwindet es (``_drop_own``)."""
        name = self.free_theme_name(base)
        QgsProject.instance().mapThemeCollection().insert(name, self.current_state())
        if own:
            self._own.add(name)
        return name

    def _droppable(self, name, ignore_tabs=False):
        """Von „+“ angelegt und von keinem Reiter (außer mit ``ignore_tabs``), keinem Layout und keiner
        zusätzlichen Kartenansicht genutzt."""
        if name is None or name not in self._own or theme_layouts(name):
            return False
        if not ignore_tabs and any(t.theme == name for t in self.model.tabs):
            return False
        main = self.iface.mapCanvas()
        views = self.iface.mapCanvases() if hasattr(self.iface, "mapCanvases") else []
        return not any(c is not main and c.theme() == name for c in views)

    def _drop_own(self, name):
        """Von „+“ angelegtes Thema löschen, wenn es nichts mehr nutzt (``_droppable``)."""
        if not self._droppable(name):
            return
        self._own.discard(name)
        QgsProject.instance().mapThemeCollection().removeMapTheme(name)   # Reiter folgen (mapThemesChanged)

    def free_theme_name(self, base):
        return core.free_name(base, self.theme_names())

    # Filter der Layerliste
    def _layers_changed(self, *_args):
        if self.user is not None and self.user.map_tabs_filter():
            QTimer.singleShot(0, self.apply_filter)

    def apply_filter(self):
        """Nur Layer des Themas zeigen (Einstellung, nur bei sichtbarer Leiste), sonst alles."""
        self.show_all_rows()
        if self.user is None or not self.user.map_tabs_filter() or not self.user.map_tabs_visible():
            return
        theme = self.model.current().theme
        themes = QgsProject.instance().mapThemeCollection()
        view = self.iface.layerTreeView()
        if theme is None or view is None or not themes.hasMapTheme(theme):
            return
        visible = set(themes.mapThemeVisibleLayerIds(theme))
        root = QgsProject.instance().layerTreeRoot()
        self._hide_outside(view, root, visible)

    def _hide_outside(self, view, group, visible):
        """Zeilen verbergen, die keinen Layer des Themas enthalten -> enthält ``group`` einen?"""
        any_shown = False
        for node in group.children():
            if hasattr(node, "layerId"):
                shown = node.layerId() in visible
            else:
                shown = self._hide_outside(view, node, visible)
            if not shown:
                index = view.node2index(node)
                if index.isValid():
                    view.setRowHidden(index.row(), index.parent(), True)
                    self._hidden.append(QPersistentModelIndex(index))
            any_shown |= shown
        return any_shown

    def show_all_rows(self):
        view = self.iface.layerTreeView()
        hidden, self._hidden = self._hidden, []
        if view is None:
            return
        for index in hidden:
            if index.isValid():      # Zeile gelöscht (Layer entfernt, Projekt geleert): nichts zu tun
                view.setRowHidden(index.row(), index.parent(), False)
