"""Layout-Reiter als Funktion: alle Layouts eines Projekts in einem Fenster."""
from ...kit import lifetime
from ...kit.feature import Feature
from . import bar
from .controller import LayoutTabController


class LayoutTabsFeature(Feature):
    ID = "layout_tabs"

    def start(self):
        if self.controller is None:
            self.controller = LayoutTabController(self.iface, self.settings, bar_factory=bar.make_bar)
            self.controller.start()
        return True

    def stop(self):
        if self.controller is not None:
            self.controller.stop()
            lifetime.dispose(self.controller)
            self.controller = None
