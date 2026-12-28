"""Kontur-Icons in der Leiste über dem Layer-Bedienfeld.

Die Leiste des Docks „Layers“ (Layergestaltung, Gruppe hinzufügen, Kartenthemen, Legende filtern,
Ausdrucksfilter, Alle aus-/einklappen, Layer/Gruppe löschen) hat in QGIS 3.44 und 4 fast keine
objectNames. Erkannt wird jeder Knopf darum an seinem QGIS-Theme-Icon: Das Icon wird einmal beim
Start mit ``QgsApplication.getThemeIcon(pfad)`` verglichen (Pixel bei 16 px), für jeden Pfad aus dem
Abschnitt ``qgis`` des Icon-Sets. Unbekannte Knöpfe (auch die anderer Plugins) bleiben unberührt.

Wohin das Icon gehört: Knöpfe einer Aktion (``widgetForAction`` mit Icon an der Aktion) bekommen es
an die Aktion, sonst übernimmt der Knopf beim Umschalten wieder das Icon der Aktion (Layergestaltung,
F7). Dieselbe Aktion steht teils auch in QGIS-Menüs; dort erscheint das Motiv ebenfalls (gewollt).
Die Knöpfe ohne Aktions-Icon (Kartenthemen, Legende filtern, Ausdrucksfilter) bekommen es direkt.

Das Icon ist ein ``KonturIconEngine`` mit dem QGIS-Icon als Rückfall: „Eigene Icons“ aus zeichnet
das QGIS-Icon. Das Bedienfeld gehört QGIS: Ohne „Kontur für ganz QGIS“ hat es die Farben von QGIS.
Passt der Modus des Ribbons nicht dazu (Ribbon hell, QGIS dunkel), bleiben die QGIS-Icons
(``refresh(own=False)``), sonst stünde dunkle Kontur auf dunklem Grund. ``refresh()`` (nach einem
Wechsel von Modus, Akzent oder Schalter) setzt die Icons neu, damit die Knöpfe neu zeichnen.
``stop()`` setzt die gemerkten Originale zurück, wo noch unser Icon steht; was QGIS inzwischen selbst
gesetzt hat, bleibt.
"""
from qgis.core import QgsApplication
from qgis.PyQt import sip
from qgis.PyQt.QtCore import Qt
from qgis.PyQt.QtWidgets import QDockWidget, QToolBar, QToolButton

from . import icons

DOCK_NAME = "Layers"
SIZE = 16


def _image(icon):
    return icon.pixmap(SIZE, SIZE).toImage() if icon is not None and not icon.isNull() else None


def theme_path(icon, candidates):
    """Pfad des QGIS-Theme-Icons, das ``icon`` zeigt, oder None. ``candidates``: Pfade oder
    {Pfad: Bild} (Bilder einmal vorberechnet)."""
    img = _image(icon)
    if img is None:
        return None
    images = candidates if isinstance(candidates, dict) else {p: None for p in candidates}
    for path, other in images.items():
        if other is None:
            other = _image(QgsApplication.getThemeIcon(path))
        if other is not None and other == img:
            return path
    return None


class LayerPanelIcons(object):
    def __init__(self, iface):
        self.iface = iface
        self.entries = []        # [(Ziel: QAction oder QToolButton, Original-Icon, Motiv, gesetztes Icon)]

    def candidates(self):
        s = icons.icon_set()
        return dict(s.qgis) if s is not None else {}

    def targets(self):
        """[(Ziel, Original-Icon)] aller Knöpfe der Leiste (Aktion bevorzugt, sonst der Knopf)."""
        mw = self.iface.mainWindow()
        docks = []
        if mw is not None:
            # Docks sind direkte Kinder des Hauptfensters; rekursiv über das ganze Fenster kostete
            # beim Start rund 30 ms (QGIS 3.34, 70 Layer). Rekursiv nur, falls dort keines steht.
            docks = (mw.findChildren(QDockWidget, DOCK_NAME, Qt.FindChildOption.FindDirectChildrenOnly)
                     or mw.findChildren(QDockWidget, DOCK_NAME))
        out = []
        for bar in [b for d in docks for b in d.findChildren(QToolBar)]:
            for act in bar.actions():
                if act.isSeparator():
                    continue
                if not act.icon().isNull():
                    out.append((act, act.icon()))
                    continue
                widget = bar.widgetForAction(act)
                if isinstance(widget, QToolButton) and not widget.icon().isNull():
                    out.append((widget, widget.icon()))
        return out

    def start(self):
        if self.entries:
            return
        mapping = self.candidates()
        if not mapping:
            return
        images = {path: _image(QgsApplication.getThemeIcon(path)) for path in mapping}
        for target, original in self.targets():
            path = theme_path(original, images)
            if path is not None:
                self.entries.append([target, original, mapping[path], None])
        self.refresh()

    def refresh(self, own=True):
        """Icons neu setzen; ``own`` False: die QGIS-Icons (Farben des Ribbons passen nicht zu QGIS)."""
        for entry in self.entries:
            target, original, motif, own_key = entry
            if sip.isdeleted(target):
                continue
            if own_key is not None and target.icon().cacheKey() != own_key:
                continue                            # QGIS hat inzwischen selbst ein Icon gesetzt
            target.setIcon(icons.motif_icon(motif, original) if own else original)
            entry[3] = target.icon().cacheKey()

    def stop(self):
        for target, original, _motif, own in self.entries:
            if sip.isdeleted(target):
                continue
            if target.icon().cacheKey() == own:     # sonst hat QGIS das Icon inzwischen selbst gesetzt
                target.setIcon(original)
        self.entries = []
