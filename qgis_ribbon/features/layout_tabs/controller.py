"""Layout-Reiter: mehrere Layouts in einem Fenster (Fensterverbund).

QGIS öffnet jedes Layout in einem eigenen ``QMainWindow``; ein Fenster für mehrere Layouts gibt es
nicht (Sonde). ``LayoutTabController`` legt die Fenster der offenen Layouts deckungsgleich
übereinander und zeigt immer nur eins: Beim Umschalten bekommt das Ziel Geometrie, Maximiert-Zustand
und Anordnung der Bedienfelder und Leisten des aktuellen Fensters (``saveGeometry``/``saveState``),
wird gezeigt und aktiviert, dann wird das aktuelle versteckt (Sonde: 75–110 ms, Bedienfelder gleich,
Atlas-Vorschau bleibt, versteckte Designer bleiben offen).

Kein weißes Aufblitzen: Ein frisch gezeigtes Fenster ist unter Windows weiß, bis Qt es gezeichnet hat
(Messung: 70–280 ms fast der ganze Bildschirm). Das Ziel wird darum mit Deckkraft 0 gezeigt; erst in
der nächsten Runde der Ereignisschleife (Größe und Anordnung sind dann gesetzt) wird es gezeichnet,
sichtbar gemacht und das vorige versteckt (``_settle``, ohne eigene Ereignisschleife, damit kein Schließen
oder Öffnen mitten in einen Wechsel fällt). Ein neu geöffnetes Layout ist bis zu seinem Beitritt unsichtbar;
das erste eines Verbunds bekommt dabei die von QGIS gespeicherte Lage (QGIS 3.44 setzt sie beim Öffnen
nicht, das Fenster stünde klein oben links).

- Jedes Fenster des Verbunds bekommt unter seinen Leisten eine eigene Leiste ``QgisRibbonLayoutTabs``
  mit der Reiterleiste (``bar_factory`` aus der Oberfläche); alle zeigen dieselben Reiter.
- Ein neu geöffnetes Layout tritt dem Verbund bei. Reiter schließen schließt dessen Designer; das X
  des Fensters schließt den ganzen Verbund. „Vom Fenster lösen“ zeigt ein Layout wieder einzeln.
- Einstellung „Layouts als Reiter in einem Fenster“ (``UserSettings.layout_tabs``, Standard an).
- ``stop`` (Entladen, Einstellung aus) nimmt die Leisten heraus und zeigt versteckte Fenster wieder
  an ihrer Lage von vor dem Beitritt.
"""

from qgis.core import QgsProject, QgsSettings
from qgis.PyQt import sip
from qgis.PyQt.QtCore import QEvent, QObject, QRect, Qt, QTimer
from qgis.PyQt.QtWidgets import QApplication, QToolBar

from . import core
from ...kit.i18n import tr
from ...kit.signals import SignalHub
from ...kit import lifetime

TOOLBAR_NAME = "QgisRibbonLayoutTabs"
REVEAL_FALLBACK_MS = 2000      # unsichtbar geöffnetes Fenster spätestens dann zeigen


def alive(obj):
    return obj is not None and not sip.isdeleted(obj)


def _screen_of(window):
    handle = window.windowHandle() if alive(window) else None
    return handle.screen() if handle is not None else None


def _fit_into(rect, screen):
    """``rect`` auf ``screen`` (Bugliste Nr. 1): Liegt die Mitte woanders, mittig dorthin, höchstens so groß."""
    if screen is None:
        return rect
    avail = screen.availableGeometry()
    if avail.contains(rect.center()):
        return rect
    size = rect.size().boundedTo(avail.size())
    # nicht moveCenter: QRect.center rundet bei ungerader Breite um 1 px daneben
    return QRect(avail.x() + (avail.width() - size.width()) // 2,
                 avail.y() + (avail.height() - size.height()) // 2, size.width(), size.height())


def _maximize_on(window, rect, screen, full=False):
    """``window`` mit der normalen Lage ``rect`` auf ``screen`` maximiert (oder im Vollbild) zeigen.

    Windows maximiert ein Fenster auf dem Bildschirm seiner normalen Lage. Die wird deshalb vorher
    gesetzt; ein schon maximiertes Fenster zuerst zurückholen, sonst bleibt es, wo es war.
    """
    if window.isMaximized() or window.isFullScreen():
        window.showNormal()
    window.setGeometry(_fit_into(rect, screen))
    if full:
        window.showFullScreen()
    else:
        window.showMaximized()


KIND_BARS = ("mAtlasToolbar", "mReportToolbar")    # Leisten nur für Layouts bzw. Berichte


class _Member(object):
    def __init__(self, designer, window):
        self.designer = designer
        self.window = window
        # Lage vor dem Beitritt (für Lösen und Entladen); Innenmaße statt ``saveGeometry``: das liegt
        # unter Qt6 ohne Fensterrahmen (offscreen) um den Rahmen daneben
        self.rect = window.geometry()
        self.maximized = window.isMaximized()
        self.toolbar = None
        self.bar = None

    def restore(self):
        if self.maximized:
            self.window.showMaximized()
        else:
            self.window.showNormal()
            self.window.setGeometry(self.rect)

    def name(self):
        try:
            master = self.designer.masterLayout()
            return master.name() if master is not None else ""
        except RuntimeError:
            return ""


class LayoutTabController(QObject):
    def __init__(self, iface, user, bar_factory=None):
        QObject.__init__(self)
        self.iface = iface
        self.user = user
        self.bar_factory = bar_factory    # (controller, window) -> Reiterleiste mit ``set_tabs(names, active)``
        self.hub = SignalHub()
        self.members = []
        self.active = None
        self.detached = []                # gelöste Designer: treten nicht wieder bei
        self._running = False
        self._closing_one = False         # Reiter schließen: nur dieses Layout
        self._closing_all = False         # X des Fensters, Projekt leeren: keinen Nachfolger zeigen
        self._own_show = False            # Zeigen durch den Controller (nicht durch QGIS)
        self._bulk = False                # „Alle Layouts öffnen“: Neue treten versteckt bei
        self._last_state = None           # Anordnung und Lage des Fensters beim X

    # Lebenszyklus
    def start(self):
        if self._running:
            return
        self._running = True
        self.hub.connect(self.iface, "layoutDesignerOpened", self.opened)
        self.hub.connect(self.iface, "layoutDesignerWillBeClosed", self.closing)
        project = QgsProject.instance()
        self.hub.connect(project.layoutManager(), "layoutRenamed", self.refresh)
        if hasattr(project, "aboutToBeCleared"):
            self.hub.connect(project, "aboutToBeCleared", self._project_clearing)
        self.hub.connect(project, "cleared", self._project_cleared)
        if self.enabled():
            self.adopt_open()

    def stop(self):
        if not self._running:
            return
        self._running = False
        self.hub.disconnect_all()
        self.dissolve()
        self.detached = []

    def enabled(self):
        return self.user is None or self.user.layout_tabs()

    def set_enabled(self, on):
        if self.user is not None:
            self.user.set_layout_tabs(on)
        if not self._running:
            return
        if on:
            self.adopt_open()
        else:
            self.dissolve()

    def adopt_open(self):
        """Schon offene Layouts aufnehmen; sichtbar bleibt das aktive Fenster."""
        designers = [d for d in self.iface.openLayoutDesigners() if not self._is_detached(d)]
        if not designers:
            return
        current = QApplication.activeWindow()
        designers.sort(key=lambda d: 0 if d.window() is current else (1 if d.window().isVisible() else 2))
        first = designers[0]
        self._join(first)
        for d in designers[1:]:
            self._join(d, show=False)

    # Beitreten, Umschalten, Verlassen
    def opened(self, designer):
        if self._running and self.enabled():
            try:
                window = designer.window()
            except RuntimeError:
                window = None
            if alive(window):
                # Erst nach dem Beitritt (Lage, Anordnung) sichtbar; Rückfall, falls er ausbleibt
                window.setWindowOpacity(0.0)
                QTimer.singleShot(REVEAL_FALLBACK_MS, lambda w=window: self._fallback(w))
            QTimer.singleShot(0, lambda d=designer: self._join_later(d))

    def _join_later(self, designer):
        try:
            window = designer.window()
        except RuntimeError:
            return
        if not self._running or not self.enabled() or self._is_detached(designer):
            self._unveil(window)
            return
        if alive(window):
            self._join(designer, show=not self._bulk, fresh=True)
            member = self.member_of(window)
            if member is None:
                self._unveil(window)
            else:
                if member is self.active and not self._bulk:
                    window.raise_()       # erstes Fenster: nicht hinter dem Hauptfenster (Bugliste Nr. 2)
                    window.activateWindow()
                QTimer.singleShot(0, self._settle)

    def _join(self, designer, show=True, fresh=False):
        window = designer.window()
        if self.member_of(window) is not None:
            return
        if fresh and self.active is None:
            self._restore_saved(window)
            self._follow_full_screen(window)
        member = _Member(designer, window)
        self._install_bar(member)
        window.installEventFilter(self)
        self.members.append(member)
        if self.active is None:
            self.active = member
        elif show:
            self.switch(self.active, member)
        else:
            window.hide()
        self.refresh()

    def member_of(self, window):
        for m in self.members:
            if m.window is window:
                return m
        return None

    def _member_of_designer(self, designer):
        try:
            window = designer.window()
        except RuntimeError:
            window = None
        for m in self.members:
            if m.designer is designer or (window is not None and m.window is window):
                return m
        return None

    def _is_detached(self, designer):
        return any(d is designer for d in self.detached)

    def switch(self, src, dst):
        """``dst`` übernimmt Lage und Anordnung von ``src``, wird gezeigt; ``src`` wird versteckt."""
        if src is dst:
            return
        win, target = src.window, dst.window
        self._own_show = True
        try:
            target.setWindowOpacity(0.0)      # gezeigt, aber unsichtbar bis ``_settle``
            self._take_over(win, target)
            target.raise_()
            target.activateWindow()
        except RuntimeError:
            if alive(target):         # Quelle gelöscht: das Ziel ist gezeigt und wird das aktive
                self.active = dst
            self._unveil(target)
            raise
        finally:
            self._own_show = False
            QTimer.singleShot(0, self._settle)
        self.active = dst
        self.refresh()

    def _settle(self):
        """Nach dem Wechsel: das aktive Fenster zeichnen und sichtbar machen, die übrigen verstecken.
        Mehrere schnelle Wechsel enden im zuletzt gewählten; kein Fenster bleibt unsichtbar."""
        active = self.active if self.active in self.members and alive(self.active.window) else None
        if active is None:            # aktives Fenster gelöscht: ein lebendes Mitglied zeigen
            active = next((m for m in self.members if alive(m.window) and m.window.isVisible()), None)
            self.active = active or self.active
        if active is not None:
            active.window.repaint()
            self._unveil(active.window)
        for member in list(self.members):
            if member is not active and alive(member.window):
                if active is not None and member.window.isVisible():
                    member.window.hide()
                self._unveil(member.window)

    def _fallback(self, window):
        """Rückfall nach dem Öffnen: ein Mitglied über ``_settle``, sonst einfach sichtbar."""
        if self.member_of(window) is not None:
            self._settle()
        else:
            self._unveil(window)

    @staticmethod
    def _unveil(window):
        if alive(window) and window.windowOpacity() < 1.0:
            window.setWindowOpacity(1.0)

    @staticmethod
    def _restore_saved(window):
        """Von QGIS gespeicherte Lage des Layout-Fensters (QGIS 3.44 setzt sie beim Öffnen nicht)."""
        saved = QgsSettings().value("LayoutDesigner/geometry", section=QgsSettings.Section.App)
        if saved and not window.isMaximized():
            window.restoreGeometry(saved)

    def _follow_full_screen(self, window):
        """Hauptfenster im Vollbild: das erste Layout-Fenster maximiert auf dessen Bildschirm (Bugliste Nr. 2).

        Die gespeicherte Lage passt dann oft nicht (anderer Bildschirm, andere Auflösung); das Fenster
        stand halb maximiert oben links und hinter dem Hauptfenster.
        """
        try:
            main = self.iface.mainWindow()
        except (AttributeError, RuntimeError):
            return
        if not alive(main) or not main.isFullScreen():
            return
        _maximize_on(window, window.normalGeometry(), _screen_of(main))

    @staticmethod
    def _take_over(win, target):
        """``target`` bekommt Anordnung und Lage von ``win`` und wird gezeigt.

        Maximiert oder im Vollbild auf dem Bildschirm von ``win``, nicht auf dem, auf dem ``target``
        zuletzt stand (Bugliste Nr. 1).
        """
        # Atlas- und Berichtsleiste hängen an der Art des Layouts (QGIS blendet die fremde aus): nicht vom anderen
        # Fenster übernehmen, sonst zeigt ein Bericht die Atlasleiste und speichert sie so (Zustand nicht byte-gleich)
        own = {tb: not tb.isHidden() for tb in target.findChildren(QToolBar) if tb.objectName() in KIND_BARS}
        target.restoreState(win.saveState())
        for tb, visible in own.items():
            tb.setVisible(visible)
        if win.isMaximized() or win.isFullScreen():
            _maximize_on(target, win.normalGeometry(), _screen_of(win), full=win.isFullScreen())
        else:
            target.showNormal()
            target.setGeometry(win.geometry())

    def select(self, index):
        if 0 <= index < len(self.members) and self.active is not None:
            self.switch(self.active, self.members[index])

    def move(self, source, target):
        self.members = core.moved(self.members, source, target)
        self.refresh()

    def close_tab(self, index):
        """Ein Layout schließen (Reiter); das Fenster bleibt mit dem Nachbarn."""
        if not 0 <= index < len(self.members):
            return
        self._closing_one = True
        try:
            self.members[index].window.close()
        finally:
            self._closing_one = False

    def detach(self, index):
        """Layout wieder in einem eigenen Fenster zeigen."""
        if not 0 <= index < len(self.members):
            return
        member = self.members[index]
        self.detached.append(member.designer)
        self._leave(member)
        window = member.window
        if not window.isVisible():
            self._own_show = True
            try:
                member.restore()
            finally:
                self._own_show = False
        window.raise_()
        window.activateWindow()
        self.refresh()

    def closing(self, designer):
        self.detached = [d for d in self.detached if d is not designer]
        member = self._member_of_designer(designer)
        if member is not None:
            self._leave(member, closing=True)
            self.refresh()

    def _leave(self, member, closing=False):
        """``member`` aus dem Verbund nehmen; war es sichtbar, übernimmt der Nachbar seine Lage."""
        index = self.members.index(member)
        was_active = member is self.active
        if was_active:
            successor = core.neighbor(len(self.members), index)
            following = None
            if successor is not None and not (closing and self._closing_all):
                rest = [m for m in self.members if m is not member]
                following = rest[successor]
            if following is not None:
                self.switch(member, following)
                if not closing and alive(member.window):
                    member.window.hide()      # Lösen: gleich danach an seiner alten Lage zeigen
            else:
                self.active = None
        self.members.remove(member)
        self._remove_bar(member)
        if alive(member.window):
            member.window.removeEventFilter(self)
        if was_active and self.active is None and self.members:
            self.active = self.members[0]

    def dissolve(self):
        """Alle Fenster einzeln: Leisten heraus, versteckte wieder an ihrer alten Lage zeigen."""
        self._settle()                # ausstehenden Wechsel abschließen (Quelle noch sichtbar)
        members, self.members = list(self.members), []
        for member in members:
            self._remove_bar(member)
            window = member.window
            if alive(window):
                window.removeEventFilter(self)
                self._unveil(window)
                if member is not self.active and not window.isVisible():
                    member.restore()
        self.members = []
        self.active = None

    # X des Fensters und Projekt leeren
    def eventFilter(self, obj, event):  # noqa: N802 (Qt)
        # Nur das X des Fensters (spontanes Ereignis vom Fenstersystem); schließt QGIS einen Designer
        # selbst (Layout gelöscht), bleibt der Rest offen
        if event.type() == QEvent.Type.Close and event.spontaneous():
            self.window_x(obj)
        elif event.type() == QEvent.Type.Show and not self._own_show:
            self._shown_by_qgis(obj)
        return False

    def _shown_by_qgis(self, window):
        """QGIS holt ein verstecktes Layout nach vorn (Projekt › Layouts, Layoutverwaltung): umschalten,
        damit nur ein Fenster des Verbunds sichtbar bleibt."""
        member = self.member_of(window)
        if member is None or member is self.active or self.active is None:
            return
        QTimer.singleShot(0, lambda m=member: self._bring(m))

    def _bring(self, member):
        if (self._running and member in self.members and member is not self.active and self.active is not None
                and alive(member.window)):
            self.switch(self.active, member)

    def window_x(self, window):
        """X des sichtbaren Fensters: nach dem Schließen auch die übrigen Layouts des Verbunds schließen."""
        if (not self._closing_one and not self._closing_all and self.active is not None
                and window is self.active.window and len(self.members) > 1):
            self._closing_all = True
            self._last_state = (window.saveState(), window.geometry())
            QTimer.singleShot(0, lambda w=window: self._close_rest(w))

    def _close_rest(self, window):
        try:
            # Schließen abgelehnt (Fenster noch offen) oder inzwischen entladen: nichts weiter
            if not self._running or (alive(window) and window.isVisible()):
                return
            for member in list(self.members):
                if alive(member.window):
                    # QGIS merkt sich beim Schließen Anordnung und Lage; das zuletzt geschlossene
                    # Fenster soll die zuletzt sichtbare tragen
                    if self._last_state is not None:
                        member.window.restoreState(self._last_state[0])
                        member.window.setGeometry(self._last_state[1])
                    member.window.close()
        finally:
            self._closing_all = False

    def _project_clearing(self):
        self._closing_all = True

    def _project_cleared(self):
        self._closing_all = False

    # Leisten
    def _install_bar(self, member):
        if self.bar_factory is None:
            return
        window = member.window
        toolbar = QToolBar(window)
        toolbar.setObjectName(TOOLBAR_NAME)
        toolbar.setWindowTitle(tr("Layout Tabs"))
        toolbar.setMovable(False)
        toolbar.setFloatable(False)
        toolbar.toggleViewAction().setVisible(False)
        bar = self.bar_factory(self, window)
        toolbar.addWidget(bar)
        window.addToolBarBreak(Qt.ToolBarArea.TopToolBarArea)
        window.addToolBar(Qt.ToolBarArea.TopToolBarArea, toolbar)
        member.toolbar, member.bar = toolbar, bar

    def _remove_bar(self, member):
        toolbar, window = member.toolbar, member.window
        member.toolbar = member.bar = None
        if not alive(toolbar):
            return
        if alive(window):
            window.removeToolBarBreak(toolbar)
            window.removeToolBar(toolbar)
            # Gleich neu anordnen: Beim Schließen speichert QGIS den Zustand direkt nach diesem Aufruf; ohne
            # Neuanordnung trügen die Docks noch die Höhe mit Reiterleiste (Zustand unter Linux nicht byte-gleich)
            layout = window.layout()
            if layout is not None:
                layout.activate()
        toolbar.setParent(None)
        lifetime.dispose(toolbar)

    def restyle(self):
        for m in self.members:
            if alive(m.bar) and hasattr(m.bar, "restyle"):
                m.bar.restyle()

    def names(self):
        return [m.name() for m in self.members]

    def refresh(self, *_args):
        names = self.names()
        active = self.members.index(self.active) if self.active in self.members else -1
        for m in self.members:
            if alive(m.bar):
                m.bar.set_tabs(names, active)

    # Für das „+“-Menü
    def project_layouts(self):
        return sorted(QgsProject.instance().layoutManager().printLayouts(), key=lambda lay: lay.name().lower())

    def open_layout(self, layout):
        """Layout zeigen: im Verbund umschalten, gelöstes Fenster nach vorn, sonst öffnen (tritt bei)."""
        for i, m in enumerate(self.members):
            if m.designer.masterLayout() is layout:
                self.select(i)
                return
        for d in self.iface.openLayoutDesigners():
            if d.masterLayout() is layout:
                d.window().raise_()
                d.window().activateWindow()
                return
        self.iface.openLayoutDesigner(layout)

    def closed_layouts(self):
        """Layouts des Projekts, die in keinem Layout-Fenster offen sind (Reihenfolge wie im „+“)."""
        shown = [d.masterLayout() for d in self.iface.openLayoutDesigners()]
        shown += [m.designer.masterLayout() for m in self.members]
        return [lay for lay in self.project_layouts() if not any(lay is s for s in shown)]

    def open_all(self):
        """Alle noch geschlossenen Layouts öffnen -> Anzahl.

        Sie treten versteckt bei; das aktuelle Layout bleibt die ganze Zeit zu sehen (Wartecursor),
        statt dass jedes neue kurz nach vorn kommt und der Verbund nach jedem neu umschaltet."""
        rest = self.closed_layouts()
        if not rest:
            return 0
        keep = self.active
        self._bulk = True
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            for layout in rest:
                self.iface.openLayoutDesigner(layout)
        finally:
            # nach den Beitritten (``opened`` stellt sie mit Intervall 0 vorher in die Schlange)
            QTimer.singleShot(0, lambda m=keep: self._bulk_done(m))
        return len(rest)

    def _bulk_done(self, keep):
        self._bulk = False
        QApplication.restoreOverrideCursor()
        front = keep if keep in self.members else self.active    # leerer Verbund: das erste Fenster (Bugliste Nr. 2)
        if front in self.members and alive(front.window):
            front.window.raise_()
            front.window.activateWindow()
        self._settle()
