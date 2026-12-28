"""Absturzprotokoll: Python-Stapel aller Threads in eine Datei im QGIS-Profil, wenn der Prozess hart endet.

``faulthandler`` schreibt bei einem schweren Fehler (Zugriffsverletzung, Abbruch) die Python-Stapel in die
Datei, noch bevor der Prozess endet. Sie enthält nur Dateinamen des Plugins, Zeilen und Funktionsnamen, keine
Projektinhalte, Pfade des Nutzers oder Layernamen. Beim sauberen Entladen (auch beim Beenden von QGIS) wird sie
gelöscht; findet der nächste Start noch eine, endete die Sitzung davor nicht sauber: Die Datei wird in
``…_vorher.txt`` umbenannt (eine ältere dieser Art ersetzt) und im Protokoll vermerkt. Der Inhalt geht nirgends hin.

Ist ``faulthandler`` schon von jemand anderem eingeschaltet (Python-Konsole, Testlauf), bleibt es dabei: Das
Plugin überschreibt keine fremde Einstellung und stellt beim Entladen nichts um.
"""

import faulthandler
import os

NAME = "qgis_ribbon_absturz.txt"
PREVIOUS = "qgis_ribbon_absturz_vorher.txt"

_state = {"file": None, "path": None}


def start(directory):
    """Protokoll einschalten. Gibt den Pfad einer Datei der vorigen Sitzung zurück, wenn sie unsauber endete."""
    if _state["file"] is not None or not directory or faulthandler.is_enabled():
        return None
    path = os.path.join(directory, NAME)
    previous = None
    try:
        os.makedirs(directory, exist_ok=True)
        if os.path.exists(path):
            if os.path.getsize(path) > 0:
                previous = os.path.join(directory, PREVIOUS)
                os.replace(path, previous)
            else:
                os.remove(path)    # leer: Sitzung ohne Absturz, nur nicht sauber beendet
        handle = open(path, "w", encoding="utf-8")
        faulthandler.enable(file=handle, all_threads=True)
    except (OSError, RuntimeError, ValueError):
        return None    # Protokoll ist nur Beigabe, nie ein Grund, das Ribbon nicht zu laden
    _state["file"] = handle
    _state["path"] = path
    return previous


def stop():
    """Protokoll ausschalten und die Datei löschen (sauberer Abschluss)."""
    handle, path = _state["file"], _state["path"]
    _state["file"] = _state["path"] = None
    if handle is None:
        return
    try:
        faulthandler.disable()
        handle.close()
        os.remove(path)
    except (OSError, ValueError):
        pass


def active():
    return _state["file"] is not None
