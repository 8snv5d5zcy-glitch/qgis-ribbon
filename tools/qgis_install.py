"""Gemeinsame Logik der Prüfskripte: QGIS-Installation, Name der Profil-INI, Testprofil ohne 3D-Materialien.

``--qgis`` der Skripte nimmt ``3`` (QGIS 3.44 LTR), ``4`` (QGIS 4) oder den Pfad einer
``qgis-bin.exe`` bzw. ``qgis-ltr-bin.exe``. Die Installationsordner lassen sich über
``QGIS3_ROOT`` und ``QGIS4_ROOT`` ändern. Außerhalb von Windows ist je Rechner nur eine
Version installiert: ``3`` und ``4`` nennen dann das INI-Format, gestartet wird ``qgis``
vom Suchpfad.
"""
import os
import re
import subprocess
import sys

ROOTS = {"3": os.environ.get("QGIS3_ROOT", r"C:\Program Files\QGIS 3.44.15"),
         "4": os.environ.get("QGIS4_ROOT", r"C:\Program Files\QGIS 4.2.3")}
BINARIES = {"3": "qgis-ltr-bin.exe", "4": "qgis-bin.exe"}
PYTHON = {"3": "python-qgis-ltr.bat", "4": "python-qgis.bat"}
DEFAULT = "3"


def major(qgis):
    """``"3"`` oder ``"4"`` für eine Angabe von ``--qgis``."""
    if qgis in ROOTS:
        return qgis
    found = re.search(r"QGIS\s*(\d+)", qgis)
    if found and found.group(1) in ROOTS:
        return found.group(1)
    return "3" if "ltr" in os.path.basename(qgis).lower() else "4"


def executable(qgis=DEFAULT, windows=os.name == "nt"):
    """Pfad der QGIS-Programmdatei."""
    if qgis not in ROOTS:
        return qgis
    if not windows:
        return "qgis"
    return os.path.join(ROOTS[qgis], "bin", BINARIES[qgis])


def ini_name(qgis=DEFAULT):
    """Name der Einstellungsdatei im Profil: ``QGIS3.ini`` oder ``QGIS4.ini``."""
    return "QGIS%s.ini" % major(qgis)


DESKTOP = "ribbon_pruefung"


class _HiddenProcess:
    """Prozess auf einem eigenen, nie angezeigten Desktop; Schnittstelle wie ``subprocess.Popen`` (Auszug)."""

    def __init__(self, handle, pid, desktop):
        self._handle = handle
        self._desktop = desktop
        self.pid = pid
        self.returncode = None

    def poll(self):
        return self.wait(0) if self.returncode is None else self.returncode

    def wait(self, timeout=None):
        import ctypes
        kernel = ctypes.windll.kernel32
        if self.returncode is not None:
            return self.returncode
        millis = 0xFFFFFFFF if timeout is None else int(timeout * 1000)
        state = kernel.WaitForSingleObject(self._handle, millis)
        if state == 0xFFFFFFFF:   # WAIT_FAILED
            raise ctypes.WinError()
        if state != 0:
            if timeout == 0:
                return None
            raise subprocess.TimeoutExpired("qgis", timeout)
        code = ctypes.c_ulong()
        kernel.GetExitCodeProcess(self._handle, ctypes.byref(code))
        kernel.CloseHandle(self._handle)
        ctypes.windll.user32.CloseDesktop(self._desktop)
        self.returncode = code.value
        return self.returncode


def start(command, env=None, cwd=None, visible=False):
    """QGIS für eine Prüfung starten. Unter Windows auf einem unsichtbaren Desktop.

    QGIS setzt unter Windows beim Start selbst ``QT_QPA_PLATFORM=windows:altgr`` und überschreibt
    damit ``offscreen`` aus der Umgebung; ``-platform offscreen`` auf der Befehlszeile hält QGIS an.
    Ein eigener Desktop (``CreateDesktop``) zeigt keine Fenster und nimmt niemandem den Fokus.
    ``RIBBON_SICHTBAR=1`` startet auf dem normalen Desktop (Hänger ansehen).
    """
    if os.name != "nt" or visible or os.environ.get("RIBBON_SICHTBAR"):
        return subprocess.Popen(command, env=env, cwd=cwd)
    import ctypes
    from ctypes import wintypes
    user, kernel = ctypes.windll.user32, ctypes.windll.kernel32
    user.CreateDesktopW.restype = wintypes.HANDLE
    desk = user.CreateDesktopW(DESKTOP, None, None, 0, 0x10000000, None)   # GENERIC_ALL
    if not desk:
        raise ctypes.WinError()

    class STARTUPINFO(ctypes.Structure):
        _fields_ = [("cb", wintypes.DWORD), ("lpReserved", wintypes.LPWSTR), ("lpDesktop", wintypes.LPWSTR),
                    ("lpTitle", wintypes.LPWSTR), ("dwX", wintypes.DWORD), ("dwY", wintypes.DWORD),
                    ("dwXSize", wintypes.DWORD), ("dwYSize", wintypes.DWORD), ("dwXCountChars", wintypes.DWORD),
                    ("dwYCountChars", wintypes.DWORD), ("dwFillAttribute", wintypes.DWORD),
                    ("dwFlags", wintypes.DWORD), ("wShowWindow", wintypes.WORD), ("cbReserved2", wintypes.WORD),
                    ("lpReserved2", ctypes.c_void_p), ("hStdInput", wintypes.HANDLE),
                    ("hStdOutput", wintypes.HANDLE), ("hStdError", wintypes.HANDLE)]

    class PROCESS_INFORMATION(ctypes.Structure):
        _fields_ = [("hProcess", wintypes.HANDLE), ("hThread", wintypes.HANDLE),
                    ("dwProcessId", wintypes.DWORD), ("dwThreadId", wintypes.DWORD)]

    info = STARTUPINFO()
    info.cb = ctypes.sizeof(info)
    info.lpDesktop = DESKTOP
    proc = PROCESS_INFORMATION()
    block = None
    if env is not None:
        block = ctypes.create_unicode_buffer("".join("%s=%s\0" % item for item in env.items()) + "\0")
    kernel.CreateProcessW.argtypes = [wintypes.LPCWSTR, wintypes.LPWSTR, ctypes.c_void_p, ctypes.c_void_p,
                                      wintypes.BOOL, wintypes.DWORD, ctypes.c_void_p, wintypes.LPCWSTR,
                                      ctypes.POINTER(STARTUPINFO), ctypes.POINTER(PROCESS_INFORMATION)]
    line = ctypes.create_unicode_buffer(subprocess.list2cmdline(command))
    ok = kernel.CreateProcessW(None, line, None, None, False, 0x400, block, cwd,   # CREATE_UNICODE_ENVIRONMENT
                               ctypes.byref(info), ctypes.byref(proc))
    if not ok:
        error = ctypes.WinError()
        user.CloseDesktop(desk)
        raise error
    kernel.CloseHandle(proc.hThread)
    return _HiddenProcess(proc.hProcess, proc.dwProcessId, desk)


def kill(proc):
    """Hängendes QGIS beenden, unter Windows samt Kindprozessen."""
    if os.name == "nt":
        subprocess.call(["taskkill", "/T", "/F", "/PID", str(proc.pid)], stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL)
    else:
        proc.kill()
    try:
        # Unter Windows bleibt beim Beenden gelegentlich ein Eintrag stehen, der nie fertig wird
        proc.wait(timeout=30)
    except subprocess.TimeoutExpired:
        print("QGIS (PID %d) lässt sich nicht beenden, der Lauf geht weiter." % proc.pid, file=sys.stderr)


def drop_3d_materials():
    """Nimmt die 3D-Materialien aus dem Stil des (frischen) Testprofils; nur in QGIS aufrufen.

    QGIS 4.2 rendert im Eigenschaften-Dialog Vorschaubilder der Materialien mit Qt3D und wartet
    ohne Zeitlimit auf das Bild. Ohne Grafikkarte (Linux-Container) kommt es nie, der Dialog
    kehrt dann nicht aus exec() zurück.
    """
    from qgis.core import QgsStyle
    entity = getattr(QgsStyle.StyleEntity, "MaterialSettingsEntity", None)
    if entity is None:
        return []
    style = QgsStyle.defaultStyle()
    names = style.materialSettingsNames()
    for name in names:
        style.removeEntityByName(entity, name)
    return names
