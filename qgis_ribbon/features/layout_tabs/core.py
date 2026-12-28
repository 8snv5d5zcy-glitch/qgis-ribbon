"""Layout-Reiter: Reihenfolge und Nachfolger, ohne QGIS.

QGIS öffnet jedes Layout in einem eigenen Fenster. Der Ribbon legt die Fenster deckungsgleich
übereinander und zeigt immer nur eins (Fensterverbund); eine Reiterleiste schaltet um.
"""


def neighbor(count, index):
    """Index des Reiters, der nach dem Schließen von ``index`` sichtbar wird (rechts, sonst links), oder None.

    Der zurückgegebene Index zählt in der Liste nach dem Entfernen."""
    if count <= 1 or not 0 <= index < count:
        return None
    return index if index < count - 1 else index - 1


def moved(items, source, target):
    """Liste mit dem Element von ``source`` an ``target`` (wie ``QTabBar.tabMoved``)."""
    out = list(items)
    if not (0 <= source < len(out) and 0 <= target < len(out)):
        return out
    out.insert(target, out.pop(source))
    return out
