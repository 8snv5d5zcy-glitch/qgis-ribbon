"""Tests mit echtem QGIS (headless, ohne QGIS-Hauptfenster).

Laufen nur im Python der QGIS-Installation, z. B. über ``tools/qgis_pytest.cmd``.
In anderen Umgebungen (``.venv``) werden sie übersprungen.

Statt ``QgisApp`` stellt ``fake_iface`` ein Hauptfenster mit QGIS-ähnlichen
Toolbars, Aktionen, Docks und Menüs bereit.
"""
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)


def _real_qgis():
    try:
        from qgis.core import QgsApplication
    except ImportError:
        return False
    return hasattr(QgsApplication, "processingRegistry")


if not _real_qgis():
    collect_ignore_glob = ["test_*.py"]
else:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from qgis.core import QgsApplication, QgsSettings
    from qgis.gui import QgsMapCanvas, QgsMessageBar
    from qgis.PyQt.QtCore import QEvent, QObject, QSettings, Qt, pyqtSignal
    from qgis.PyQt.QtWidgets import (QAction, QActionGroup, QDockWidget, QMainWindow, QMenu,
                                     QToolBar, QWidget)

    _APP = None

    # Das Nachbau-QGIS entsteht in Python; ``sip.ispycreated`` hielte jede seiner Aktionen
    # für die eines Plugins. Was als QGIS gilt, trägt diese Eigenschaft (``native``).
    NATIVE = "ribbonTestNative"

    def native(*objs):
        """Objekte als „von QGIS erzeugt“ markieren (nicht als Plugin-Aktion zählen)."""
        for obj in objs:
            obj.setProperty(NATIVE, True)
        return objs[0] if len(objs) == 1 else objs

    from qgis_ribbon.qgis_integration import extensions as _extensions
    _from_python = _extensions.from_python

    def _test_from_python(obj):
        try:
            if obj.property(NATIVE):
                return False
        except (AttributeError, RuntimeError):
            return False
        return _from_python(obj)

    _extensions.from_python = _test_from_python

    @pytest.fixture(scope="session", autouse=True)
    def qgis_app():
        global _APP
        if QgsApplication.instance() is None:
            _APP = QgsApplication([], True)
            _APP.initQgis()
            from qgis.analysis import QgsNativeAlgorithms
            QgsApplication.processingRegistry().addProvider(QgsNativeAlgorithms())
        yield QgsApplication.instance()
        # Ausstehendes deleteLater noch mit lebender Anwendung ausführen: Sonst liefe es unter Qt6
        # (Linux) erst im Exit-Handler nach ihrem Abbau und stürzte dort ab (Rückgabewert 139)
        QgsApplication.processEvents()
        QgsApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)

    class FakeIface(QObject):
        initializationCompleted = pyqtSignal()
        currentLayerChanged = pyqtSignal(object)
        layoutDesignerOpened = pyqtSignal(object)
        layoutDesignerWillBeClosed = pyqtSignal(object)

        def __init__(self, mw):
            QObject.__init__(self)
            self.signals = self
            self.designers_open = []
            self._mw = mw
            self._bar = QgsMessageBar(mw)
            self._canvas = QgsMapCanvas(mw)
            self.active_layer = None
            self.calls = []
            # Layerliste wie in QGIS von Anfang an vorhanden (zählt zum Ausgangszustand)
            from qgis.core import QgsLayerTreeModel, QgsProject
            from qgis.gui import QgsLayerTreeView
            self._view = QgsLayerTreeView(mw)
            self._view.setModel(QgsLayerTreeModel(QgsProject.instance().layerTreeRoot(), self._view))

        def mainWindow(self):
            return self._mw

        def openLayoutDesigners(self):
            return list(self.designers_open)

        def messageBar(self):
            return self._bar

        def mapCanvas(self):
            return self._canvas

        def activeLayer(self):
            return self.active_layer

        def set_active_layer(self, layer):
            """Wie QGIS: aktiven Layer setzen und ``currentLayerChanged`` senden."""
            self.active_layer = layer
            self.currentLayerChanged.emit(layer)

        def layerTreeView(self):
            return self._view

        def select_group(self, group):
            """Wie ein Klick auf eine Gruppe der Layerliste: kein aktiver Layer, Gruppe aktuell."""
            view = self.layerTreeView()
            self.active_layer = None
            view.setCurrentIndex(view.node2index(group))
            self.currentLayerChanged.emit(None)

        def showLayerProperties(self, layer, page=""):
            self.calls.append(("showLayerProperties", layer, page))

        def showOptionsDialog(self, parent=None, currentPage=""):
            self.calls.append(("showOptionsDialog", parent, currentPage))

        def showProjectPropertiesDialog(self, currentPage=""):
            self.calls.append(("showProjectPropertiesDialog", currentPage))

        def locatorSearch(self, text):
            self.calls.append(("locatorSearch", text))

        def viewMenu(self):
            return self._mw.findChild(QMenu, "mViewMenu")

        def pluginHelpMenu(self):
            return self._mw.findChild(QMenu, "mPluginHelpMenu")

        def addDockWidget(self, area, dock):
            self._mw.addDockWidget(area, dock)

        def removeDockWidget(self, dock):
            self._mw.removeDockWidget(dock)

    def _action(mw, name, text, checkable=False):
        act = QAction(text, mw)
        act.setObjectName(name)
        act.setCheckable(checkable)
        return act

    def build_main_window():
        mw = QMainWindow()
        mw.setObjectName("QgisApp")
        mw.setCentralWidget(QWidget(mw))
        mw.resize(1200, 800)

        file_tb = QToolBar("Projekt", mw)
        file_tb.setObjectName("mFileToolBar")
        for name, text in (("mActionNewProject", "&Neu"), ("mActionSaveProject", "&Speichern")):
            file_tb.addAction(_action(mw, name, text))
        mw.addToolBar(Qt.ToolBarArea.TopToolBarArea, file_tb)

        nav_tb = QToolBar("Navigation", mw)
        nav_tb.setObjectName("mMapNavToolBar")
        group = QActionGroup(mw)
        group.setExclusive(True)
        for name, text in (("mActionPan", "Karte verschieben"), ("mActionZoomIn", "Hineinzoomen")):
            act = _action(mw, name, text, checkable=True)
            group.addAction(act)
            nav_tb.addAction(act)
        mw.findChild(QAction, "mActionPan").setChecked(True)
        mw.addToolBar(Qt.ToolBarArea.TopToolBarArea, nav_tb)

        mw.addToolBarBreak(Qt.ToolBarArea.TopToolBarArea)
        plugin_tb = QToolBar("Erweiterungen", mw)
        plugin_tb.setObjectName("mPluginToolBar")
        mw.addToolBar(Qt.ToolBarArea.TopToolBarArea, plugin_tb)

        digi_tb = QToolBar("Digitalisierung", mw)
        digi_tb.setObjectName("mDigitizeToolBar")
        delete = _action(mw, "mActionDeleteSelected", "Ausgewähltes löschen")
        delete.setEnabled(False)
        digi_tb.addAction(delete)
        mw.addToolBar(Qt.ToolBarArea.TopToolBarArea, digi_tb)
        digi_tb.hide()  # war schon vor dem Ribbon ausgeblendet

        dock = QDockWidget("Layer", mw)
        dock.setObjectName("Layers")
        mw.addDockWidget(Qt.DockWidgetArea.LeftDockWidgetArea, dock)

        menu = QMenu("Layer hinzufügen", mw)
        menu.setObjectName("mAddLayerMenu")
        menu.addAction(_action(mw, "mActionAddOgrLayer", "Vektorlayer hinzufügen…"))
        mw.menuBar().addMenu(menu)

        view = QMenu("Ansicht", mw)
        view.setObjectName("mViewMenu")
        view.addAction(_action(mw, "mActionZoomFullExtent", "Volle Ausdehnung"))
        mw.menuBar().addMenu(view)

        help_menu = QMenu("Hilfe", mw)
        help_menu.setObjectName("mHelpMenu")
        plugin_help = help_menu.addMenu("Erweiterungen")
        plugin_help.setObjectName("mPluginHelpMenu")
        mw.menuBar().addMenu(help_menu)

        plugin_act = QAction("Werkzeugkiste", mw)
        plugin_act.setObjectName("toolboxAction")
        plugin_tb.addAction(plugin_act)
        for obj in mw.findChildren(QObject):
            native(obj)
        return mw

    @pytest.fixture(autouse=True)
    def no_rebuild_delays(monkeypatch):
        """Katalog ohne Ruhezeit, Neuaufbau ohne Mindestabstand: Tests prüfen nach ``settle`` sofort.

        Die Verzögerungen selbst prüft ``test_neuaufbau.py`` (setzt die Werte dort zurück).
        """
        from qgis_ribbon import plugin as _plugin
        monkeypatch.setattr(_extensions, "DEBOUNCE_MS", 0)
        monkeypatch.setattr(_plugin, "REBUILD_GAP_MS", 0)
        monkeypatch.setattr(_plugin, "REBUILD_GAP_MAX_MS", 0)
        # Anker der Aktivierungswache verschwinden mit ``deleteLater``, das nur eine laufende Schleife
        # abarbeitet; Tests ohne Schleife ließen sie liegen und hielten Neuaufbauten späterer Tests auf.
        # Darum jeder Test mit frischer Wache (die alte ruft nach ``stop`` nichts mehr auf)
        from qgis_ribbon.kit import activation_guard
        activation_guard.stop()

    @pytest.fixture
    def main_window(qgis_app):
        mw = build_main_window()
        mw.show()
        QgsApplication.processEvents()
        yield mw
        mw.close()
        mw.deleteLater()
        QgsApplication.processEvents()

    @pytest.fixture
    def fake_iface(main_window):
        return FakeIface(main_window)

    @pytest.fixture
    def layers(tmp_path):
        """Vektorlayer, Tabelle und Rasterlayer (Speicher bzw. kleines GeoTIFF)."""
        from osgeo import gdal
        gdal.UseExceptions()
        from qgis.core import QgsFeature, QgsGeometry, QgsPointXY, QgsRasterLayer, QgsVectorLayer
        vector = QgsVectorLayer("Point?crs=EPSG:4326&field=name:string", "Punkte", "memory")
        feats = []
        for i in range(3):
            f = QgsFeature(vector.fields())
            f.setGeometry(QgsGeometry.fromPointXY(QgsPointXY(i, i)))
            f.setAttributes(["p%d" % i])
            feats.append(f)
        vector.dataProvider().addFeatures(feats)
        table = QgsVectorLayer("None?field=wert:integer", "Tabelle", "memory")
        path = str(tmp_path / "raster.tif")
        ds = gdal.GetDriverByName("GTiff").Create(path, 4, 4, 1, gdal.GDT_Byte)
        ds.SetGeoTransform((0, 1, 0, 4, 0, -1))
        ds = None
        raster = QgsRasterLayer(path, "Raster")
        assert vector.isValid() and table.isValid() and raster.isValid()
        return {"vector": vector, "table": table, "raster": raster}

    @pytest.fixture
    def settings(tmp_path):
        """Eigene INI-Datei, damit Tests das echte QGIS-Profil nicht berühren."""
        return QgsSettings(str(tmp_path / "settings.ini"), QSettings.Format.IniFormat)
