"""Leistungs-Mitschnitt für den Ribbon (nur auf Wunsch, Standard aus).

Schneidet mit Zeitstempeln mit, was der Ribbon und QGIS tun, und schreibt je
Ereignis eine JSON-Zeile (``profile-<Zeit>.jsonl``); beim Beenden entsteht
daneben ein lesbarer Bericht (``core/profile_report.py``).

Aufgenommen wird:

- Dauer von Aufbau, Abbau und Neuaufbau des Ribbons (Hauptfenster und Layout-Fenster),
  dazu die Auslöser (Signale, die einen Neuaufbau ankündigen), das Suchen nach Plugin-Aktionen
  und das Festhalten fremder Wrapper (``signals.keep_foreign_wrappers``);
- Blockaden des Hauptthreads: Ein Takt im Hauptthread misst, wie spät die Ereignisschleife ihn ruft.
  Ein Wächter-Thread nimmt während einer Blockade Stichproben vom Stapel des Hauptthreads und
  ordnet sie dem Ribbon, einem anderen Plugin, Python/QGIS oder „nativ“ (kein Python-Code) zu;
- Fenster öffnen und schließen, Fokuswechsel, Wechsel des aktiven Layers (Art, kein Name),
  Projekt lesen, Layer hinzufügen und entfernen, Rendern der Hauptkarte, Hintergrundaufgaben,
  Speicherbereinigung von Python, Wechsel des Ribbon-Tabs;
- alle 60 s Speicher des Prozesses, Zahl der Layer, Fenster, Qt-Objekte, Python-Objekte;
- auf Wunsch Mausklicks und Tasten (nur Klasse des Widgets, nie Text).

Datenschutz: keine Namen von Layern, Projekten, Dateien, Fenstertiteln. Layer
erscheinen als Kurzkennung, die nur für diese Aufnahme gilt. Pfade im Stapel
werden auf die letzten Teile gekürzt.

Wirkung auf QGIS: Die Aufzeichnung ersetzt für die Dauer Methoden der Ribbon-Klassen durch
messende Hüllen und stellt sie beim Beenden wieder her. Ohne Aufnahme ist nichts davon aktiv.
Ein Takt alle 50 ms im Hauptthread und ein Wächter-Thread (schläft 50 ms) sind die einzigen
laufenden Teile; geschrieben wird gepuffert alle 5 s.

Benutzung in der Python-Konsole von QGIS::

    from qgis_ribbon.qgis_integration import profiler
    profiler.start()          # Mitschnitt beginnen
    profiler.stop()           # beenden, Bericht schreiben

oder ohne Konsole: Umgebungsvariable ``QGIS_RIBBON_PROFILE=1`` vor dem Start von QGIS.
"""

import datetime
import functools
import gc
import hashlib
import io
import json
import os
import platform
import secrets
import sys
import threading
import time
from collections import deque

from qgis.core import Qgis, QgsApplication, QgsMessageLog, QgsProject
from qgis.PyQt.QtCore import QEvent, QObject, Qt, QTimer
from qgis.PyQt.QtWidgets import QApplication

from ..core import profile_report
from ..kit.i18n import tr
from .context_state import layer_kind
from ..kit.signals import alive
from ..kit import lifetime, log

LOG_TAG = "QGIS Ribbon"
ENV_SWITCH = "QGIS_RIBBON_PROFILE"
TICK_MS = 50           # Takt im Hauptthread
STALL_MS = 100         # ab dieser Verzögerung zählt es als Blockade
FLUSH_S = 5.0          # Schreiben der Zeilen
COUNT_S = 10.0         # Zählung der Verzögerungen
SNAP_S = 60.0          # Messung von Speicher und Objektzahlen
GC_MIN_MS = 10.0       # Speicherbereinigungen darunter werden nicht einzeln aufgenommen
STACK_DEPTH = 10
CORE_PLUGINS = ("processing", "db_manager", "MetaSearch", "grassprovider", "otbprovider")   # zu QGIS gehörend

_active = None         # laufende Aufnahme (höchstens eine)


def _short_path(path):
    """Pfad auf die letzten drei Teile kürzen (kein Benutzername im Mitschnitt)."""
    parts = path.replace("\\", "/").split("/")
    return "/".join(parts[-3:])


def _owner_of_path(path):
    """Besitzer einer Quelldatei: ribbon, plugin:<Name>, python (Standardbibliothek, QGIS) oder None."""
    norm = path.replace("\\", "/")
    parts = norm.split("/")
    if "qgis_ribbon" in parts:
        return "ribbon"
    if "plugins" in parts:
        at = parts.index("plugins")
        name = parts[at + 1] if at + 1 < len(parts) else "?"
        if "python" in parts[:at] and name in CORE_PLUGINS:
            return "python"
        return "plugin:%s" % name
    return None


def classify_stack(frame):
    """Stapel eines Frames: (Besitzer, Liste ``Datei:Funktion:Zeile`` von innen nach außen).

    Der Besitzer ist der innerste Rahmen in Ribbon oder fremdem Plugin; gibt es keinen, ``python``;
    ohne Python-Rahmen (QGIS rechnet in C++) ``native``.
    """
    stack = []
    owner = None
    depth = 0
    while frame is not None and depth < 60:
        code = frame.f_code
        path = code.co_filename
        if os.path.basename(path) == "profiler.py":
            frame = frame.f_back       # die Hüllen des Mitschnitts selbst gehören nicht in den Stapel
            continue
        if len(stack) < STACK_DEPTH:
            stack.append("%s:%s:%d" % (_short_path(path), code.co_name, frame.f_lineno))
        if owner is None:
            owner = _owner_of_path(path)
        frame = frame.f_back
        depth += 1
    if not stack:
        return "native", []
    return owner or "python", stack


def _rss_mb():
    """Speicher des Prozesses in MB (Windows über ctypes, Linux über /proc), 0 ohne Angabe."""
    try:
        if os.name == "nt":
            import ctypes
            from ctypes import wintypes

            class Counters(ctypes.Structure):
                _fields_ = [("cb", wintypes.DWORD), ("PageFaultCount", wintypes.DWORD),
                            ("PeakWorkingSetSize", ctypes.c_size_t), ("WorkingSetSize", ctypes.c_size_t),
                            ("QuotaPeakPagedPoolUsage", ctypes.c_size_t), ("QuotaPagedPoolUsage", ctypes.c_size_t),
                            ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
                            ("QuotaNonPagedPoolUsage", ctypes.c_size_t), ("PagefileUsage", ctypes.c_size_t),
                            ("PeakPagefileUsage", ctypes.c_size_t)]

            counters = Counters()
            counters.cb = ctypes.sizeof(Counters)
            kernel32, psapi = ctypes.WinDLL("kernel32"), ctypes.WinDLL("psapi")
            kernel32.GetCurrentProcess.restype = wintypes.HANDLE
            psapi.GetProcessMemoryInfo.argtypes = [wintypes.HANDLE, ctypes.POINTER(Counters), wintypes.DWORD]
            psapi.GetProcessMemoryInfo(kernel32.GetCurrentProcess(), ctypes.byref(counters), counters.cb)
            return counters.WorkingSetSize / 1048576.0
        with io.open("/proc/self/statm") as fh:
            return int(fh.read().split()[1]) * os.sysconf("SC_PAGE_SIZE") / 1048576.0
    except Exception:
        return 0.0


class _InputFilter(QObject):
    """Mausklicks und Tasten (nur Klassen), nur auf Wunsch: Ein Python-Filter kostet je Ereignis."""

    def __init__(self, profiler):
        super().__init__()
        self.profiler = profiler

    def eventFilter(self, obj, event):  # noqa: N802 (Qt)
        t = event.type()
        if t == QEvent.Type.MouseButtonPress:
            self.profiler.input("click", obj)
        elif t == QEvent.Type.KeyPress:
            self.profiler.input("key", obj)
        return False


class Profiler(object):
    def __init__(self, iface, folder=None, clicks=False, anonymize=True, stall_ms=STALL_MS, plugin=None):
        self.iface = iface
        self.plugin = plugin
        self.clicks = clicks
        self.anonymize = anonymize
        self.stall_ms = float(stall_ms)
        self.folder = folder or os.path.join(os.path.expanduser("~"), "qgis_ribbon_profil")
        stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
        self.path = os.path.join(self.folder, "profile-%s.jsonl" % stamp)
        self.report_path = os.path.join(self.folder, "profile-%s-report.txt" % stamp)
        self.running = False
        self._t0 = 0.0
        self._buffer = deque()
        self._patches = []            # (Besitzer, Name, Original)
        self._connections = []        # (Signal, Slot)
        self._salt = secrets.token_hex(4)
        # Takt
        self._timer = None
        self._beat = 0.0
        self._last_tick = 0.0
        self._counts = None
        self._count_at = 0.0
        self._snap_at = 0.0
        self._flush_at = 0.0
        self._samples = []
        self._watch = None
        self._stop_watch = threading.Event()
        self._main_ident = threading.main_thread().ident
        # Zustand für Ereignisse
        self._windows = {}
        self._focus_cls = None
        self._render_start = None
        self._gc_start = None
        self._wired_widget = None
        self._wired_catalog = None
        self._wired_arr = None
        self._filter = None
        self._lock = threading.Lock()

    # Ablauf
    def start(self):
        if self.running:
            return
        os.makedirs(self.folder, exist_ok=True)
        self._t0 = time.perf_counter()
        self._fh = io.open(self.path, "w", encoding="utf-8", newline="\n")
        self.running = True
        self.write("start", wall=datetime.datetime.now().isoformat(timespec="milliseconds"),
                   qgis=Qgis.QGIS_VERSION, qt=_qt_version(), python=platform.python_version(),
                   os=platform.platform(), ribbon=_ribbon_version(), tick_ms=TICK_MS, stall_ms=self.stall_ms,
                   clicks=self.clicks, anonymized=self.anonymize)
        self._patch_all()
        self._connect_all()
        self._beat = self._last_tick = time.perf_counter()
        self._count_at = self._snap_at = self._flush_at = self._beat
        self._counts = self._new_counts()
        self._timer = QTimer()
        self._timer.setInterval(TICK_MS)
        self._timer.setTimerType(Qt.TimerType.PreciseTimer)
        self._timer.timeout.connect(self._tick)
        self._timer.start()
        self._stop_watch.clear()
        self._watch = threading.Thread(target=self._watchdog, name="qgis_ribbon_profile", daemon=True)
        self._watch.start()
        gc.callbacks.append(self._gc_callback)
        if self.clicks:
            self._filter = _InputFilter(self)
            QApplication.instance().installEventFilter(self._filter)
        self._snapshot()

    def stop(self):
        """Beenden, Methoden zurücksetzen, Datei schließen, Bericht schreiben. Gibt (Mitschnitt, Bericht) zurück."""
        if not self.running:
            return self.path, self.report_path
        self.running = False
        if self._filter is not None:
            QApplication.instance().removeEventFilter(self._filter)
            lifetime.dispose(self._filter)
            self._filter = None
        if self._gc_callback in gc.callbacks:
            gc.callbacks.remove(self._gc_callback)
        self._stop_watch.set()
        if self._watch is not None:
            self._watch.join(1.0)
            self._watch = None
        if self._timer is not None:
            self._timer.stop()
            self._timer.timeout.disconnect(self._tick)
            lifetime.dispose(self._timer)
            self._timer = None
        self._disconnect_all()
        if alive(self._wired_catalog):
            self._wired_catalog.track_causes(False)
            self._wired_catalog.diff_texts = False
        self._wired_catalog = None
        self._unpatch_all()
        self._snapshot()
        self._buffer.append(self._line("stop"))
        self._flush()
        self._fh.close()
        try:
            text = profile_report.report(profile_report.load(self.path))
            with io.open(self.report_path, "w", encoding="utf-8", newline="\n") as fh:
                fh.write(text)
        except Exception as exc:   # Der Mitschnitt zählt, der Bericht lässt sich nachträglich erzeugen
            QgsMessageLog.logMessage("Report failed: %s" % exc, LOG_TAG, Qgis.MessageLevel.Warning)
        return self.path, self.report_path

    # Schreiben
    def _line(self, kind, /, **data):
        rec = {"t": round(time.perf_counter() - self._t0, 3),
               "ts": datetime.datetime.now().strftime("%H:%M:%S.%f")[:-3], "k": kind}
        rec.update(data)
        return json.dumps(rec, ensure_ascii=False, separators=(",", ":"))

    def write(self, kind, /, **data):
        if self.running:
            self._buffer.append(self._line(kind, **data))

    def _flush(self):
        lines = []
        while self._buffer:
            lines.append(self._buffer.popleft())
        if lines:
            self._fh.write("\n".join(lines) + "\n")
            self._fh.flush()

    # Takt und Wächter
    @staticmethod
    def _new_counts():
        return {"ticks": 0, "n50": 0, "n100": 0, "n250": 0, "max_ms": 0.0}

    def _tick(self):
        now = time.perf_counter()
        late = (now - self._last_tick) * 1000.0 - TICK_MS
        self._last_tick = self._beat = now
        c = self._counts
        c["ticks"] += 1
        if late > 50:
            c["n50"] += 1
        if late > 100:
            c["n100"] += 1
        if late > 250:
            c["n250"] += 1
        if late > c["max_ms"]:
            c["max_ms"] = late
        samples, self._samples = self._samples, []
        if late >= self.stall_ms:
            self.write("stall", ms=round(late + TICK_MS, 1), samples=self._merge(samples))
        if now - self._count_at >= COUNT_S:
            self.write("lagcount", ticks=c["ticks"], n50=c["n50"], n100=c["n100"], n250=c["n250"],
                       max_ms=round(c["max_ms"], 1))
            self._counts = self._new_counts()
            self._count_at = now
        if now - self._snap_at >= SNAP_S:
            self._snapshot()
        if now - self._flush_at >= FLUSH_S:
            self._flush()
            self._flush_at = now

    def _watchdog(self):
        """Stichproben vom Stapel des Hauptthreads, solange der Takt ausbleibt."""
        limit = max(self.stall_ms * 0.5, 40.0) / 1000.0
        while not self._stop_watch.wait(0.05):
            if time.perf_counter() - self._beat < limit:
                continue
            frame = sys._current_frames().get(self._main_ident)
            owner, stack = classify_stack(frame)
            self._samples.append({"owner": owner, "stack": stack})
            del frame

    @staticmethod
    def _merge(samples):
        """Gleiche Stichproben (Besitzer und innerste Stelle) zusammenfassen."""
        merged = {}
        for sample in samples:
            key = (sample["owner"], tuple(sample["stack"]))
            if key in merged:
                merged[key]["n"] += 1
            else:
                merged[key] = {"n": 1, "owner": sample["owner"], "stack": sample["stack"]}
        if not merged:
            return [{"n": 1, "owner": "native", "stack": []}]   # zu kurz für eine Stichprobe
        return sorted(merged.values(), key=lambda s: -s["n"])[:6]

    # Messungen
    def _snapshot(self):
        start = time.perf_counter()
        mw = self.iface.mainWindow()
        try:
            qobjects = len(mw.findChildren(QObject))
        except Exception:
            qobjects = 0
        tables = len([w for w in QApplication.topLevelWidgets()
                      if w.metaObject().className() == "QgsAttributeTableDialog"])
        kept = 0
        mod = sys.modules.get("_qgis_ribbon_kept_wrappers")
        if mod is not None:
            kept = len(getattr(mod, "kept", {}))
        self.write("snap", rss_mb=round(_rss_mb(), 1), layers=len(QgsProject.instance().mapLayers()),
                   tables=tables, windows=len([w for w in QApplication.topLevelWidgets() if w.isVisible()]),
                   qobjects=qobjects, pyobjects=len(gc.get_objects()), kept=kept,
                   tasks=QgsApplication.taskManager().countActiveTasks(),
                   snap_ms=round((time.perf_counter() - start) * 1000.0, 1))
        # Die Messung selbst (Python-Objekte zählen) ist keine Blockade des Ribbons
        self._snap_at = self._last_tick = self._beat = time.perf_counter()
        self._samples = []

    def _gc_callback(self, phase, info):
        if phase == "start":
            self._gc_start = time.perf_counter()
        elif self._gc_start is not None:
            ms = (time.perf_counter() - self._gc_start) * 1000.0
            self._gc_start = None
            if ms >= GC_MIN_MS:
                self.write("gc", gen=info.get("generation"), ms=round(ms, 1), collected=info.get("collected"))

    def _lid(self, layer):
        if not self.anonymize:
            return layer.id()
        return hashlib.sha256((self._salt + layer.id()).encode("utf-8")).hexdigest()[:6]

    def input(self, what, obj):
        window = obj.window() if hasattr(obj, "window") and obj.isWidgetType() else None
        self.write("input", what=what, cls=obj.metaObject().className(),
                   win=window.metaObject().className() if window is not None else "")

    # Ereignisse aus QGIS
    def _connect(self, sender, name, slot):
        getattr(sender, name).connect(slot)
        self._connections.append((sender, name, slot))

    def _disconnect_all(self):
        for sender, name, slot in self._connections:
            if not alive(sender):
                continue     # gelöscht (Abbau des Ribbons): ein Trennen am gelöschten Objekt stürzt ab
            try:
                getattr(sender, name).disconnect(slot)
            except (TypeError, RuntimeError):
                pass
        self._connections = []

    def _connect_all(self):
        app = QApplication.instance()
        self._connect(app, "focusChanged", self._focus_changed)
        self._connect(app, "applicationStateChanged", self._app_state)
        project = QgsProject.instance()
        self._connect(project, "layersAdded", lambda layers: self.write("layers", what="added", n=len(layers)))
        self._connect(project, "layersRemoved", lambda ids: self.write("layers", what="removed", n=len(ids)))
        self._connect(project, "readProject", lambda *_a: self.write("project", what="read"))
        self._connect(project, "cleared", lambda *_a: self.write("project", what="cleared"))
        self._connect(self.iface, "currentLayerChanged", self._layer_changed)
        canvas = self.iface.mapCanvas()
        self._connect(canvas, "renderStarting", self._render_starting)
        self._connect(canvas, "mapCanvasRefreshed", self._render_done)
        self._connect(QgsApplication.taskManager(), "taskAdded", lambda _id: self.write("task", what="added"))
        self._wire_ribbon()
        self._scan_windows()

    def _wire_ribbon(self):
        """Quellen von Neuaufbauten und Tab-Wechsel verbinden; nach jedem Aufbau erneut (Objekte sind neu)."""
        plugin = self.plugin
        if plugin is None:
            return
        catalog, arrangements, widget = plugin.catalog, plugin.arrangements, plugin.widget
        if catalog is not None and catalog is not self._wired_catalog:
            self._wired_catalog = catalog
            catalog.track_causes(True)
            catalog.diff_texts = not self.anonymize
            self._connect(catalog, "changed", self._catalog_changed)
            self._connect(catalog, "replaced", lambda keys: self.write("trigger", src="extensions.replaced",
                                                                       n=len(keys)))
        if arrangements is not None and arrangements is not self._wired_arr:
            self._wired_arr = arrangements
            self._connect(arrangements, "changed", lambda: self.write("trigger", src="arrangements.changed"))
        if widget is not None and widget is not self._wired_widget:
            self._wired_widget = widget
            self._connect(widget.tabbar, "currentChanged", self._tab_changed)

    def _catalog_changed(self):
        """Auslöser mit dem, was sich geändert hat (Strukturdiff) und welche Ereignisse den Suchlauf anstießen."""
        catalog = self._wired_catalog
        diff = getattr(catalog, "last_diff", None) if alive(catalog) else None
        causes = getattr(catalog, "last_causes", None) if alive(catalog) else None
        self.write("trigger", src="extensions.changed", diff=diff or {}, causes=list(causes or []))

    def _tab_changed(self, index):
        widget = self._wired_widget
        try:
            tab = widget.tab_ids()[index] if 0 <= index < len(widget.tab_ids()) else "?"
        except Exception:
            tab = "?"
        self.write("tab", id=tab)

    def _layer_changed(self, layer):
        if layer is None:
            self.write("layer", kind="none")
            return
        try:
            self.write("layer", kind=layer_kind(layer), lid=self._lid(layer), editable=bool(layer.isEditable())
                       if hasattr(layer, "isEditable") else False)
        except Exception:
            self.write("layer", kind="?")

    def _render_starting(self):
        self._render_start = time.perf_counter()

    def _render_done(self):
        if self._render_start is not None:
            ms = (time.perf_counter() - self._render_start) * 1000.0
            self._render_start = None
            self.write("render", ms=round(ms, 1), layers=len(self.iface.mapCanvas().layers()))

    def _app_state(self, state):
        self.write("app", state=int(getattr(state, "value", state)))

    def _focus_changed(self, _old, new):
        self._scan_windows()
        if new is None:
            return
        cls = new.window().metaObject().className()
        if cls != self._focus_cls:
            self._focus_cls = cls
            self.write("focus", cls=cls, widget=new.metaObject().className())

    def _scan_windows(self):
        """Neue und verschwundene Fenster der obersten Ebene (Klassennamen)."""
        now = {}
        for widget in QApplication.topLevelWidgets():
            if widget.isVisible():
                now[id(widget)] = widget.metaObject().className()
        for key, cls in now.items():
            if key not in self._windows and self._windows:
                self.write("win_open", cls=cls)
        for key, cls in self._windows.items():
            if key not in now:
                self.write("win_close", cls=cls)
        self._windows = now

    # Hüllen um Ribbon-Funktionen
    def _patch(self, owner, name, label=None, after=None, did=None):
        original = getattr(owner, name, None)
        if original is None:
            return
        label = label or "%s.%s" % (getattr(owner, "__name__", "?"), name)
        profiler = self

        @functools.wraps(original)
        def wrapper(*args, **kwargs):
            if not profiler.running:
                return original(*args, **kwargs)
            start = time.perf_counter()
            before = did(args) if did is not None else None
            try:
                return original(*args, **kwargs)
            finally:
                extra = {}
                if did is not None:
                    extra["did"] = bool(did(args) != before)
                profiler.write("func", name=label, ms=round((time.perf_counter() - start) * 1000.0, 2), **extra)
                if after is not None:
                    try:
                        after(args)
                    except Exception as exc:  # die Messung darf den Aufruf nie stören
                        log.info_later("profiling %s: %s" % (label, exc))

        setattr(owner, name, wrapper)
        self._patches.append((owner, name, original))

    def _patch_all(self):
        from .. import designer_ribbon, plugin as plugin_mod
        from . import extensions
        rebuilt = (lambda args: args[0].rebuild_ms)
        wire = (lambda args: self._wire_ribbon())
        self._patch(plugin_mod.RibbonPlugin, "_rebuild", did=rebuilt)
        self._patch(plugin_mod.RibbonPlugin, "_build", after=wire)
        self._patch(plugin_mod.RibbonPlugin, "_teardown")
        self._patch(plugin_mod, "keep_foreign_wrappers", label="keep_foreign_wrappers")
        self._patch(designer_ribbon, "keep_foreign_wrappers", label="keep_foreign_wrappers(layout)")
        self._patch(designer_ribbon.DesignerRibbons, "_rebuild", did=(lambda args: len(args[0]._pending)))
        self._patch(designer_ribbon.DesignerRibbon, "build", label="DesignerRibbon.build")
        self._patch(designer_ribbon.DesignerRibbon, "teardown", label="DesignerRibbon.teardown")
        self._patch(extensions.ExtensionCatalog, "scan", label="ExtensionCatalog.scan")
        self._patch(extensions.ExtensionCatalog, "_watch", label="ExtensionCatalog._watch")
        from . import action_resolver
        self._patch(action_resolver.ActionResolver, "refresh", label="ActionResolver.refresh")

    def _unpatch_all(self):
        for owner, name, original in reversed(self._patches):
            setattr(owner, name, original)
        self._patches = []


def _qt_version():
    from qgis.PyQt.QtCore import QT_VERSION_STR
    return QT_VERSION_STR


def _ribbon_version():
    path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "metadata.txt")
    try:
        with io.open(path, encoding="utf-8") as fh:
            for line in fh:
                if line.startswith("version="):
                    return line.strip().split("=", 1)[1]
    except OSError:
        pass
    return "?"


# Einfache Bedienung für die Python-Konsole
def start(folder=None, clicks=False, anonymize=True, stall_ms=STALL_MS, iface=None, plugin=None):
    """Mitschnitt beginnen; gibt den Pfad der Datei zurück. Ein zweiter Aufruf ändert nichts."""
    global _active
    if _active is not None and _active.running:
        return _active.path
    import qgis.utils
    iface = iface or qgis.utils.iface
    plugin = plugin or qgis.utils.plugins.get("qgis_ribbon")
    _active = Profiler(iface, folder=folder, clicks=clicks, anonymize=anonymize, stall_ms=stall_ms, plugin=plugin)
    _active.start()
    message = tr("Ribbon profiling started. Recording to: %s") % _active.path
    QgsMessageLog.logMessage(message, LOG_TAG, Qgis.MessageLevel.Info)
    try:
        iface.messageBar().pushMessage(LOG_TAG, message, level=Qgis.MessageLevel.Info, duration=10)
    except (AttributeError, RuntimeError):  # ohne Hauptfenster bleibt nur das Protokoll
        pass
    return _active.path


def stop():
    """Mitschnitt beenden und Bericht schreiben; gibt (Mitschnitt, Bericht) zurück, None ohne Aufnahme."""
    global _active
    if _active is None:
        return None
    profiler, _active = _active, None
    paths = profiler.stop()
    message = tr("Ribbon profiling finished. Report: %s") % paths[1]
    QgsMessageLog.logMessage(message, LOG_TAG, Qgis.MessageLevel.Info)
    try:
        profiler.iface.messageBar().pushMessage(LOG_TAG, message, level=Qgis.MessageLevel.Info, duration=15)
    except (AttributeError, RuntimeError):
        pass
    return paths


def running():
    return _active is not None and _active.running


def autostart_wanted():
    """Umgebungsvariable ``QGIS_RIBBON_PROFILE`` gesetzt (``1``, oder ``clicks`` mit Mausklicks und Tasten)."""
    return os.environ.get(ENV_SWITCH, "").strip().lower() not in ("", "0", "false", "no")


def maybe_autostart(iface, plugin=None):
    """Aufnahme beginnen, wenn die Umgebungsvariable gesetzt ist."""
    if not autostart_wanted():
        return None
    clicks = os.environ.get(ENV_SWITCH, "").strip().lower() == "clicks"
    return start(iface=iface, clicks=clicks, plugin=plugin)
