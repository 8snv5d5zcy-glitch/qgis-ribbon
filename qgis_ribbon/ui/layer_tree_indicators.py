"""Hellere Hinweis-Symbole im Layerbaum („Kontur für ganz QGIS“, dunkel).

Rechts am Layer zeigt QGIS Indikatoren (Filter aktiv, temporärer Layer,
Notizen, eingebettet …). Ihre Icons sind QGIS-Theme-Icons in dunklem Grau
(``#2c2c2c``) auf einem Hintergrund aus ``Midlight`` und ``Base`` der
Palette. Mit der dunklen Anwendungspalette (``WholeTheme``) stehen sie dunkel
auf dunkel. Die Palette erreicht die Icons nicht, ein Stylesheet auch nicht:
Die Layerliste zeichnet sie selbst mit ``QIcon.paint``.

Darum ersetzt ``IndicatorTint`` die Icons der Indikatoren
(``QgsLayerTreeView.indicators(node)``, ``setIcon``) durch aufgehellte Kopien:
Pixel dunkler als die Mitte bekommen die gespiegelte Helligkeit, Farbton,
Sättigung und Deckkraft bleiben (Grau wird hellgrau, Rot hellrot).

Nachziehen ohne Polling: QGIS legt Indikatoren an oder setzt ihr Icon neu
(``addIndicator``, ``setIcon``) und zeichnet die Liste danach sofort neu.
Ein Ereignisfilter am Viewport sieht dieses Zeichnen, prüft die Icons nur
lesend und ersetzt neue erst nach dem Zeichnen (ein ``setIcon`` währenddessen
löste ein verschachteltes Neuzeichnen aus).

Zurücknehmen: Zu jedem hellen Icon ist das Original gemerkt. ``restore``
setzt an jedem Indikator, der noch ein helles Icon trägt, das Original
wieder (dasselbe ``QIcon``, gleicher ``cacheKey``). Hat QGIS ein Icon
inzwischen selbst neu gesetzt, bleibt es. Gemerkt werden nur Icons, keine
Indikatoren: die gehören QGIS und können jederzeit gelöscht werden.
"""

import colorsys

from qgis.PyQt.QtCore import QEvent, QObject, QRect, Qt, QTimer
from qgis.PyQt.QtGui import QIcon, QImage, QPainter, QPixmap

# Größen der hellen Icons (Pixel); die Layerliste zeichnet sie je nach Zeilenhöhe
# und Bildschirmskalierung etwa 14–40 Pixel groß, Qt wählt die passende
SIZES = (16, 20, 24, 32, 40, 48)


def lighter_rgba(argb):
    """Ein Pixel (``0xAARRGGBB``): dunkle Farben mit gespiegelter Helligkeit, sonst unverändert."""
    a = (argb >> 24) & 0xFF
    if a == 0:
        return argb
    r, g, b = (argb >> 16) & 0xFF, (argb >> 8) & 0xFF, argb & 0xFF
    h, light, s = colorsys.rgb_to_hls(r / 255.0, g / 255.0, b / 255.0)
    if light >= 0.5:
        return argb
    r, g, b = colorsys.hls_to_rgb(h, 1.0 - light, s)
    return (a << 24) | (round(r * 255) << 16) | (round(g * 255) << 8) | round(b * 255)


def lighten_image(image):
    """Aufgehellte Kopie eines Bildes (Deckkraft je Pixel bleibt)."""
    img = image.convertToFormat(QImage.Format.Format_ARGB32)
    done = {}
    for y in range(img.height()):
        for x in range(img.width()):
            px = img.pixel(x, y)
            new = done.get(px)
            if new is None:
                new = done[px] = lighter_rgba(px)
            if new != px:
                img.setPixel(x, y, new)
    return img


def light_icon(icon):
    """Aufgehelltes Icon in den Größen ``SIZES`` (aus dem Original gerendert, nicht skaliert)."""
    out = QIcon()
    for size in SIZES:
        img = QImage(size, size, QImage.Format.Format_ARGB32_Premultiplied)
        img.fill(Qt.GlobalColor.transparent)
        painter = QPainter(img)
        icon.paint(painter, QRect(0, 0, size, size))
        painter.end()
        out.addPixmap(QPixmap.fromImage(lighten_image(img)))
    return out


class IndicatorTint(QObject):
    """Ersetzt die Indikator-Icons einer Layerliste durch helle und nimmt das exakt zurück."""

    def __init__(self, view):
        QObject.__init__(self)
        self.view = view
        self.active = False
        self._light = {}        # cacheKey des Originals -> helles Icon
        self._original = {}     # cacheKey des hellen Icons -> Original
        self._pending = False

    def update(self, on):
        if on:
            self.install()
        else:
            self.restore()

    def install(self):
        if self.active or self.view is None:
            return
        self.active = True
        self.view.viewport().installEventFilter(self)
        self.sync()

    def _indicators(self):
        view = self.view
        model = view.layerTreeModel()
        if model is None:
            return
        nodes = [model.rootGroup()]
        while nodes:
            node = nodes.pop()
            for indicator in view.indicators(node):
                yield indicator
            nodes.extend(node.children())

    def _is_new(self, icon):
        return not icon.isNull() and icon.cacheKey() not in self._original

    def eventFilter(self, obj, event):  # noqa: N802 (Qt)
        if (event.type() == QEvent.Type.Paint and self.active and not self._pending
                and any(self._is_new(i.icon()) for i in self._indicators())):
            self._pending = True
            QTimer.singleShot(0, self._deferred)
        return False

    def _deferred(self):
        self._pending = False
        if self.active:
            try:
                self.sync()
            except RuntimeError:
                pass   # Layerliste schon gelöscht (Beenden)

    def sync(self):
        """Alle Indikatoren mit noch nicht ersetztem Icon auf das helle umstellen."""
        changed = False
        for indicator in self._indicators():
            icon = indicator.icon()
            if not self._is_new(icon):
                continue
            light = self._light.get(icon.cacheKey())
            if light is None:
                light = self._light[icon.cacheKey()] = light_icon(icon)
                self._original[light.cacheKey()] = icon
            self._set_icon(indicator, light)
            changed = True
        if changed:
            self.view.viewport().update()

    @staticmethod
    def _set_icon(indicator, icon):
        # Ohne „changed“: die Layerliste zeichnete sonst je Indikator sofort neu (repaint)
        indicator.blockSignals(True)
        try:
            indicator.setIcon(icon)
        finally:
            indicator.blockSignals(False)

    def restore(self):
        if not self.active:
            return
        self.active = False
        try:
            self.view.viewport().removeEventFilter(self)
            for indicator in self._indicators():
                original = self._original.get(indicator.icon().cacheKey())
                if original is not None:
                    self._set_icon(indicator, original)
            self.view.viewport().update()
        except RuntimeError:
            pass   # Layerliste schon gelöscht (Beenden)
        self._light.clear()
        self._original.clear()
