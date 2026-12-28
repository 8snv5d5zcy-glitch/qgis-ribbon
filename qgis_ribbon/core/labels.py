"""Beschriftung der Befehle: Ribbon-Name, QGIS-Name oder gekürzter QGIS-Name (ohne qgis-Imports).

Die Einstellung „Beschriftung“ legt fest, welcher Name auf Buttons und in Menüs steht:

- ``ribbon`` (Standard): die Beschriftung der Definition;
- ``qgis``: der Text der QGIS-Aktion (``Resolved.qgis_text``), sonst die Beschriftung der Definition;
- ``qgis_short``: die Kurzform des QGIS-Namens (``Command.qgis_short``), wenn es eine gibt, sonst der
  QGIS-Name.

Im Tooltip stehen die anderen Namen (``tooltip_lines``). Tabs, Gruppen, Menüs, Galerien und Befehle
ohne QGIS-Gegenstück behalten ihren Namen.
"""

from ..kit.i18n import tr

MODES = ("ribbon", "qgis", "qgis_short")
# Quelltypen ohne QGIS-Namen (Funktionen des Ribbons, Methoden von iface): nicht erst auflösen
NO_QGIS_NAME = ("custom", "iface_method")


def has_qgis_name(command):
    return command.source.type not in NO_QGIS_NAME


DEFAULT = "ribbon"


def mode_labels():
    return {"ribbon": tr("Ribbon names"), "qgis": tr("QGIS names"), "qgis_short": tr("QGIS names (shortened)")}


def normalize(mode):
    return mode if mode in MODES else DEFAULT


def shown(label, qgis_text=None, short=None, mode=DEFAULT):
    """Name auf dem Button."""
    mode = normalize(mode)
    if mode == "ribbon" or not qgis_text:
        return label
    if mode == "qgis_short" and short:
        return short
    return qgis_text


def tooltip_lines(text, label, qgis_text=None):
    """Zeilen mit den Namen, die nicht auf dem Button stehen (``text``): „QGIS: …“, „Ribbon: …“."""
    out = []
    if qgis_text and qgis_text != text:
        out.append(tr("QGIS: %s") % qgis_text)
    if label and label != text:
        out.append(tr("Ribbon: %s") % label)
    return out


SIZES = ("large", "medium")   # Größen mit Beschriftung, deren Breite den Button bestimmt


def placed(ribbon):
    """{Befehls-ID: (Befehl, Größen)}, in denen ein Befehl mit eigener Beschriftung als Button im Ribbon steht."""
    from .model import CommandRef, Split
    out = {}
    for tab in ribbon.tabs:
        for group in tab.groups:
            for e in group.elements:
                if isinstance(e, CommandRef) or (isinstance(e, Split) and not e.label):
                    if e.size in SIZES:
                        out.setdefault(e.command.id, (e.command, set()))[1].add(e.size)
    return out


def long_ids(ribbon, qgis_text, width, mode):
    """Befehle, deren Beschriftung im Modus ``mode`` breiter ist als die breiteste Ribbon-Beschriftung
    derselben Größe (dort machen sie das Ribbon breiter).

    ``qgis_text(command)`` liefert den QGIS-Namen, ``width(size, text)`` die Breite des Buttons.
    """
    where = placed(ribbon)
    limits = {}
    for cmd, sizes in where.values():
        for size in sizes:
            limits[size] = max(limits.get(size, 0), width(size, cmd.label))
    out = set()
    for cmd, sizes in where.values():
        text = shown(cmd.label, qgis_text(cmd), cmd.qgis_short, mode)
        if text != cmd.label and any(width(s, text) > limits[s] for s in sizes):
            out.add(cmd.id)
    return sorted(out)
