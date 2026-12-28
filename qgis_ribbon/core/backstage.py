"""Projektansicht (Reiter „Project“): Zustand und Zuletzt-Liste, ohne QGIS.

Die Ansicht ist eine Vollfläche mit Seitenleiste. Hier steht, was sich ohne Oberfläche prüfen lässt:
welche Seite offen ist und wie die Zuletzt-Liste sortiert und gefiltert wird.
"""

import os
from dataclasses import dataclass
from datetime import date, datetime
from typing import Optional, Tuple

MAX_RECENT = 50   # QGIS hält ohnehin nur wenige Einträge; mehr zeichnet die Liste nicht


@dataclass(frozen=True)
class RecentEntry:
    """Ein Eintrag der Zuletzt-Liste."""

    path: str
    title: str = ""
    pinned: bool = False
    preview: str = ""    # Pfad eines Vorschaubilds, falls QGIS eines abgelegt hat

    @property
    def name(self):
        """Anzeigename: Projekttitel, sonst Dateiname ohne Endung."""
        return self.title.strip() or os.path.splitext(os.path.basename(self.path))[0] or self.path

    @property
    def folder(self):
        return os.path.dirname(self.path)


def day_label(timestamp, today: Optional[date] = None):
    """("today" | "yesterday" | "date", ISO-Datum) für einen Zeitstempel; ``None`` wenn unbekannt."""
    if timestamp is None:
        return None
    try:
        day = datetime.fromtimestamp(timestamp).date()
    except (OverflowError, OSError, ValueError):
        return None
    today = today or date.today()
    delta = (today - day).days
    kind = "today" if delta == 0 else "yesterday" if delta == 1 else "date"
    return kind, day.isoformat()


def file_info(path):
    """(vorhanden, Änderungszeit oder None); blockiert bei Netzpfaden, darum nur aus einem Thread aufrufen."""
    try:
        return True, os.stat(path).st_mtime
    except OSError:
        return False, None


def template_name(path):
    """Titel einer Projektvorlage aus dem Dateinamen."""
    return os.path.splitext(os.path.basename(path))[0].replace("_", " ").strip() or path


def sort_entries(entries):
    """Angeheftete zuerst, danach nach QGIS-Reihenfolge (zuletzt verwendet vorn); stabil."""
    items = list(entries)
    return [e for e in items if e.pinned] + [e for e in items if not e.pinned]


def without(entries, path):
    """Einträge ohne ``path`` (Schrägstriche gleich behandelt)."""
    key = path.replace("\\", "/")
    return [e for e in entries if e.path.replace("\\", "/") != key]


def with_pin(entries, path, pinned):
    """Einträge, bei denen ``path`` angeheftet oder gelöst ist."""
    key = path.replace("\\", "/")
    return [RecentEntry(e.path, e.title, pinned, e.preview) if e.path.replace("\\", "/") == key else e
            for e in entries]


def filter_entries(entries, text):
    """Einträge, deren Name oder Pfad alle Wörter von ``text`` enthält (ohne Groß-/Kleinschreibung)."""
    words = (text or "").lower().replace("\\", "/").split()
    if not words:
        return list(entries)
    out = []
    for e in entries:
        hay = ("%s %s" % (e.name, e.path)).lower().replace("\\", "/")
        if all(w in hay for w in words):
            out.append(e)
    return out


def visible_entries(entries, text="", limit=MAX_RECENT):
    return filter_entries(sort_entries(entries), text)[:limit]


class BackstageState:
    """Welche Seite offen ist und ob die Ansicht gezeigt wird."""

    def __init__(self, pages, first=None):
        self.pages: Tuple = tuple(pages)
        ids = [p.id for p in self.pages]
        self.current = first if first in ids else (ids[0] if ids else None)
        self.is_open = False

    def open(self, page=None):
        self.is_open = True
        if page is not None and any(p.id == page for p in self.pages):
            self.current = page
        return self.current

    def close(self):
        """Schließen; True, wenn sie offen war."""
        was_open, self.is_open = self.is_open, False
        return was_open

    def toggle(self):
        if self.is_open:
            self.close()
        else:
            self.open()
        return self.is_open

    def select(self, page_id):
        if any(p.id == page_id for p in self.pages):
            self.current = page_id
            return True
        return False
