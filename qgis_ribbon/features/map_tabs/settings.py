"""Einstellungen der Kartenreiter ohne das Ribbon (im Gesamtplugin liefert ``UserSettings`` dieselben Aufrufe)."""
from ...kit.flags import PREFIX, Flags

KEY_VISIBLE = PREFIX + "kartenreiter/sichtbar"
KEY_FILTER = PREFIX + "kartenreiter/nur_themenlayer"
KEY_AUTO_SAVE = PREFIX + "kartenreiter/ins_thema_uebernehmen"


class MapTabsSettings(Flags):
    def map_tabs_visible(self):
        return self.flag(KEY_VISIBLE, True)

    def set_map_tabs_visible(self, on):
        self.set_flag(KEY_VISIBLE, on, True)

    def map_tabs_filter(self):
        return self.flag(KEY_FILTER, False)

    def set_map_tabs_filter(self, on):
        self.set_flag(KEY_FILTER, on, False)

    def map_tabs_auto_save(self):
        return self.flag(KEY_AUTO_SAVE, True)

    def set_map_tabs_auto_save(self, on):
        self.set_flag(KEY_AUTO_SAVE, on, True)
