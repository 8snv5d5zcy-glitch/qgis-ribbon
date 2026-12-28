"""Tabelle der Tastenkürzel (Seite Tastatur der Ribbon-Einstellungen).

Liest bei jedem ``reload`` live aus der Kürzelverwaltung von QGIS (``qgis_integration.shortcut_source``):
Befehl, Kürzel, Standard, Ort im Ribbon und Herkunft, mit Suche, Auswahl und Konflikten
(``core.shortcut_table``). Konflikte: rot (Qt löst keines aus), gelb (nur in einem Kontext).

Bearbeiten (mit ``pending``): Doppelklick oder „Ändern …“ nimmt eine Tastenkombination auf
(``KeyCaptureDialog``), „Entfernen“ und „Standard“. Änderungen stehen zuerst in ``pending``
({Schlüssel: Kürzel}, geteilt mit den anderen Tabellen desselben Fensters) und werden erst mit OK der
Einstellungen in QGIS geschrieben (``KeyboardPage.apply``). Ein Kürzel, das schon ein anderer Befehl
hat, wird dort nach Rückfrage entfernt (``ask``).
"""

import sys

from qgis.PyQt.QtCore import Qt, pyqtSignal
from qgis.PyQt.QtGui import QBrush, QColor, QKeySequence
from qgis.PyQt.QtWidgets import (QAbstractItemView, QComboBox, QDialog, QDialogButtonBox, QHBoxLayout, QHeaderView,
                                 QKeySequenceEdit, QLabel, QLineEdit, QMessageBox, QPushButton, QTreeWidget,
                                 QTreeWidgetItem, QVBoxLayout, QWidget)

from ..core import shortcut_table as st
from ..kit.i18n import tr
from . import keys
from ..kit import lifetime

COL_LABEL, COL_KEY, COL_DEFAULT, COL_PLACE, COL_ORIGIN = range(5)
ROLE_KEY = Qt.ItemDataRole.UserRole + 1
HARD_COLOR = QColor(220, 60, 50)
CONTEXT_COLOR = QColor(215, 150, 20)

SHOW_TEXTS = ((st.SHOW_ALL, tr("All commands")), (st.SHOW_ASSIGNED, tr("With shortcut")),
              (st.SHOW_RIBBON, tr("In the ribbon")), (st.SHOW_CHANGED, tr("Changed")),
              (st.SHOW_CONFLICTS, tr("Conflicts")))


MAC = sys.platform == "darwin"


def display(sequence):
    """Kürzel für die Anzeige (Strg+…, auf dem Mac mit Tastensymbolen); Folgen mit Komma."""
    seq = st.normalize(sequence)
    if not seq:
        return ""
    return ", ".join(keys.text(c) for c in seq.split(", "))


def ask(parent, title, text):
    """Ja/Nein-Rückfrage (Tests ersetzen sie)."""
    answer = QMessageBox.question(parent, title, text, QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
    return answer == QMessageBox.StandardButton.Yes


def warn(parent, title, text):
    QMessageBox.warning(parent, title, text)


class KeyCaptureDialog(QDialog):
    """Neue Tastenkombination aufnehmen; zeigt sofort, mit wem sie kollidiert."""

    def __init__(self, entry, entries, parent=None):
        QDialog.__init__(self, parent)
        self.setWindowTitle(tr("Shortcut for “%s”") % entry.label)
        self.entry = entry
        self.entries = entries
        lay = QVBoxLayout(self)
        lay.addWidget(QLabel(tr("Press the new key combination:"), self))
        self.edit = QKeySequenceEdit(self)
        self.edit.setObjectName("ribbon_shortcut_capture")
        if entry.sequence:
            self.edit.setKeySequence(QKeySequence(entry.sequence, QKeySequence.SequenceFormat.PortableText))
        lay.addWidget(self.edit)
        self.hint = QLabel(self)
        self.hint.setObjectName("ribbon_shortcut_hint")
        self.hint.setWordWrap(True)
        lay.addWidget(self.hint)
        self.buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel,
                                        self)
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)
        lay.addWidget(self.buttons)
        self.edit.keySequenceChanged.connect(self._update)
        self._update()
        self.edit.setFocus()

    def sequence(self):
        return st.normalize(self.edit.keySequence().toString(QKeySequence.SequenceFormat.PortableText)) or ""

    def _update(self, *_args):
        error, hits, hint = st.check(self.entries, self.entry.key, self.sequence(), MAC)
        lines = [error] if error else []
        for other, level in hits:
            if level == st.HARD:
                lines.append(tr("Already used by “%s”.") % other.label)
            else:
                lines.append(tr("Also used by “%s” (outside georeferencing).") % other.label)
        if hint:
            lines.append(hint)
        self.hint.setText("\n".join(lines))
        self.buttons.button(QDialogButtonBox.StandardButton.Ok).setEnabled(error is None)


class ShortcutTable(QWidget):
    """``source()`` liefert die Einträge (``core.shortcut_table.Entry``); ``context_filter``: nur dieser
    Kontext (``None`` = alle). ``pending``: gemeinsames dict der Änderungen (None = nur lesen)."""

    changed = pyqtSignal()
    edited = pyqtSignal()       # ``pending`` geändert: andere Tabellen desselben Fensters neu zeichnen

    def __init__(self, source, parent=None, context_filter=None, empty_text=None, pending=None):
        QWidget.__init__(self, parent)
        self.source = source
        self.pending = pending
        self.base = {}
        self.context_filter = context_filter
        self.entries = []
        self.found = {}
        self._items = {}
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        bar = QHBoxLayout()
        self.search = QLineEdit(self)
        self.search.setObjectName("ribbon_shortcut_search")
        self.search.setPlaceholderText(tr("Search command or shortcut (e.g. %s)") % keys.text("Ctrl+S"))
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self.refilter)
        bar.addWidget(self.search, 1)
        self.show_box = QComboBox(self)
        self.show_box.setObjectName("ribbon_shortcut_show")
        for value, text in SHOW_TEXTS:
            self.show_box.addItem(text, value)
        self.show_box.setCurrentIndex(self.show_box.findData(st.SHOW_ASSIGNED))
        self.show_box.currentIndexChanged.connect(self.refilter)
        bar.addWidget(self.show_box)
        lay.addLayout(bar)
        self.tree = QTreeWidget(self)
        self.tree.setObjectName("ribbon_shortcut_table")
        self.tree.setRootIsDecorated(False)
        self.tree.setUniformRowHeights(True)
        self.tree.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.tree.setHeaderLabels([tr("Command"), tr("Shortcut"), tr("Default"), tr("In the ribbon"), tr("From")])
        header = self.tree.header()
        header.setStretchLastSection(False)
        for col in (COL_LABEL, COL_PLACE):    # teilen sich den Rest; lange Orte verdrängen die Namen nicht
            header.setSectionResizeMode(col, QHeaderView.ResizeMode.Stretch)
        for col in (COL_KEY, COL_DEFAULT, COL_ORIGIN):
            header.setSectionResizeMode(col, QHeaderView.ResizeMode.ResizeToContents)
        lay.addWidget(self.tree, 1)
        if pending is not None:
            row = QHBoxLayout()
            self.change_button = QPushButton(tr("Change …"), self)
            self.change_button.setObjectName("ribbon_shortcut_change")
            self.change_button.clicked.connect(lambda: self.change())
            self.remove_button = QPushButton(tr("Remove"), self)
            self.remove_button.setObjectName("ribbon_shortcut_remove")
            self.remove_button.clicked.connect(lambda: self.set_sequence(self.current_key(), ""))
            self.default_button = QPushButton(tr("Default"), self)
            self.default_button.setObjectName("ribbon_shortcut_default")
            self.default_button.setToolTip(tr("Back to the shortcut QGIS or the plugin gives this command."))
            self.default_button.clicked.connect(self.reset_current)
            for b in (self.change_button, self.remove_button, self.default_button):
                row.addWidget(b)
            row.addStretch(1)
            lay.addLayout(row)
            self.tree.itemDoubleClicked.connect(lambda item, _col: self.change(item.data(COL_LABEL, ROLE_KEY)))
            self.tree.currentItemChanged.connect(self._update_buttons)
        self.status = QLabel(self)
        self.status.setObjectName("ribbon_shortcut_status")
        self.status.setWordWrap(True)
        lay.addWidget(self.status)
        self.empty_text = empty_text
        self.reload()

    # Daten
    def reload(self):
        """Neu aus QGIS lesen (nach Änderungen hier oder im QGIS-Dialog)."""
        stored = list(self.source() or [])
        self.base = {e.key: e for e in stored}
        everything = st.with_changes(stored, self.pending)
        # Konflikte über alle Einträge des Fensters, auch wenn die Tabelle nur einen Kontext zeigt
        self.all_entries = everything
        self.found = st.conflicts(everything)
        self._index = {e.key: e for e in everything}
        if self.context_filter is not None:
            everything = [e for e in everything if e.context == self.context_filter]
        self.entries = sorted(everything, key=st.sort_key)
        self.refilter()

    def entry(self, key):
        return self._index.get(key)

    def refilter(self, *_args):
        current = self.current_key()
        self.tree.clear()
        self._items = {}
        rows = st.filtered(self.entries, self.search.text(), self.show_box.currentData(), self.found)
        for e in rows:
            item = QTreeWidgetItem([e.label, display(e.sequence), display(e.default), e.place, st.origin_text(e)])
            item.setData(COL_LABEL, ROLE_KEY, e.key)
            item.setToolTip(COL_LABEL, "%s\n%s" % (e.label, e.key))
            item.setToolTip(COL_PLACE, e.place)
            if self.pending and e.key in self.pending:
                font = item.font(COL_KEY)
                font.setBold(True)
                item.setFont(COL_KEY, font)
                item.setToolTip(COL_KEY, tr("Changed, saved with OK"))
            level = st.worst(self.found.get(e.key))
            if level is not None:
                brush = QBrush(HARD_COLOR if level == st.HARD else CONTEXT_COLOR)
                item.setForeground(COL_KEY, brush)
                item.setToolTip(COL_KEY, st.conflict_text(e, self.found[e.key], self._index))
            self.tree.addTopLevelItem(item)
            self._items[e.key] = item
        if current in self._items:
            self.tree.setCurrentItem(self._items[current])
        self._update_status(len(rows))
        self._update_buttons()
        self.changed.emit()

    def refresh(self):
        """Neu zeichnen mit den Änderungen (ohne QGIS neu zu lesen)."""
        stored = list(self.base.values())
        everything = st.with_changes(stored, self.pending)
        self.all_entries = everything
        self.found = st.conflicts(everything)
        self._index = {e.key: e for e in everything}
        if self.context_filter is not None:
            everything = [e for e in everything if e.context == self.context_filter]
        self.entries = sorted(everything, key=st.sort_key)
        self.refilter()

    # Bearbeiten
    def _update_buttons(self, *_args):
        if self.pending is None:
            return
        e = self.entry(self.current_key())
        self.change_button.setEnabled(e is not None)
        self.remove_button.setEnabled(e is not None and bool(e.sequence))
        self.default_button.setEnabled(e is not None and st.normalize(e.sequence) != st.normalize(e.default))

    def change(self, key=None):
        key = key or self.current_key()
        e = self.entry(key)
        if e is None or self.pending is None:
            return False
        dlg = KeyCaptureDialog(e, self.all_entries, self)
        try:
            if dlg.exec() != QDialog.DialogCode.Accepted:
                return False
            return self.set_sequence(key, dlg.sequence())
        finally:
            lifetime.dispose(dlg)

    def reset_current(self):
        e = self.entry(self.current_key())
        if e is not None:
            self.set_sequence(e.key, e.default)

    def set_sequence(self, key, sequence):
        """Kürzel vormerken; bei einem Konflikt nachfragen und das Kürzel dort entfernen. False = nichts geändert."""
        e = self.entry(key)
        if e is None or self.pending is None:
            return False
        error, hits, _hint = st.check(self.all_entries, key, sequence, MAC)
        if error:
            warn(self, tr("Keyboard Shortcut"), error)
            return False
        seq = st.normalize(sequence) or ""
        hard = [other for other, level in hits if level == st.HARD]
        if hard:
            names = ", ".join(tr("“%s”") % o.label for o in hard)
            if not ask(self, tr("Keyboard Shortcut"), tr("%s is already used by %s. Remove it there and use it for "
                                                         "“%s”?") % (display(seq), names, e.label)):
                return False
            for other in hard:
                self._mark(other.key, "")
        self._mark(key, seq)
        self.refresh()
        self.edited.emit()
        return True

    def _mark(self, key, seq):
        stored = self.base.get(key)
        if stored is not None and st.normalize(stored.sequence) == st.normalize(seq):
            self.pending.pop(key, None)      # wieder wie in QGIS: nichts zu schreiben
        else:
            self.pending[key] = seq

    def current_key(self):
        item = self.tree.currentItem()
        return item.data(COL_LABEL, ROLE_KEY) if item is not None else None

    def _update_status(self, shown):
        if not self.entries and self.empty_text:
            self.status.setText(self.empty_text)
            return
        assigned = len([e for e in self.entries if e.sequence])
        shown_keys = {e.key for e in self.entries}
        hard = len([k for k, f in self.found.items() if k in shown_keys and st.worst(f) == st.HARD])
        text = tr("%d of %d commands shown, %d with shortcut.") % (shown, len(self.entries), assigned)
        if hard:
            text += " " + tr("%d shortcuts are used twice and do nothing (red).") % hard
        self.status.setText(text)
