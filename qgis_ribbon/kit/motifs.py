"""Motiv-Icons für Teile, die ohne Ribbon laufen (Reiterleisten der Einzel-Funktionen).

Das Ribbon meldet seine Icon-Quelle an (``set_provider``); ohne Quelle (Einzel-Plugin) gilt das Ersatz-Icon.
"""
from qgis.PyQt.QtGui import QIcon

_provider = None


def set_provider(provider):
    """``provider(name, fallback) -> QIcon`` anmelden (None: abmelden)."""
    global _provider
    _provider = provider


def motif_icon(name, fallback=None):
    if _provider is not None:
        return _provider(name, fallback)
    return fallback if fallback is not None else QIcon()
