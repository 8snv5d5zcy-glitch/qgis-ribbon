"""Kartenreiter als Funktion: Steuerung (``MapTabController``) und Reiterleiste (``MapTabsUi``)."""
from ...kit import lifetime
from ...kit.feature import Feature
from .bar import MapTabsUi
from .controller import MapTabController


class MapTabsFeature(Feature):
    ID = "map_tabs"

    def start(self):
        if self.controller is None:
            self.controller = MapTabController(self.iface, self.settings)
            self.controller.start()
        return True

    def install(self):
        if self.controller is None or self.ui is not None:
            return self.ui is not None
        self.ui = MapTabsUi(self.iface, self.controller, self.settings)
        if not self.ui.install():   # Mittelteil unbekannt: ohne Kartenreiter
            self.stop()
            return False
        return True

    def stop(self):
        if self.ui is not None:
            self.ui.uninstall()
            self.ui = None
        if self.controller is not None:
            self.controller.stop()
            lifetime.dispose(self.controller)
            self.controller = None
