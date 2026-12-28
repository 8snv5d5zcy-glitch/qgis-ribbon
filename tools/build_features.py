"""Einzel-Plugins aus ``packaging/plugins.json`` bauen: je Eintrag ein ZIP mit ``kit/`` und einer Funktion.

Aufruf: ``python tools/build_features.py [--out dist] [--only ribbon_map_tabs]``.

Je Plugin entsteht ein Ordner ``<id>/`` mit ``kit/``, ``features/<name>/``, einer erzeugten ``__init__.py``,
der Hülle ``packaging/shell/plugin.py``, ``feature_def.py``, ``metadata.txt`` (Pflichtfelder wie im Gesamtplugin),
Icon, Lizenz, dem Design (``config/themes``) und einem deutschen Katalog, der nur die Texte der enthaltenen
Dateien führt. Vor dem Packen prüft das Skript: jede relative Einfuhr zeigt auf eine enthaltene Datei, und
``kit/`` und ``features/`` greifen nie auf ``core``, ``ui`` oder ``qgis_integration`` des Gesamtplugins zu.
Nur Standardbibliothek.
"""
import argparse
import ast
import io
import json
import os
import shutil
import sys
import tempfile
import zipfile

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
SRC = os.path.join(ROOT, "qgis_ribbon")
PACKAGING = os.path.join(ROOT, "packaging")
FORBIDDEN = ("core", "ui", "qgis_integration")
SKIP = ("__pycache__",)

sys.path.insert(0, os.path.dirname(__file__))
import build_zip  # noqa: E402  (Metadaten des Gesamtplugins lesen)


class BuildError(Exception):
    pass


def _copy_tree(src, dst):
    for base, dirs, files in os.walk(src):
        dirs[:] = [d for d in dirs if d not in SKIP]
        rel = os.path.relpath(base, src)
        os.makedirs(os.path.join(dst, rel), exist_ok=True)
        for name in files:
            if name.endswith((".pyc", ".pyo")):
                continue
            shutil.copy2(os.path.join(base, name), os.path.join(dst, rel, name))


def _python_files(folder):
    for base, dirs, files in os.walk(folder):
        dirs[:] = [d for d in dirs if d not in SKIP]
        for name in files:
            if name.endswith(".py"):
                yield os.path.join(base, name)


def _exists(folder, parts):
    path = os.path.join(folder, *parts)
    return os.path.isfile(path + ".py") or os.path.isdir(path)


def import_problems(path, folder):
    """Fehler in den relativen Einfuhren einer Datei (``folder`` = Wurzel des Plugins)."""
    errors = []
    rel = os.path.relpath(path, folder)[:-3].split(os.sep)
    package = rel[:-1]
    tree = ast.parse(io.open(path, encoding="utf-8-sig").read())
    for node in ast.walk(tree):
        if not isinstance(node, ast.ImportFrom) or not node.level:
            continue
        where = "%s:%d" % (os.path.relpath(path, folder), node.lineno)
        up = node.level - 1
        if up > len(package):
            errors.append("%s: Einfuhr über das Plugin hinaus" % where)
            continue
        target = package[:len(package) - up] + (node.module.split(".") if node.module else [])
        if target and target[0] in FORBIDDEN:
            errors.append("%s: Einfuhr aus %s (gehört zum Gesamtplugin)" % (where, ".".join(target)))
        elif not _exists(folder, target):
            errors.append("%s: %s nicht enthalten" % (where, ".".join(target)))
        elif os.path.isdir(os.path.join(folder, *target)):
            for alias in node.names:
                if alias.name != "*" and not _exists(folder, target + [alias.name]):
                    init = os.path.join(folder, *target, "__init__.py")
                    text = io.open(init, encoding="utf-8").read() if os.path.exists(init) else ""
                    if alias.name not in text:
                        errors.append("%s: %s.%s nicht enthalten" % (where, ".".join(target), alias.name))
    return errors


def check_imports(folder):
    """Fehlerliste: relative Einfuhren ins Leere oder in das Gesamtplugin."""
    errors = []
    for path in _python_files(folder):
        errors += import_problems(path, folder)
    return errors


def _tr_texts(folder):
    """Alle Texte, die in ``tr("...")`` stehen (auch aneinandergereihte Literale)."""
    found = set()
    for path in _python_files(folder):
        tree = ast.parse(io.open(path, encoding="utf-8-sig").read())
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and getattr(node.func, "id", None) == "tr" and node.args:
                arg = node.args[0]
                if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
                    found.add(arg.value)
    return found


def _catalog(texts, extra):
    full = {}
    for part in ("", "_ribbon", "_ribbon_layout"):
        path = os.path.join(SRC, "i18n", "de%s.json" % part)
        if os.path.isfile(path):
            with io.open(path, encoding="utf-8") as fh:
                full.update(json.load(fh))
    return {k: full[k] for k in sorted(texts | extra) if k in full}


def _metadata(entry, main):
    lines = ["[general]",
             "name=%s" % entry["name"],
             "qgisMinimumVersion=%s" % main["qgisMinimumVersion"],
             "qgisMaximumVersion=%s" % main["qgisMaximumVersion"],
             "description=%s" % entry["description"],
             "version=%s" % entry["version"],
             "author=%s" % main["author"],
             "email=%s" % main["email"],
             "about=%s" % entry["about"],
             "tracker=%s" % main["tracker"],
             "repository=%s" % main["repository"],
             "homepage=%s" % main["homepage"],
             "tags=%s" % entry["tags"],
             "icon=icon.png",
             "experimental=True",
             "changelog=", "    %s First test version, same function as in QGIS Ribbon." % entry["version"], ""]
    return "\n".join(lines)


def stage(entry, target):
    """Plugin-Ordner in ``target`` zusammenstellen; liefert den Pfad."""
    main = build_zip.read_metadata(SRC)
    folder = os.path.join(target, entry["id"])
    os.makedirs(folder)
    _copy_tree(os.path.join(SRC, "kit"), os.path.join(folder, "kit"))
    os.makedirs(os.path.join(folder, "features"))
    shutil.copy2(os.path.join(SRC, "features", "__init__.py"), os.path.join(folder, "features", "__init__.py"))
    _copy_tree(os.path.join(SRC, "features", entry["feature"]), os.path.join(folder, "features", entry["feature"]))
    _copy_tree(os.path.join(SRC, "config", "themes"), os.path.join(folder, "config", "themes"))
    shutil.copy2(os.path.join(PACKAGING, "shell", "plugin.py"), os.path.join(folder, "plugin.py"))
    for name in ("icon.png", "LICENSE"):
        shutil.copy2(os.path.join(SRC, name), os.path.join(folder, name))
    with io.open(os.path.join(folder, "__init__.py"), "w", encoding="utf-8", newline="\n") as fh:
        fh.write('def classFactory(iface):\n'
                 '    from qgis.core import QgsApplication\n\n'
                 '    from .kit import i18n\n\n'
                 '    i18n.set_language(QgsApplication.locale())\n'
                 '    from .plugin import StandalonePlugin\n\n'
                 '    return StandalonePlugin(iface)\n')
    with io.open(os.path.join(folder, "feature_def.py"), "w", encoding="utf-8", newline="\n") as fh:
        fh.write('"""Erzeugt von tools/build_features.py: welche Funktion dieses Plugin startet."""\n'
                 'PLUGIN_ID = %r\nNAME = %r\nFEATURE_ID = %r\nFEATURE_CLASS = %r\nSETTINGS_CLASS = %r\nTOGGLE = %r\nCOMMANDS = %r\n'
                 % (entry["id"], entry["name"], entry["feature"], entry["feature_class"], entry["settings_class"],
                    entry.get("toggle"), [(c["id"], c["label"]) for c in entry.get("commands", [])]))
    texts = _tr_texts(folder) | {entry["name"]} | {c["label"] for c in entry.get("commands", [])}
    if entry.get("toggle"):
        texts.add(entry["toggle"]["text"])
    os.makedirs(os.path.join(folder, "i18n"))
    with io.open(os.path.join(folder, "i18n", "de.json"), "w", encoding="utf-8", newline="\n") as fh:
        json.dump(_catalog(texts, set()), fh, ensure_ascii=False, indent=1, sort_keys=True)
    with io.open(os.path.join(folder, "metadata.txt"), "w", encoding="ascii", newline="\n") as fh:
        fh.write(_metadata(entry, main))
    return folder


def build(entry, out):
    with tempfile.TemporaryDirectory() as tmp:
        folder = stage(entry, tmp)
        errors = check_imports(folder) + build_zip.check(folder)[0]
        if errors:
            raise BuildError("%s:\n  %s" % (entry["id"], "\n  ".join(errors)))
        os.makedirs(out, exist_ok=True)
        path = os.path.join(out, "%s-%s.zip" % (entry["id"], entry["version"]))
        with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as zf:
            for base, dirs, files in os.walk(folder):
                dirs[:] = [d for d in dirs if d not in SKIP]
                for name in sorted(files):
                    full = os.path.join(base, name)
                    zf.write(full, os.path.join(entry["id"], os.path.relpath(full, folder)).replace(os.sep, "/"))
        return path


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", default=os.path.join(ROOT, "dist"))
    parser.add_argument("--only", action="append", default=[])
    args = parser.parse_args(argv)
    with io.open(os.path.join(PACKAGING, "plugins.json"), encoding="utf-8") as fh:
        entries = json.load(fh)["plugins"]
    failed = False
    for entry in entries:
        if args.only and entry["id"] not in args.only:
            continue
        try:
            path = build(entry, args.out)
            print("%s (%d KB)" % (path, os.path.getsize(path) // 1024))
        except BuildError as exc:
            failed = True
            print(exc, file=sys.stderr)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
