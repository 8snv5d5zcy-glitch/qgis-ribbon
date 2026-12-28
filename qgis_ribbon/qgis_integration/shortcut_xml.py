"""Kürzel austauschen im Format des QGIS-Dialogs (Einstellungen › Tastaturkürzel › Speichern/Laden).

Gelesen und geschrieben mit den XML-Klassen von Qt; die Datei wählt der Nutzer selbst.
"""

from qgis.PyQt.QtCore import QByteArray, QXmlStreamReader, QXmlStreamWriter

from ..core.shortcut_table import normalize
from ..kit.i18n import tr

XML_VERSION = "1.1"


class XmlError(Exception):
    """Datei ist kein Kürzel-Austausch von QGIS."""


def to_xml(entries, locale="en_US", changed_only=False):
    """XML wie „Speichern“ im QGIS-Dialog: ``<qgsshortcuts>`` mit ``<action name shortcut setting>``."""
    out = []
    for e in sorted(entries, key=lambda x: x.key):
        seq = normalize(e.sequence) or ""
        if changed_only and seq == (normalize(e.default) or ""):
            continue
        out.append((e.label, seq, e.key))
    data = QByteArray()
    writer = QXmlStreamWriter(data)
    writer.setAutoFormatting(True)
    writer.writeDTD("<!DOCTYPE shortcuts>")
    writer.writeStartElement("qgsshortcuts")
    writer.writeAttribute("version", XML_VERSION)
    writer.writeAttribute("locale", locale or "en_US")
    for label, seq, key in out:
        writer.writeEmptyElement("action")
        writer.writeAttribute("name", label)
        writer.writeAttribute("shortcut", seq)
        writer.writeAttribute("setting", key)
    writer.writeEndElement()
    return bytes(data).decode("utf-8").strip() + "\n"


def from_xml(text):
    """XML aus dem QGIS-Dialog oder ``to_xml`` -> [(Schlüssel, Name, Kürzel)].

    Ab Version 1.1 trägt jede Zeile den Schlüssel der Einstellung (``setting``); ältere Dateien nur den
    objectName (``name``), er dient dann als Schlüssel. Kürzel stehen dort in der Schreibweise der Oberfläche
    (``Strg+S``) und werden vereinheitlicht; unlesbare fallen weg."""
    reader = QXmlStreamReader(text)
    root, depth, out = None, 0, []
    while not reader.atEnd():
        token = reader.readNext()
        if token == QXmlStreamReader.TokenType.StartElement:
            depth += 1
            tag = str(reader.name())
            if root is None:
                root = tag
            elif depth == 2 and tag in ("action", "shortcut"):
                attrs = reader.attributes()
                seq = normalize(str(attrs.value("shortcut")))
                name = str(attrs.value("name"))
                key = str(attrs.value("setting")) or name
                if seq is not None and key:
                    out.append((key, name, seq))
        elif token == QXmlStreamReader.TokenType.EndElement:
            depth -= 1
    if reader.hasError():
        raise XmlError(tr("Not readable: %s") % reader.errorString())
    if root != "qgsshortcuts":
        raise XmlError(tr("The file is not a shortcuts file of QGIS."))
    return out
