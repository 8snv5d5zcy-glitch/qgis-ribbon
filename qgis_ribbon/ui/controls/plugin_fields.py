"""Spiegel eingebetteter Felder aus Plugin-Leisten (Combobox, Layer-Combobox, Zahlenfeld).

Das Original bleibt in seiner (ausgeblendeten) Leiste und unverändert; der Ribbon zeigt ein
eigenes Feld daneben:

- Combobox: gleiches Modell (``setModel`` teilt es, neue Einträge erscheinen von selbst).
  Eine Wahl im Spiegel setzt das Original (``setCurrentIndex``, bei der Layer-Combobox
  ``setLayer``, sonst käme ``layerChanged`` nicht) und sendet dort ``activated`` wie ein Klick
  des Nutzers; Plugins hören oft nur darauf.
- Zahlenfeld: Bereich, Schritt, Nachkommastellen, Präfix und Suffix wie das Original (bei jedem Lesen neu);
  ``valueChanged`` in beide Richtungen, ``editingFinished`` des Spiegels wird am Original gesendet.

Änderungen des Originals kommen über den Hub des Ribbons (beim Neuaufbau und Entladen getrennt).
Aktiv/grau folgt dem Original (Ereignisfilter ``EnabledChange``; Qt entfernt ihn mit dem Spiegel).
Ist das Original weg (Plugin entladen), wird der Spiegel grau, bis der Katalog neu aufbaut.
"""

from qgis.PyQt.QtCore import QEvent
from qgis.PyQt.QtWidgets import QComboBox, QDoubleSpinBox, QSpinBox

from ...kit.i18n import tr
from ...kit.signals import alive
from .custom import LayerControl


def copy_format(editor, orig):
    """Bereich, Schritt, Nachkommastellen, Präfix, Suffix und Sondertext des Zahlenfelds übernehmen."""
    if isinstance(orig, QDoubleSpinBox) and isinstance(editor, QDoubleSpinBox):
        editor.setDecimals(orig.decimals())
    editor.setRange(orig.minimum(), orig.maximum())
    editor.setSingleStep(orig.singleStep())
    editor.setPrefix(orig.prefix())
    editor.setSuffix(orig.suffix())
    editor.setSpecialValueText(orig.specialValueText())


class FieldMirror(LayerControl):
    def __init__(self, env, command, ctx, parent=None, size="medium"):
        self.kind = command.source.get("field")
        extensions = ctx.resolver.extensions
        self.original = extensions.field(command.source.get("key")) if extensions is not None else None
        self.editor_kind = "class" if self.kind != "spin" else "number"
        LayerControl.__init__(self, env, command, ctx, parent, size)
        orig = self.original
        if orig is not None:
            hub = ctx.hub
            if self.kind == "spin":
                hub.connect(orig, "valueChanged", self._original_changed)
            else:
                hub.connect(orig, "currentIndexChanged", self._original_changed)
            hub.connect(orig, "destroyed", self._original_gone)
            orig.installEventFilter(self)       # aktiv/grau folgt dem Original (kein Signal dafür)

    def eventFilter(self, obj, event):  # noqa: N802 (Qt)
        if obj is self.original and event.type() == QEvent.Type.EnabledChange:
            self.sync()
        return False

    # LayerControl
    def create_editor(self):
        orig = self.original
        if self.kind == "spin":
            spin = QDoubleSpinBox(self) if isinstance(orig, QDoubleSpinBox) else QSpinBox(self)
            if orig is not None:
                copy_format(spin, orig)
            spin.valueChanged.connect(self._pick_value)
            spin.editingFinished.connect(self._finished)
            return spin
        editor = QComboBox(self)
        if orig is not None:
            editor.setModel(orig.model())
        editor.activated.connect(self._pick_index)
        return editor

    def watcher(self):
        return None             # kein Layerbezug: liest bei Änderungen des Originals

    def suitable(self, _layer):
        return self._usable()

    def read(self, _layer):
        orig = self.original
        if self.kind == "spin":
            copy_format(self.editor, orig)      # Plugin kann Bereich und Einheit ändern (kein Signal dafür)
            self.editor.setValue(orig.value())
        else:
            self.editor.setCurrentIndex(orig.currentIndex())

    def sync(self):
        self.setEnabled(self._usable() and self._ctx.allowed(self.command))

    def _tooltip(self):
        tip = LayerControl._tooltip(self)
        if self.original is None:
            tip += "<br><i>%s</i>" % tr("Extension not loaded or item removed")
        return tip

    # Spiegel -> Original
    def _usable(self):
        orig = self.original
        return orig is not None and alive(orig) and orig.isEnabled()

    def _pick_index(self, index):
        if self._reading or not self._usable():
            return
        orig = self.original

        def apply():
            if self.kind == "layer_combo":
                orig.setLayer(orig.layer(index))
            else:
                orig.setCurrentIndex(index)
            orig.activated.emit(index)
        self._ctx.resolver.call(self.command, apply)

    def _pick_value(self, value):
        if self._reading or not self._usable():
            return
        self._ctx.resolver.call(self.command, lambda: self.original.setValue(value))

    def _finished(self):
        if not self._reading and self._usable():
            self._ctx.resolver.call(self.command, self.original.editingFinished.emit)

    # Original -> Spiegel
    def _original_changed(self, *_args):
        self.refresh()

    def _original_gone(self, *_args):
        self.original = None
        if alive(self):
            self.setEnabled(False)
            self.setToolTip(self._tooltip())


def mirror_widget(command, size, ctx, parent):
    return FieldMirror(ctx.env, command, ctx, parent, size)
