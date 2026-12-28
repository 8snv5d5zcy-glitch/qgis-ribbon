"""Projektansicht (Reiter „Project“): Schalter im Ribbon-Kopf und Vollfläche mit Seitenleiste.

Der Schalter steht ganz links vor den Reitern, in der Akzentfarbe. Ein Klick legt eine Fläche über alles unter
dem Ribbon-Kopf (Ribbon-Seite, Karte, Bedienfelder); Esc, „Back to Map“, der Schalter selbst oder ein Klick
auf einen Reiter schließen sie. Die Fläche ist ein Kindfenster des Hauptfensters: die Karte bleibt
unberührt, beim Schließen ist der alte Zustand sofort wieder da. ``uninstall()`` entfernt alles wieder.
"""

import os

from qgis.PyQt.QtCore import QEvent, QObject, QRectF, QSize, Qt, QTimer, QUrl
from qgis.PyQt.QtGui import QColor, QDesktopServices, QFont, QFontMetrics, QKeySequence, QPainter, QPixmap
from qgis.PyQt.QtWidgets import (QApplication, QFrame, QHBoxLayout, QLabel, QLineEdit, QListWidget,
                                 QListWidgetItem, QMenu, QPushButton, QShortcut, QSizePolicy, QStackedWidget,
                                 QStatusBar, QStyle, QStyledItemDelegate, QToolButton, QVBoxLayout, QWidget)

from ..core import backstage as core
from ..kit.i18n import tr
from ..kit.theme_tokens import contrast
from ..kit import lifetime
from ..qgis_integration import project_info, recent_projects
from . import icons
from ..kit import theme

SIDE_WIDTH = 220
SWITCH_HEIGHT = 34   # wie die Reiterleiste, damit der Schalter auf einer Linie mit den Reitern steht


class ProjectSwitch(QToolButton):
    """Schalter „Project“: gefüllte Kapsel in der Akzentfarbe, vor den Reitern."""

    PAD = 14

    def __init__(self, label, parent=None):
        QToolButton.__init__(self, parent)
        self.setObjectName("ribbon_project_switch")
        self.setText(label)
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.setAccessibleName(label)
        self.setToolTip(tr("Open the project view: new, open and recent projects"))
        self._font = QFont(self.font())
        self._font.setBold(True)
        self.setFixedHeight(SWITCH_HEIGHT)
        self.setFixedWidth(self._text_width() + 2 * self.PAD)

    def _text_width(self):
        return QFontMetrics(self._font).horizontalAdvance(self.text())

    def sizeHint(self):  # noqa: N802 (Qt)
        return QSize(self.width(), SWITCH_HEIGHT)

    def paintEvent(self, _event):  # noqa: N802 (Qt)
        acc = theme.color("acc")
        fill = QColor(acc)
        if self.isChecked():
            fill = fill.darker(115)
        elif self.underMouse():
            fill = fill.lighter(112)
        ink = QColor(max(("#ffffff", "#101010"), key=lambda c: contrast(c, fill.name())))
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(fill)
        rect = QRectF(0, 3, self.width(), self.height() - 6)
        p.drawRoundedRect(rect, theme.RADIUS, theme.RADIUS)
        if self.hasFocus():
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(ink)
            p.drawRoundedRect(rect.adjusted(2, 2, -2, -2), theme.RADIUS - 2, theme.RADIUS - 2)
        p.setPen(ink)
        p.setFont(self._font)
        p.drawText(rect, int(Qt.AlignmentFlag.AlignCenter), self.text())
        p.end()

    def enterEvent(self, event):  # noqa: N802 (Qt)
        self.update()
        QToolButton.enterEvent(self, event)

    def leaveEvent(self, event):  # noqa: N802 (Qt)
        self.update()
        QToolButton.leaveEvent(self, event)


def panel_qss(t):
    """Stylesheet der Fläche aus den Tokens des Themes."""
    c = lambda token: theme.css(token, t)  # noqa: E731
    return """
QFrame#ribbon_backstage { background: %(win)s; }
QFrame#backstage_side { background: %(surf)s; border-right: 1px solid %(bord)s; }
QLabel#backstage_title { color: %(text)s; font-size: 15px; font-weight: bold; padding: 4px 8px 10px 8px; }
QLabel#backstage_heading { color: %(text)s; font-size: 14px; font-weight: bold; }
QLabel#backstage_empty { color: %(muted)s; padding: 2px 4px; }
QLabel#backstage_value { color: %(text)s; padding: 2px 4px; }
QListWidget { background: transparent; border: none; color: %(text)s; outline: none; }
QListWidget::item { padding: 8px 10px; border-radius: 6px; }
QListWidget::item:hover { background: %(hover)s; }
QListWidget::item:selected { background: %(accS)s; color: %(accT)s; }
QListWidget#backstage_recent::item, QListWidget#backstage_templates::item { border-radius: 0; padding: 0; }
QFrame#backstage_note { background: %(surf)s; border: 1px solid %(bord)s; border-radius: 6px; }
QFrame#backstage_note QLabel { color: %(text)s; }
QLineEdit { background: %(surf)s; color: %(text)s; border: 1px solid %(bord)s; border-radius: 6px; padding: 5px 8px; }
QLineEdit:focus { border-color: %(acc)s; }
QToolButton#backstage_action { color: %(text)s; background: transparent; border: none; border-radius: 6px;
                               padding: 8px 10px; text-align: left; }
QToolButton#backstage_action:hover { background: %(hover)s; }
QToolButton#backstage_action:focus { border: 1px solid %(acc)s; }
QPushButton#backstage_back { color: %(text)s; background: transparent; border: 1px solid %(bord)s;
                             border-radius: 6px; padding: 7px 12px; }
QPushButton#backstage_back:hover { background: %(hover)s; }
QPushButton#backstage_back:focus { border-color: %(acc)s; }
""" % {k: c(k) for k in ("win", "surf", "bord", "text", "muted", "hover", "accS", "accT", "acc", "div")}


ROLE_PATH = Qt.ItemDataRole.UserRole
ROLE_TITLE = Qt.ItemDataRole.UserRole + 1
ROLE_DATE = Qt.ItemDataRole.UserRole + 2     # Text „Today“, „Yesterday“ oder Datum; leer, solange unbekannt
ROLE_PINNED = Qt.ItemDataRole.UserRole + 3
ROLE_MISSING = Qt.ItemDataRole.UserRole + 4  # None: noch nicht geprüft, True: Datei fehlt
ROLE_PREVIEW = Qt.ItemDataRole.UserRole + 5  # QPixmap oder None
ROW_HEIGHT = 76
PREVIEW = QSize(80, 56)


def day_text(label):
    """Anzeigetext zu ``core.day_label``."""
    if label is None:
        return ""
    kind, iso = label
    return {"today": tr("Today"), "yesterday": tr("Yesterday")}.get(kind, iso)


class RecentDelegate(QStyledItemDelegate):
    """Zeile der Zuletzt-Liste: Vorschau oder Platzhalter, Titel, gekürzter Pfad, Datum, Marke „Pinned“."""

    def sizeHint(self, option, index):  # noqa: N802 (Qt)
        return QSize(10, ROW_HEIGHT)   # die Breite bestimmt die Liste (eine Zeile je Viewport-Breite)

    def paint(self, painter, option, index):  # noqa: N802 (Qt)
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = option.rect
        selected = bool(option.state & QStyle.StateFlag.State_Selected)
        hover = bool(option.state & QStyle.StateFlag.State_MouseOver)
        if selected:
            painter.fillRect(rect, QColor(theme.color("accS")))
        elif hover:
            painter.fillRect(rect, QColor(theme.color("hover")))
        missing = index.data(ROLE_MISSING) is True
        text = QColor(theme.color("accT" if selected else "text"))
        muted = QColor(theme.color("muted"))
        if missing:
            text = muted
        thumb = QRectF(rect.left() + 8, rect.top() + (rect.height() - PREVIEW.height()) / 2,
                       PREVIEW.width(), PREVIEW.height())
        pixmap = index.data(ROLE_PREVIEW)
        if pixmap is not None and not pixmap.isNull() and not missing:
            painter.drawPixmap(thumb.toRect(), pixmap)
        else:
            painter.setPen(QColor(theme.color("bord")))
            painter.setBrush(QColor(theme.color("surf")))
            painter.drawRoundedRect(thumb, 4, 4)
            painter.setPen(muted)
            painter.drawText(thumb, int(Qt.AlignmentFlag.AlignCenter), "?" if missing else "QGZ")
        left = int(thumb.right()) + 12
        right = rect.right() - 10
        date = index.data(ROLE_DATE) or ""
        bold = QFont(option.font)
        bold.setBold(True)
        painter.setFont(option.font)
        date_width = QFontMetrics(option.font).horizontalAdvance(date) if date else 0
        if date:
            painter.setPen(muted)
            painter.drawText(QRectF(right - date_width, rect.top() + 12, date_width, 20),
                             int(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter), date)
        title_right = right - date_width - 10
        if index.data(ROLE_PINNED):
            tag = tr("Pinned")
            tag_width = QFontMetrics(option.font).horizontalAdvance(tag) + 14
            tag_rect = QRectF(title_right - tag_width, rect.top() + 14, tag_width, 18)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(theme.color("accS")))
            painter.drawRoundedRect(tag_rect, 9, 9)
            painter.setPen(QColor(theme.color("accT")))
            painter.drawText(tag_rect, int(Qt.AlignmentFlag.AlignCenter), tag)
            title_right -= tag_width + 8
        painter.setFont(bold)
        painter.setPen(text)
        width = max(20, title_right - left)
        title = QFontMetrics(bold).elidedText(index.data(ROLE_TITLE) or "", Qt.TextElideMode.ElideRight, width)
        painter.drawText(QRectF(left, rect.top() + 12, width, 20),
                         int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter), title)
        painter.setFont(option.font)
        painter.setPen(muted)
        detail = tr("File not found") if missing else index.data(ROLE_PATH) or ""
        detail = QFontMetrics(option.font).elidedText(detail, Qt.TextElideMode.ElideMiddle, max(20, right - left))
        painter.drawText(QRectF(left, rect.top() + 36, max(20, right - left), 20),
                         int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter), detail)
        painter.restore()


class StartPage(QWidget):
    """Seite „Start“: Aktionen links, Zuletzt-Liste rechts (Anheften, Entfernen, Suche, fehlende Dateien)."""

    def __init__(self, page, controller, parent=None):
        QWidget.__init__(self, parent)
        self.controller = controller
        row = QHBoxLayout(self)
        row.setContentsMargins(28, 24, 28, 24)
        row.setSpacing(36)

        left = QVBoxLayout()
        left.setSpacing(4)
        heading = QLabel(tr("Start"), self)
        heading.setObjectName("backstage_heading")
        left.addWidget(heading)
        left.addSpacing(6)
        self.actions = []
        for cmd in page.actions:
            button = QToolButton(self)
            button.setObjectName("backstage_action")
            button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
            button.setIconSize(QSize(theme.SMALL_ICON * 2, theme.SMALL_ICON * 2))
            button.setIcon(icons.command_icon(cmd))
            button.setText(cmd.label)
            button.setToolTip(cmd.description or cmd.label)
            button.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
            button.setMinimumWidth(220)
            button.clicked.connect(lambda _checked=False, c=cmd: controller.run_command(c))
            left.addWidget(button)
            self.actions.append(button)
        left.addStretch(1)
        row.addLayout(left)

        right = QVBoxLayout()
        right.setSpacing(8)
        title = QLabel(tr("Recently Opened"), self)
        title.setObjectName("backstage_heading")
        self.search = QLineEdit(self)
        self.search.setPlaceholderText(tr("Search Recent Projects"))
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self.fill)
        self.recent = QListWidget(self)
        self.recent.setObjectName("backstage_recent")
        self.recent.setItemDelegate(RecentDelegate(self.recent))
        self.recent.setMouseTracking(True)
        self.recent.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.recent.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.recent.customContextMenuRequested.connect(self._menu)
        self.recent.itemActivated.connect(self._activated)
        self.empty = QLabel(tr("No recent projects"), self)
        self.empty.setObjectName("backstage_empty")
        self.note = QFrame(self)
        self.note.setObjectName("backstage_note")
        note_row = QHBoxLayout(self.note)
        note_row.setContentsMargins(10, 6, 10, 6)
        self.note_text = QLabel("", self.note)
        self.note_text.setWordWrap(True)
        self.note_remove = QPushButton(tr("Remove from List"), self.note)
        self.note_remove.setObjectName("backstage_back")
        self.note_remove.clicked.connect(self._remove_noted)
        note_row.addWidget(self.note_text, 1)
        note_row.addWidget(self.note_remove)
        self.note.hide()
        right.addWidget(title)
        right.addWidget(self.search)
        right.addWidget(self.note)
        right.addWidget(self.recent, 1)
        right.addWidget(self.empty)
        row.addLayout(right, 1)
        self.entries = []
        self._noted = None
        self._info = {}      # Pfad -> (vorhanden, Änderungszeit oder None), vom Hintergrundthread
        self.checker = recent_projects.FileChecker(self)
        self.checker.checked.connect(self._checked)

    def stop(self):
        self.checker.stop()

    def load(self, entries):
        self.entries = list(entries)
        self._info = {}
        self.search.clear()
        self.note.hide()
        self.fill()
        self.checker.start([e.path for e in core.visible_entries(self.entries)])

    def fill(self, *_args):
        shown = core.visible_entries(self.entries, self.search.text())
        keep = self.current_path()
        self.recent.clear()
        for e in shown:
            item = QListWidgetItem()
            item.setData(ROLE_PATH, e.path)
            item.setData(ROLE_TITLE, e.name)
            item.setData(ROLE_PINNED, e.pinned)
            if e.preview and os.path.isfile(e.preview):
                pixmap = QPixmap(e.preview)
                if not pixmap.isNull():
                    item.setData(ROLE_PREVIEW, pixmap.scaled(PREVIEW, Qt.AspectRatioMode.KeepAspectRatio,
                                                             Qt.TransformationMode.SmoothTransformation))
            info = self._info.get(e.path)
            if info is not None:
                item.setData(ROLE_MISSING, not info[0])
                item.setData(ROLE_DATE, day_text(core.day_label(info[1])))
            item.setToolTip(e.path)
            item.setSizeHint(QSize(100, ROW_HEIGHT))
            self.recent.addItem(item)
        if shown:
            self.recent.setCurrentRow(self.row_of(keep) if keep else 0)
        self.recent.setVisible(bool(shown))
        self.empty.setVisible(not shown)
        self.empty.setText(tr("No recent projects") if not self.entries else tr("No matching projects"))

    def row_of(self, path):
        for i in range(self.recent.count()):
            if self.recent.item(i).data(ROLE_PATH) == path:
                return i
        return 0

    def current_path(self):
        item = self.recent.currentItem()
        return item.data(ROLE_PATH) if item is not None else None

    def _checked(self, path, exists, mtime):
        self._info[path] = (exists, mtime if mtime >= 0 else None)
        for i in range(self.recent.count()):
            item = self.recent.item(i)
            if item.data(ROLE_PATH) == path:
                item.setData(ROLE_MISSING, not exists)
                item.setData(ROLE_DATE, day_text(core.day_label(self._info[path][1])))

    def _is_missing(self, path):
        info = self._info.get(path)
        return info is not None and not info[0]

    def _activated(self, item):
        path = item.data(ROLE_PATH)
        if self._is_missing(path):
            self._noted = path
            self.note_text.setText(tr("File not found: %s") % path)
            self.note.show()
            return
        self.note.hide()
        self.controller.open_path(path)

    def _remove_noted(self):
        if self._noted is not None:
            self.remove_entry(self._noted)
            self._noted = None
            self.note.hide()

    # Eintrag ändern
    def remove_entry(self, path):
        recent_projects.remove(path)
        self.entries = core.without(self.entries, path)
        self.fill()

    def toggle_pin(self, path):
        pinned = not any(e.pinned for e in self.entries if e.path == path)
        recent_projects.set_pinned(path, pinned)
        self.entries = core.with_pin(self.entries, path, pinned)
        self.fill()

    def remove_current(self):
        path = self.current_path()
        if path is not None:
            self.remove_entry(path)

    def keyPressEvent(self, event):  # noqa: N802 (Qt)
        if event.key() == Qt.Key.Key_Delete and self.recent.hasFocus():
            self.remove_current()
            return
        QWidget.keyPressEvent(self, event)

    def _menu(self, pos):
        item = self.recent.itemAt(pos)
        if item is None:
            return
        path = item.data(ROLE_PATH)
        pinned = bool(item.data(ROLE_PINNED))
        missing = self._is_missing(path)
        menu = QMenu(self.recent)
        if not missing:
            menu.addAction(tr("Open"), lambda: self.controller.open_path(path))
            menu.addAction(tr("Show in Folder"), lambda: self.controller.show_folder(path))
        menu.addAction(tr("Unpin") if pinned else tr("Pin to Top"), lambda: self.toggle_pin(path))
        menu.addAction(tr("Remove from List"), lambda: self.remove_entry(path))
        menu.addAction(tr("Copy Path"), lambda: QApplication.clipboard().setText(path))
        menu.exec(self.recent.viewport().mapToGlobal(pos))

    def focus_first(self):
        if self.actions:
            self.actions[0].setFocus()
        else:
            self.search.setFocus()


class TemplatesPage(QWidget):
    """Seite „Templates“: Projektvorlagen aus dem Vorlagenordner von QGIS; ein Klick legt ein neues Projekt an."""

    def __init__(self, page, controller, parent=None):
        QWidget.__init__(self, parent)
        self.controller = controller
        col = QVBoxLayout(self)
        col.setContentsMargins(28, 24, 28, 24)
        col.setSpacing(8)
        heading = QLabel(page.label, self)
        heading.setObjectName("backstage_heading")
        self.where = QLabel("", self)
        self.where.setObjectName("backstage_empty")
        self.where.setWordWrap(True)
        self.where.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.list = QListWidget(self)
        self.list.setObjectName("backstage_templates")
        self.list.setItemDelegate(RecentDelegate(self.list))
        self.list.setMouseTracking(True)
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.list.itemActivated.connect(self._activated)
        self.empty = QLabel("", self)
        self.empty.setObjectName("backstage_empty")
        self.empty.setWordWrap(True)
        col.addWidget(heading)
        col.addWidget(self.where)
        col.addWidget(self.list, 1)
        col.addWidget(self.empty)
        self.spacer = col.addStretch(1) or col.count() - 1
        self.col = col

    def load(self, _entries=None):
        folder = recent_projects.templates_dir()
        found = recent_projects.templates(folder)
        self.where.setText(tr("Templates folder: %s") % folder.replace("\\", "/"))
        self.list.clear()
        for path in found:
            item = QListWidgetItem()
            item.setData(ROLE_PATH, path)
            item.setData(ROLE_TITLE, core.template_name(path))
            item.setToolTip(path)
            item.setSizeHint(QSize(100, ROW_HEIGHT))
            self.list.addItem(item)
        if found:
            self.list.setCurrentRow(0)
        self.list.setVisible(bool(found))
        self.col.setStretch(self.col.indexOf(self.list), 1 if found else 0)
        self.col.setStretch(self.spacer, 0 if found else 1)
        self.empty.setVisible(not found)
        self.empty.setText(tr("No project templates yet. Save a project as a template in the folder shown above "
                              "and it will appear here."))

    def _activated(self, item):
        self.controller.open_template(item.data(ROLE_PATH))

    def focus_first(self):
        (self.list if self.list.count() else self).setFocus()

    def stop(self):
        pass


def summary_rows(kind):
    """Zeilen (Schlüssel, Beschriftung) der Kurzübersicht einer Seitenart."""
    if kind == "save":
        return (("path", tr("File")), ("modified", tr("Last saved")), ("dirty", tr("Unsaved changes")))
    if kind == "properties":
        return (("title", tr("Title")), ("path", tr("File")), ("crs", tr("Coordinate reference system")),
                ("layers", tr("Layers")))
    if kind == "info":
        return (("version", tr("Ribbon version")),)
    return ()


def builtin_buttons(kind):
    """Knöpfe für Funktionen des Ribbons selbst (Kennung, Text, Hinweis)."""
    if kind == "settings":
        return (("ribbon_settings", tr("Ribbon Settings"),
                 tr("Open the settings of the ribbon: look, keyboard, tabs.")),
                ("ribbon_customize", tr("Customize Ribbon"), tr("Edit tabs, groups and commands of the ribbon.")))
    if kind == "info":
        return (("ribbon_help", tr("Guide"), tr("Open the guide of the ribbon.")),)
    return ()


def summary_text(key, info):
    """Anzeigetext eines Werts aus ``project_info.summary`` (oder der Version)."""
    value = info.get(key)
    if key == "path":
        return value.replace("\\", "/") if value else tr("Not saved yet")
    if key == "dirty":
        return tr("Yes") if value else tr("No")
    if key == "modified":
        return value or "-"
    if key == "crs":
        return ("%s  %s" % (value, info.get("crs_name") or "")).strip() if value else "-"
    if key == "title":
        return value or "-"
    return str(value) if value not in (None, "") else "-"


class ActionsPage(QWidget):
    """Seite mit großen Knöpfen für Befehle der Definition (Speichern, Ausgabe, Einstellungen, Info), darüber
    je nach Art eine Kurzübersicht (Dateiname, Titel, KBS ...). Knöpfe schließen die Fläche und führen dann aus."""

    def __init__(self, page, controller, parent=None):
        QWidget.__init__(self, parent)
        self.controller = controller
        self.kind = page.kind
        col = QVBoxLayout(self)
        col.setContentsMargins(28, 24, 28, 24)
        col.setSpacing(6)
        heading = QLabel(page.label, self)
        heading.setObjectName("backstage_heading")
        col.addWidget(heading)
        col.addSpacing(4)
        self.values = {}
        for key, text in summary_rows(page.kind):
            row = QHBoxLayout()
            name = QLabel(text, self)
            name.setObjectName("backstage_empty")
            name.setMinimumWidth(200)
            value = QLabel("", self)
            value.setObjectName("backstage_value")
            value.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            value.setWordWrap(True)
            row.addWidget(name)
            row.addWidget(value, 1)
            col.addLayout(row)
            self.values[key] = value
        if self.values:
            col.addSpacing(10)
        self.actions = []
        for cmd in page.actions:
            button = self._card(col, cmd.label, cmd.description, icons.command_icon(cmd))
            button.clicked.connect(lambda _checked=False, c=cmd: controller.run_command(c))
            self.actions.append(button)
        self.builtins = {}
        for ident, text, tip in builtin_buttons(page.kind):
            button = self._card(col, text, tip, icons.ui_icon("hilfe") if ident == "ribbon_help" else None)
            button.clicked.connect(lambda _checked=False, i=ident: controller.run_builtin(i))
            self.builtins[ident] = button
        col.addStretch(1)

    def _card(self, col, text, tip, icon):
        button = QToolButton(self)
        button.setObjectName("backstage_action")
        button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        button.setIconSize(QSize(theme.SMALL_ICON * 2, theme.SMALL_ICON * 2))
        if icon is not None:
            button.setIcon(icon)
        button.setText(text)
        button.setToolTip(tip or text)
        button.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
        button.setMinimumWidth(280)
        col.addWidget(button)
        if tip:
            note = QLabel(tip, self)
            note.setObjectName("backstage_empty")
            note.setWordWrap(True)
            note.setContentsMargins(46, 0, 0, 6)
            col.addWidget(note)
        return button

    def load(self, _entries=None):
        if not self.values:
            return
        info = dict(project_info.summary())
        info["version"] = project_info.plugin_version()
        for key, label in self.values.items():
            label.setText(summary_text(key, info))

    def focus_first(self):
        buttons = self.actions + list(self.builtins.values())
        (buttons[0] if buttons else self).setFocus()

    def stop(self):
        pass


PAGE_KINDS = {"start": StartPage, "templates": TemplatesPage, "actions": ActionsPage, "save": ActionsPage,
              "properties": ActionsPage, "settings": ActionsPage, "info": ActionsPage}


class BackstagePanel(QFrame):
    """Die Fläche: Seitenleiste mit den Seiten, rechts die gewählte Seite."""

    def __init__(self, backstage, controller, parent):
        QFrame.__init__(self, parent)
        self.setObjectName("ribbon_backstage")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.backstage = backstage
        self.opening = False   # ``BackstageController.open`` lädt die Seite selbst
        self.state = core.BackstageState(backstage.pages)
        outer = QHBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        side = QFrame(self)
        side.setObjectName("backstage_side")
        side.setFixedWidth(SIDE_WIDTH)
        col = QVBoxLayout(side)
        col.setContentsMargins(10, 14, 10, 14)
        title = QLabel(backstage.label, side)
        title.setObjectName("backstage_title")
        self.pages_list = QListWidget(side)
        self.pages_list.setObjectName("backstage_pages")
        self.pages_list.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.back = QPushButton(tr("Back to Map"), side)
        self.back.setObjectName("backstage_back")
        self.back.clicked.connect(controller.close)
        col.addWidget(title)
        col.addWidget(self.pages_list, 1)
        col.addWidget(self.back)

        self.stack = QStackedWidget(self)
        self.pages = {}
        for page in backstage.pages:
            item = QListWidgetItem(page.label)
            item.setData(Qt.ItemDataRole.UserRole, page.id)
            self.pages_list.addItem(item)
            widget = PAGE_KINDS[page.kind](page, controller, self.stack)
            self.pages[page.id] = widget
            self.stack.addWidget(widget)
        self.pages_list.currentItemChanged.connect(self._page_chosen)
        outer.addWidget(side)
        outer.addWidget(self.stack, 1)
        self.shortcut = QShortcut(QKeySequence("Esc"), self)
        self.shortcut.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        self.shortcut.activated.connect(controller.close)
        self.show_page(self.state.current)

    def _page_chosen(self, current, _previous):
        if current is not None:
            self.show_page(current.data(Qt.ItemDataRole.UserRole))
            page = self.current_page()
            if page is not None and self.state.is_open and not self.opening:
                page.load(recent_projects.read())

    def show_page(self, page_id):
        if not self.state.select(page_id) or page_id not in self.pages:
            return
        self.stack.setCurrentWidget(self.pages[page_id])
        for i in range(self.pages_list.count()):
            if self.pages_list.item(i).data(Qt.ItemDataRole.UserRole) == page_id:
                self.pages_list.setCurrentRow(i)

    def current_page(self):
        return self.pages.get(self.state.current)

    def focus_inside(self):
        """Fokus auf das erste Bedienelement der Fläche (Seitenleiste, wenn die Seite keines hat)."""
        page = self.current_page()
        if page is not None:
            page.focus_first()
        else:
            self.pages_list.setFocus()

    def focusNextPrevChild(self, forward):  # noqa: N802 (Qt)
        """Tab bleibt in der Fläche: die verdeckte Karte und die Bedienfelder bekommen keinen Fokus."""
        QFrame.focusNextPrevChild(self, forward)
        focus = QApplication.focusWidget()
        if focus is None or not self.isAncestorOf(focus):
            self.focus_inside()
        return True


class BackstageController(QObject):
    """Verbindet Schalter, Fläche und Hauptfenster; ``uninstall()`` stellt den Ausgangszustand her."""

    def __init__(self, ribbon_widget, iface, backstage, resolver, parent=None):
        QObject.__init__(self, parent)
        self.widget = ribbon_widget
        self.iface = iface
        self.mw = iface.mainWindow()
        self.backstage = backstage
        self.resolver = resolver
        self.panel = None
        self._installed = False
        self._focus = None   # Widget, das vor dem Öffnen den Fokus hatte

    def install(self):
        if self._installed:
            return
        self.panel = BackstagePanel(self.backstage, self, self.mw)
        self.panel.setStyleSheet(panel_qss(theme.current()))
        self.panel.hide()
        self.mw.installEventFilter(self)
        self.widget.projectRequested.connect(self.toggle)
        self.widget.tabbar.tabBarClicked.connect(self._tab_clicked)
        self.widget.themes.changed.connect(self.apply_theme)
        self._installed = True

    def uninstall(self):
        if not self._installed:
            return
        self._installed = False
        for signal, slot in ((self.widget.projectRequested, self.toggle),
                             (self.widget.tabbar.tabBarClicked, self._tab_clicked),
                             (self.widget.themes.changed, self.apply_theme)):
            try:
                signal.disconnect(slot)
            except (TypeError, RuntimeError):
                pass
        self.mw.removeEventFilter(self)
        self.widget.set_project_open(False)
        if self.panel is not None:
            for page in self.panel.pages.values():
                page.stop()
            self.panel.hide()
            self.panel.setParent(None)
            lifetime.dispose(self.panel)
            self.panel = None

    # Anzeigen
    @property
    def is_open(self):
        return self.panel is not None and self.panel.state.is_open

    def toggle(self):
        if self.is_open:
            self.close()
        else:
            self.open()

    def open(self, page=None):
        if self.panel is None:
            return
        if not self.panel.state.is_open:
            self._focus = QApplication.focusWidget()
        self.panel.state.open(page)
        self.panel.opening = True
        try:
            self.panel.show_page(self.panel.state.current)
        finally:
            self.panel.opening = False
        page = self.panel.current_page()
        if page is not None:
            page.load(recent_projects.read())
        self.place()
        self.panel.show()
        self.panel.raise_()
        self.widget.set_project_open(True)
        self.panel.focus_inside()

    def close(self, *_args):
        if self.panel is None or not self.panel.state.is_open:
            return
        self.panel.state.close()
        self.panel.hide()
        self.widget.set_project_open(False)
        focus, self._focus = self._focus, None
        if focus is not None:
            try:
                focus.setFocus()
            except RuntimeError:   # Widget ist inzwischen gelöscht
                pass

    def place(self):
        """Fläche unter den Ribbon-Kopf, bis zur Statusleiste."""
        if self.panel is None:
            return
        top = self.widget.header.mapTo(self.mw, self.widget.header.rect().bottomLeft()).y()
        bottom = self.mw.height()
        status = self.mw.findChild(QStatusBar)   # nicht ``statusBar()``: das legt eine fehlende Leiste an
        if status is not None and status.isVisible():
            bottom = status.geometry().top()
        self.panel.setGeometry(0, top, self.mw.width(), max(0, bottom - top))

    def apply_theme(self):
        if self.panel is not None:
            self.panel.setStyleSheet(panel_qss(theme.current()))

    def _tab_clicked(self, _index):
        self.close()

    def eventFilter(self, obj, event):  # noqa: N802 (Qt)
        if obj is self.mw and self.is_open and event.type() in (QEvent.Type.Resize, QEvent.Type.LayoutRequest):
            self.place()
        return False

    # Aktionen der Start-Seite
    def run_command(self, cmd):
        """Befehl ausführen, nachdem die Fläche zu ist (Dialoge öffnen sonst darunter)."""
        self.close()
        QTimer.singleShot(0, lambda: self._trigger(cmd))

    def _trigger(self, cmd):
        if self.resolver is not None:
            self.resolver.trigger(cmd)
            self.widget.ctx.after_trigger(cmd)

    def run_builtin(self, ident):
        """Funktionen des Ribbons selbst (Einstellungen, Anpassen, Anleitung) nach dem Schließen der Fläche."""
        self.close()
        QTimer.singleShot(0, lambda: self._builtin(ident))

    def _builtin(self, ident):
        action = {"ribbon_settings": self.widget.open_settings,
                  "ribbon_customize": self.widget.open_customize_dialog,
                  "ribbon_help": lambda: self.widget.open_help("index")}.get(ident)
        if action is not None and self.panel is not None:
            action()

    def show_folder(self, path):
        folder = os.path.dirname(path)
        if os.path.isdir(folder):
            QDesktopServices.openUrl(QUrl.fromLocalFile(folder))

    def open_template(self, path):
        self.close()
        QTimer.singleShot(0, lambda: recent_projects.open_template(self.iface, path))

    def open_path(self, path):
        self.close()
        QTimer.singleShot(0, lambda: recent_projects.open_project(self.iface, path))
