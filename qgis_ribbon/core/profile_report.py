"""Auswertung eines Leistungs-Mitschnitts (``profile-*.jsonl``), ohne qgis-Imports.

Der Mitschnitt entsteht in ``qgis_integration/profiler.py``: eine JSON-Zeile je
Ereignis, ``t`` ist die Zeit in Sekunden seit dem Start, ``k`` die Art. Die
Auswertung zählt Neuaufbauten des Ribbons, Blockaden des Hauptthreads (mit
Verursacher), langsame Ribbon-Funktionen, Fenster- und Layerwechsel, Rendern,
Speicherbereinigung und den Verlauf von Speicher und Objektzahlen.
"""

import io
import json
import math

from ..kit.i18n import tr

# Arten von Ereignissen mit Dauer (Feld ``ms``, ``t`` ist das Ende)
TIMED = ("func", "render", "gc", "stall")
# Funktionen, die einen Neuaufbau des Hauptfensters ausmachen
REBUILD_FUNCS = ("RibbonPlugin._rebuild", "DesignerRibbons._rebuild")
# Punktereignisse, die „etwas tun“ bedeuten (für die Zuordnung von Blockaden)
POINT_GROUPS = {
    "win": ("win_open", "win_close"),
    "focus": ("focus",),
    "layer": ("layer", "layers", "project"),
    "tab": ("tab",),
    "input": ("input",),
}
MARGIN_BEFORE = 0.3   # s: Ereignis kurz vor Beginn der Blockade zählt noch dazu
MARGIN_AFTER = 0.2


def load(path):
    """Zeilen einer JSONL-Datei als Liste von Wörterbüchern; defekte Zeilen (Abbruch) werden übergangen."""
    out = []
    with io.open(path, encoding="utf-8", errors="replace") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            try:
                rec = json.loads(line)
            except ValueError:
                continue
            if isinstance(rec, dict) and "k" in rec:
                out.append(rec)
    return out


def percentile(values, q):
    """q-Quantil (0..1) mit linearer Interpolation; 0 bei leerer Liste."""
    if not values:
        return 0.0
    data = sorted(values)
    pos = (len(data) - 1) * q
    low = int(math.floor(pos))
    high = int(math.ceil(pos))
    if low == high:
        return float(data[low])
    return data[low] + (data[high] - data[low]) * (pos - low)


def spread(values):
    """Anzahl, Summe, Median, 90 %, Maximum."""
    return {"n": len(values), "sum": float(sum(values)), "p50": percentile(values, 0.5),
            "p90": percentile(values, 0.9), "max": float(max(values)) if values else 0.0}


def _span(rec):
    """(Anfang, Ende) in Sekunden eines Ereignisses mit Dauer."""
    end = float(rec.get("t", 0.0))
    return end - float(rec.get("ms", 0.0)) / 1000.0, end


def _overlap(a, b, before=0.0, after=0.0):
    return a[0] - before <= b[1] and b[0] <= a[1] + after


def duration(records):
    """Länge des Mitschnitts in Sekunden."""
    return max([float(r.get("t", 0.0)) for r in records] or [0.0])


def functions(records):
    """Dauern je Funktion: Name -> spread, aus den ``func``-Ereignissen."""
    by = {}
    for rec in records:
        if rec.get("k") == "func":
            by.setdefault(rec.get("name", "?"), []).append(float(rec.get("ms", 0.0)))
    return {name: spread(values) for name, values in by.items()}


def rebuilds(records):
    """Neuaufbauten: Liste der Funktions-Ereignisse, die wirklich etwas aufgebaut haben (``did``)."""
    return [r for r in records if r.get("k") == "func" and r.get("name") in REBUILD_FUNCS and r.get("did", True)]


def triggers(records):
    """Auslöser der Neuaufbauten: Quelle -> Zahl, gezählt je Neuaufbau (alles seit dem vorigen)."""
    out = {}
    sources = [r for r in records if r.get("k") == "trigger"]
    last = -1.0
    for rec in sorted(rebuilds(records), key=lambda r: r.get("t", 0.0)):
        start, end = _span(rec)
        seen = {t.get("src", "?") for t in sources if last <= float(t.get("t", 0.0)) <= start + 0.001}
        for src in (seen or {"?"}):
            out[src] = out.get(src, 0) + 1
        last = end
    return out


def catalog_changes(records):
    """Was den Katalog umbauen ließ: Eintrag (Art, Schlüssel bzw. Feld) -> Zahl, und Ursache -> Zahl.

    Aus ``diff`` und ``causes`` der Auslöser ``extensions.changed``. Ein Schlüssel, der immer
    wieder auftaucht, ist der Kandidat für Neuaufbau-Ketten.
    """
    entries, causes = {}, {}
    for rec in records:
        if rec.get("k") != "trigger" or rec.get("src") != "extensions.changed":
            continue
        diff = rec.get("diff") or {}
        for kind in ("added", "removed"):
            for k in diff.get(kind) or ():
                name = "%s %s" % (kind, k)
                entries[name] = entries.get(name, 0) + 1
        for k, fields in (diff.get("changed") or {}).items():
            name = "changed %s (%s)" % (k, ", ".join(sorted(fields)))
            entries[name] = entries.get(name, 0) + 1
        for kind in ("order", "bars", "tools"):
            if diff.get(kind):
                entries[kind] = entries.get(kind, 0) + 1
        for cause in rec.get("causes") or ():
            causes[cause] = causes.get(cause, 0) + 1
    return entries, causes


def stalls(records):
    return [r for r in records if r.get("k") == "stall"]


def _owner_of(stall):
    """Hauptverursacher einer Blockade: häufigster Besitzer ihrer Stichproben."""
    count = {}
    for sample in stall.get("samples", []):
        owner = sample.get("owner", "native")
        count[owner] = count.get(owner, 0) + int(sample.get("n", 1))
    if not count:
        return "?"
    return max(count.items(), key=lambda kv: kv[1])[0]


def stall_owners(records):
    """Besitzer -> {n, ms}: Zahl und Gesamtdauer der Blockaden je Verursacher."""
    out = {}
    for rec in stalls(records):
        owner = _owner_of(rec)
        entry = out.setdefault(owner, {"n": 0, "ms": 0.0})
        entry["n"] += 1
        entry["ms"] += float(rec.get("ms", 0.0))
    return out


def stall_places(records, limit=8):
    """Häufigste Stellen im Code während Blockaden: [(Stelle, Anzahl Stichproben, Besitzer)]."""
    count = {}
    for rec in stalls(records):
        for sample in rec.get("samples", []):
            stack = sample.get("stack") or []
            place = stack[0] if stack else "(native)"
            key = (place, sample.get("owner", "native"))
            count[key] = count.get(key, 0) + int(sample.get("n", 1))
    ranked = sorted(count.items(), key=lambda kv: -kv[1])[:limit]
    return [(place, n, owner) for (place, owner), n in ranked]


def explain_stalls(records):
    """Womit überschnitt sich jede Blockade? Rückgabe: Name -> {n, ms}, dazu ``none`` ohne Zuordnung.

    Eine Blockade kann mehreren Gruppen angehören (Neuaufbau und Fenster zugleich).
    Gruppen: ``rebuild``, ``render``, ``gc``, ``win``, ``focus``, ``layer``, ``tab``, ``input``, ``none``.
    """
    timed = {"rebuild": [], "render": [], "gc": []}
    points = {name: [] for name in POINT_GROUPS}
    for rec in records:
        kind = rec.get("k")
        if kind == "func" and rec.get("name") in REBUILD_FUNCS and rec.get("did", True):
            timed["rebuild"].append(_span(rec))
        elif kind == "render":
            timed["render"].append(_span(rec))
        elif kind == "gc":
            timed["gc"].append(_span(rec))
        else:
            for name, kinds in POINT_GROUPS.items():
                if kind in kinds:
                    t = float(rec.get("t", 0.0))
                    points[name].append((t, t))
    out = {}

    def add(name, ms):
        entry = out.setdefault(name, {"n": 0, "ms": 0.0})
        entry["n"] += 1
        entry["ms"] += ms

    for st in stalls(records):
        span = _span(st)
        ms = float(st.get("ms", 0.0))
        hit = False
        for name, spans in timed.items():
            if any(_overlap(span, s, 0.0, 0.05) for s in spans):
                add(name, ms)
                hit = True
        for name, spans in points.items():
            if any(_overlap(span, s, MARGIN_BEFORE, MARGIN_AFTER) for s in spans):
                add(name, ms)
                hit = True
        if not hit:
            add("none", ms)
    return out


def counts(records):
    """Zahl der Ereignisse je Art."""
    out = {}
    for rec in records:
        out[rec.get("k")] = out.get(rec.get("k"), 0) + 1
    return out


def windows(records):
    """Geöffnete Fenster nach Klasse -> Zahl."""
    out = {}
    for rec in records:
        if rec.get("k") == "win_open":
            out[rec.get("cls", "?")] = out.get(rec.get("cls", "?"), 0) + 1
    return out


def lag_summary(records):
    """Zusammenfassung der Zählungen alle paar Sekunden: Takte, Verzögerung über 50/100/250 ms, Maximum."""
    total = {"ticks": 0, "n50": 0, "n100": 0, "n250": 0, "max": 0.0}
    for rec in records:
        if rec.get("k") == "lagcount":
            total["ticks"] += int(rec.get("ticks", 0))
            for key in ("n50", "n100", "n250"):
                total[key] += int(rec.get(key, 0))
            total["max"] = max(total["max"], float(rec.get("max_ms", 0.0)))
    return total


def trend(records):
    """Erste und letzte Messung (``snap``) und Zuwachs je Stunde; leer ohne zwei Messungen."""
    snaps = [r for r in records if r.get("k") == "snap"]
    if len(snaps) < 2:
        return {}
    first, last = snaps[0], snaps[-1]
    hours = max((float(last["t"]) - float(first["t"])) / 3600.0, 1e-6)
    out = {}
    for key in ("rss_mb", "layers", "tables", "windows", "qobjects", "pyobjects", "kept", "tasks"):
        if key in first and key in last:
            out[key] = {"first": first[key], "last": last[key],
                        "per_hour": (float(last[key]) - float(first[key])) / hours}
    return out


def summarize(records):
    """Alle Kennzahlen als Wörterbuch (auch als JSON ablegbar)."""
    total = duration(records)
    rb = rebuilds(records)
    rb_ms = [float(r.get("ms", 0.0)) for r in rb]
    st = stalls(records)
    st_ms = [float(r.get("ms", 0.0)) for r in st]
    renders = [float(r["ms"]) for r in records if r.get("k") == "render"]
    gcs = [float(r["ms"]) for r in records if r.get("k") == "gc"]
    return {
        "seconds": total,
        "counts": counts(records),
        "rebuild": spread(rb_ms),
        "triggers": triggers(records),
        "catalog_changes": catalog_changes(records),
        "functions": functions(records),
        "stalls": spread(st_ms),
        "stall_owners": stall_owners(records),
        "stall_places": stall_places(records),
        "stall_explained": explain_stalls(records),
        "lag": lag_summary(records),
        "render": spread(renders),
        "gc": spread(gcs),
        "windows": windows(records),
        "trend": trend(records),
    }


def _fmt_min(seconds):
    return "%.1f min" % (seconds / 60.0)


def _row(name, entry):
    return "  %-46s %5d x  Σ %8.0f ms  Ø %6.1f  p90 %6.1f  max %7.1f" % (
        name[:46], entry["n"], entry["sum"], entry["sum"] / entry["n"] if entry["n"] else 0.0,
        entry["p90"], entry["max"])


def report(records, top=12):
    """Lesbarer Bericht als Text (Sprache über ``tr``)."""
    s = summarize(records)
    lines = []
    out = lines.append
    start = next((r for r in records if r.get("k") == "start"), {})
    out(tr("QGIS Ribbon profile report"))
    out("=" * 60)
    if start:
        out("QGIS %s · Qt %s · Python %s · %s" % (
            start.get("qgis", "?"), start.get("qt", "?"), start.get("python", "?"), start.get("os", "?")))
        out("Ribbon %s · %s" % (start.get("ribbon", "?"), start.get("wall", "")))
    out(tr("Recording length: %s") % _fmt_min(s["seconds"]))
    out("")

    rb = s["rebuild"]
    out(tr("1. Ribbon rebuilds"))
    if rb["n"]:
        share = 100.0 * rb["sum"] / 1000.0 / s["seconds"] if s["seconds"] else 0.0
        out(tr("  %d rebuilds, together %.0f ms (%.2f %% of the time), median %.0f ms, 90 %% %.0f ms, longest %.0f ms")
            % (rb["n"], rb["sum"], share, rb["p50"], rb["p90"], rb["max"]))
        if s["triggers"]:
            out(tr("  Triggers (what announced a rebuild before it ran):"))
            for src, n in sorted(s["triggers"].items(), key=lambda kv: -kv[1]):
                out("    %-40s %d x" % (src, n))
        entries, causes = s["catalog_changes"]
        if entries:
            out(tr("  What changed in the extension catalog (most frequent first):"))
            for name, n in sorted(entries.items(), key=lambda kv: (-kv[1], kv[0]))[:top]:
                out("    %3d x  %s" % (n, name))
        if causes:
            out(tr("  Events before these scans:"))
            for name, n in sorted(causes.items(), key=lambda kv: (-kv[1], kv[0]))[:top]:
                out("    %3d x  %s" % (n, name))
    else:
        out(tr("  No rebuild recorded."))
    out("")

    st = s["stalls"]
    lag = s["lag"]
    out(tr("2. Main thread blocked (QGIS did not react)"))
    out(tr("  Event loop delay: %d of %d checks over 50 ms, %d over 100 ms, %d over 250 ms, longest %.0f ms")
        % (lag["n50"], lag["ticks"], lag["n100"], lag["n250"], lag["max"]))
    if st["n"]:
        out(tr("  %d blockades above the threshold, together %.1f s, median %.0f ms, 90 %% %.0f ms, longest %.0f ms")
            % (st["n"], st["sum"] / 1000.0, st["p50"], st["p90"], st["max"]))
        out(tr("  Culprit by code in the call stack during the blockade:"))
        for owner, entry in sorted(s["stall_owners"].items(), key=lambda kv: -kv[1]["ms"]):
            out("    %-40s %3d x  %8.0f ms" % (_owner_text(owner), entry["n"], entry["ms"]))
        out(tr("  Most frequent places in the code (samples):"))
        for place, n, owner in s["stall_places"]:
            out("    %4d  %s  [%s]" % (n, place, _owner_text(owner)))
        out(tr("  What happened at the same time (a blockade can count several times):"))
        for name, entry in sorted(s["stall_explained"].items(), key=lambda kv: -kv[1]["ms"]):
            out("    %-40s %3d x  %8.0f ms" % (_group_text(name), entry["n"], entry["ms"]))
    else:
        out(tr("  No blockade above the threshold."))
    out("")

    out(tr("3. Slowest functions of the ribbon"))
    funcs = sorted(s["functions"].items(), key=lambda kv: -kv[1]["sum"])[:top]
    if funcs:
        for name, entry in funcs:
            out(_row(name, entry))
    else:
        out(tr("  Nothing recorded."))
    out("")

    out(tr("4. Windows and map"))
    if s["windows"]:
        out(tr("  Opened windows: %s") % ", ".join("%s %d x" % (k, v) for k, v in
                                                   sorted(s["windows"].items(), key=lambda kv: -kv[1])[:top]))
    rd, gc = s["render"], s["gc"]
    if rd["n"]:
        out(tr("  Map redraws: %d, median %.0f ms, 90 %% %.0f ms, longest %.0f ms")
            % (rd["n"], rd["p50"], rd["p90"], rd["max"]))
    if gc["n"]:
        out(tr("  Python garbage collections above the threshold: %d, together %.0f ms, longest %.0f ms")
            % (gc["n"], gc["sum"], gc["max"]))
    out("")

    out(tr("5. Trend (memory and objects, first to last measurement)"))
    if s["trend"]:
        for key, v in s["trend"].items():
            out("  %-10s %10.1f → %10.1f   (%+.1f %s)" % (key, v["first"], v["last"], v["per_hour"], tr("per hour")))
    else:
        out(tr("  Fewer than two measurements."))
    out("")

    out(tr("6. Assessment"))
    for text in verdict(s):
        out("  - " + text)
    return "\n".join(lines) + "\n"


def _owner_text(owner):
    if owner == "ribbon":
        return tr("QGIS Ribbon")
    if owner == "native":
        return tr("QGIS itself (no Python code)")
    if owner == "python":
        return tr("Python / QGIS Python code")
    if owner.startswith("plugin:"):
        return tr("Plugin %s") % owner[7:]
    return owner


def _group_text(name):
    return {
        "rebuild": tr("Ribbon rebuild"), "render": tr("Map redraw"), "gc": tr("Python garbage collection"),
        "win": tr("Window opened or closed"), "focus": tr("Window or focus change"),
        "layer": tr("Layer or project change"), "tab": tr("Ribbon tab change"), "input": tr("Click or key"),
        "none": tr("nothing recorded"),
    }.get(name, name)


def verdict(summary):
    """Kurze Einschätzung in Sätzen: wo liegt die Zeit?"""
    out = []
    total = summary["seconds"] or 1.0
    st = summary["stalls"]
    blocked = st["sum"] / 1000.0
    out.append(tr("Blockades above the threshold took %.1f s of %.0f s (%.1f %%).")
               % (blocked, total, 100.0 * blocked / total))
    owners = summary["stall_owners"]
    if st["n"] and owners:
        name, entry = max(owners.items(), key=lambda kv: kv[1]["ms"])
        out.append(tr("Most blocked time (%.0f %%) was spent in: %s.")
                   % (100.0 * entry["ms"] / max(st["sum"], 1.0), _owner_text(name)))
    explained = summary["stall_explained"]
    rb = explained.get("rebuild")
    if rb and st["sum"]:
        out.append(tr("%d blockades overlap a ribbon rebuild (%.0f %% of the blocked time).")
                   % (rb["n"], 100.0 * rb["ms"] / st["sum"]))
    none = explained.get("none")
    if none and st["sum"] and none["ms"] > 0.5 * st["sum"]:
        out.append(tr("Most blockades have no recorded cause: look at the places in the code and at QGIS itself."))
    rebuild = summary["rebuild"]
    if rebuild["n"] and total >= 600:   # Hochrechnung erst ab zehn Minuten
        per_hour = rebuild["n"] * 3600.0 / total
        if per_hour > 30:
            out.append(tr("The ribbon is rebuilt often (%.0f times per hour): look at the triggers.") % per_hour)
    for key, v in summary["trend"].items():
        if key in ("qobjects", "kept", "pyobjects") and v["first"] and v["last"] > 1.3 * v["first"]:
            out.append(tr("%s grows from %.0f to %.0f: possible leak.") % (key, v["first"], v["last"]))
    return out
