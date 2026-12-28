"""Seite „Attributtabelle“ der Ribbon-Einstellungen (Tabellennavigation)."""

from qgis.PyQt.QtWidgets import QCheckBox, QFormLayout, QGroupBox, QSpinBox, QVBoxLayout, QWidget

from ..kit.i18n import tr

TITLE = tr("Attribute Table Navigation")
TIP = tr("Alt+Up/Down and double-click on the row number zoom to the feature; cells are edited only "
         "after a double-click or F2.")


class TableNavPage(QWidget):
    """Schalter und Zoomwerte; ``values()`` liefert sie im Format von ``UserSettings.table_nav``."""

    def __init__(self, values, parent=None):
        super().__init__(parent)
        self.setObjectName("ribbon_table_nav_page")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.keys = QCheckBox(tr("Alt+Up/Down selects the next feature, zooms to it and flashes it"))
        self.header = QCheckBox(tr("Double-click on the row number zooms to the feature"))
        self.edit_guard = QCheckBox(tr("Edit cells only after a double-click or F2, not on the first click"))
        for box, key in ((self.keys, "keys"), (self.header, "header"), (self.edit_guard, "edit_guard")):
            box.setChecked(bool(values[key]))
            layout.addWidget(box)
        group = QGroupBox(tr("Zoom"))
        form = QFormLayout(group)
        self.margin = self._spin(values["margin"], 0, 500, " %")
        self.margin.setToolTip(tr("Space around the feature on each side, in percent of its size."))
        self.min_scale = self._spin(values["min_scale"], 0, 100000000, "", "1:")
        self.min_scale.setSpecialValueText(tr("No limit"))
        self.min_scale.setToolTip(tr("Never zoom in closer than this scale (points and small features)."))
        self.fixed_scale = self._spin(values["fixed_scale"], 0, 100000000, "", "1:")
        self.fixed_scale.setSpecialValueText(tr("Off"))
        self.fixed_scale.setToolTip(tr("Always show the feature at this scale, centred."))
        form.addRow(tr("Margin per side"), self.margin)
        form.addRow(tr("Minimum scale"), self.min_scale)
        form.addRow(tr("Fixed scale"), self.fixed_scale)
        layout.addWidget(group)
        layout.addStretch(1)

    @staticmethod
    def _spin(value, low, high, suffix, prefix=""):
        spin = QSpinBox()
        spin.setRange(low, high)
        spin.setValue(int(value))
        spin.setSuffix(suffix)
        spin.setPrefix(prefix)
        spin.setSingleStep(100 if high > 1000 else 5)
        return spin

    def values(self):
        return {"keys": self.keys.isChecked(), "header": self.header.isChecked(),
                "edit_guard": self.edit_guard.isChecked(), "margin": self.margin.value(),
                "min_scale": self.min_scale.value(), "fixed_scale": self.fixed_scale.value()}
