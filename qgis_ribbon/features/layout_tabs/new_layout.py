"""Neues Layout anlegen: leer mit Seitengröße, aus einer Vorlage, Vorlagenmenü (Layout-Reiter und Layout-Ribbon)."""
import os

from qgis.core import Qgis, QgsApplication, QgsLayoutItemPage, QgsPrintLayout, QgsProject, QgsReadWriteContext
from qgis.PyQt.QtCore import QFile, QIODevice
from qgis.PyQt.QtWidgets import QAction, QApplication, QFileDialog, QInputDialog
from qgis.PyQt.QtXml import QDomDocument

from ...kit.i18n import tr

LOG_TAG = "QGIS Ribbon"
NEW_LAYOUT_ACTION = "mActionNewPrintLayout"
NEW_DESIGNER_ACTION = "mActionNewLayout"      # „Neues Layout …“ im Layout-Fenster (3.44 und 4)
ORIENTATIONS = {"landscape": QgsLayoutItemPage.Orientation.Landscape,
                "portrait": QgsLayoutItemPage.Orientation.Portrait}


def set_first_page(layout, size, orientation):
    """Erste Seite auf ``size`` (z. B. „A3“) und ``orientation`` setzen; True bei Erfolg.

    Läuft an einem frischen Layout, deshalb ohne Eintrag im Rückgängig-Verlauf.
    """
    page = layout.pageCollection().page(0)
    if page is None or not page.setPageSize(size, ORIENTATIONS[orientation]):
        return False
    layout.pageCollection().reflow()
    return True


def new_layout(iface, size, orientation):
    """Neues Layout über die QGIS-Aktion anlegen und seine Seite einstellen."""
    action = iface.mainWindow().findChild(QAction, NEW_LAYOUT_ACTION)
    if action is None:
        raise RuntimeError(tr("QGIS action %s not found") % NEW_LAYOUT_ACTION)

    def opened(designer):
        if set_first_page(designer.layout(), size, orientation):
            designer.view().zoomFull()

    iface.layoutDesignerOpened.connect(opened)
    try:
        action.trigger()
    finally:
        iface.layoutDesignerOpened.disconnect(opened)


def template_files():
    """[(Name, Pfad)] der Vorlagen (.qpt) aus den Vorlagenordnern von QGIS, nach Namen sortiert."""
    found = {}
    for folder in QgsApplication.layoutTemplatePaths():
        if os.path.isdir(folder):
            for name in os.listdir(folder):
                stem, ext = os.path.splitext(name)
                if ext.lower() == ".qpt":
                    found.setdefault(stem, os.path.join(folder, name))
    return sorted(found.items(), key=lambda entry: entry[0].lower())


def layout_from_template(project, path, name):
    """Neues Drucklayout ``name`` aus der Vorlage ``path``; Fehler als RuntimeError."""
    document = QDomDocument()
    source = QFile(path)
    if not source.open(QIODevice.OpenModeFlag.ReadOnly):
        raise RuntimeError(path)
    try:
        read = document.setContent(source)
    finally:
        source.close()
    if not (read[0] if isinstance(read, tuple) else read):
        raise RuntimeError(path)
    layout = QgsPrintLayout(project)
    _items, loaded = layout.loadFromTemplate(document, QgsReadWriteContext())
    if not loaded:
        raise RuntimeError(path)
    layout.setName(name)
    layout.undoStack().stack().clear()
    return layout


def new_from_template(iface, path):
    """Name erfragen, Layout aus der Vorlage anlegen und im eigenen Fenster öffnen."""
    project = QgsProject.instance()
    manager = project.layoutManager()
    window = QApplication.activeWindow() or iface.mainWindow()
    title = os.path.splitext(os.path.basename(path))[0]
    name, accepted = QInputDialog.getText(window, tr("New Layout from Template"), tr("Name of the new layout:"),
                                          text=manager.generateUniqueTitle() if manager.layoutByName(title) else title)
    if not accepted or not name.strip():
        return None
    message = None
    layout = None
    if manager.layoutByName(name.strip()) is not None:
        message = tr("A layout with this name already exists: %s") % name.strip()
    else:
        try:
            layout = layout_from_template(project, path, name.strip())
        except RuntimeError:
            message = tr("The template could not be read: %s") % path
    if message is not None:
        iface.messageBar().pushMessage(LOG_TAG, message, level=Qgis.MessageLevel.Warning, duration=8)
        return None
    manager.addLayout(layout)
    iface.openLayoutDesigner(layout)
    return layout


def choose_template(iface):
    """Vorlagendatei wählen und daraus ein neues Layout anlegen."""
    window = QApplication.activeWindow() or iface.mainWindow()
    path, _filter = QFileDialog.getOpenFileName(window, tr("New Layout from Template"), "",
                                                tr("Layout templates") + " (*.qpt)")
    if path:
        new_from_template(iface, path)


def fill_template_menu(iface, menu):
    """Vorlagen der QGIS-Vorlagenordner, darunter „Vorlagendatei wählen …“ (Ribbon und „+“ der Layout-Reiter)."""
    files = template_files()
    for name, path in files:
        menu.addAction(name).triggered.connect(lambda _c=False, p=path: new_from_template(iface, p))
    if not files:
        menu.addAction(tr("No templates found")).setEnabled(False)
    menu.addSeparator()
    menu.addAction(tr("Choose Template File …")).triggered.connect(lambda _c=False: choose_template(iface))


def new_layout_here(iface, window):
    """Neues leeres Layout mit der Namensabfrage von QGIS; aus einem Layout-Fenster über dessen
    Aktion „Neues Layout“ (Abfrage über diesem Fenster), sonst über die des Hauptfensters."""
    action = window.findChild(QAction, NEW_DESIGNER_ACTION) if window is not None else None
    if action is None:
        action = iface.mainWindow().findChild(QAction, NEW_LAYOUT_ACTION)
    if action is None:
        raise RuntimeError(tr("QGIS action %s not found") % ("%s / %s" % (NEW_DESIGNER_ACTION, NEW_LAYOUT_ACTION)))
    action.trigger()
