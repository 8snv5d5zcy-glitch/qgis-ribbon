"""Einstellung der Layout-Reiter ohne das Ribbon (im Gesamtplugin liefert ``UserSettings`` dieselben Aufrufe)."""
from ...kit.flags import PREFIX, Flags

KEY_ONE_WINDOW = PREFIX + "layoutreiter/ein_fenster"


class LayoutTabsSettings(Flags):
    def layout_tabs(self):
        return self.flag(KEY_ONE_WINDOW, True)

    def set_layout_tabs(self, on):
        self.set_flag(KEY_ONE_WINDOW, on, True)
