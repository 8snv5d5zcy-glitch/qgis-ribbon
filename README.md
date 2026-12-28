# QGIS Ribbon

QGIS Ribbon replaces the toolbars of [QGIS](https://qgis.org) with a fully customizable ribbon: commands sorted into tabs and groups, contextual tabs for the active layer, **georeferencing directly in the map**, a ribbon for the **print layout window**, a Quick Access Toolbar, KeyTips for the keyboard and a command search.

*Deutsch: [siehe unten](#deutsch).*

![QGIS with the ribbon](screenshots/window.jpg)

Jump to the [screenshots](#screenshots).

## Features

- **Tabs** Map, Insert, Analysis, View, Edit, Imagery, Share and Extensions; **contextual tabs** for vector layers, tables and rasters.
- **Map tabs:** several maps in one project, each with its own map theme, extent, rotation and layer style.
- **Layout tabs** (all layouts in one window), a **project start view** with recent and pinned projects, and a contextual tab with keyboard navigation for the **attribute table**.
- **Keyboard shortcuts** managed in the ribbon, with export and import.
- **Ribbon editor:** drag and drop commands into any group, create your own tabs and groups, hide and reorder, fully usable by keyboard, with undo.
- **Georeference in the map:** move, scale and rotate an image right in the map, or set control points with snapping and live residuals (Helmert, affine, polynomial, thin plate spline, projective). Save a world file or warp to a new GeoTIFF; the QGIS Georeferencer stays available.
- **Print layout window** with its own ribbon: tabs for the selected item, ready-made map, scale bar, north arrow and basic layout, export and atlas without panels, reports, templates and page sizes. It can be switched off separately.
- **Controls:** large, medium and small buttons, split buttons, menus, galleries, fields for scale, opacity or fonts, dialog launchers, rich tooltips; groups collapse in narrow windows.
- **Quick Access Toolbar**, **KeyTips** (press Alt), **command search** (Alt, then Q), minimizing (Ctrl+F1).
- **Arrangements:** save, load, export and import complete ribbon setups as JSON files.
- **Appearance:** automatic, light or dark, three accent colors, own icon set, optional style for the whole QGIS window.
- **Extensions tab:** commands of installed plugins, your own Processing scripts and models, every toolbox tool.
- **Extra tools** where QGIS has no single command, for example a dialog for attribute domains.
- **English and German** user interface, following the QGIS language, with a built-in illustrated **guide** (Help › Plugins › QGIS Ribbon Guide).
- The ribbon only calls existing QGIS functions. The menu bar and panels stay unchanged. Deactivating the plugin, or **Classic QGIS Interface**, restores the QGIS toolbars and window layout exactly.

## Screenshots

**Make it yours.** Own tabs, groups and colors, saved as arrangements. These five were built for different kinds of work:

![Five ribbon arrangements: data preparation, CAD drafting, digitizing, cartography and spatial analysis](screenshots/five-setups.jpg)

| Project start view | Map tabs |
|---|---|
| ![Project view with start page and recently opened projects](screenshots/project-view.jpg) | ![Several maps of one project as tabs](screenshots/map-tabs.jpg) |
| **Layout tabs** | **Georeferencing in the map** |
| ![All print layouts as tabs in one window](screenshots/layout-tabs.jpg) | ![Scanned map placed on an aerial photo, with swipe](screenshots/georeference.jpg) |
| **Customize Ribbon** | **A CAD setup of your own** |
| ![Ribbon editor with tabs, groups and commands](screenshots/customize.jpg) | ![Dark ribbon with a custom tab for circles and rectangles](screenshots/cad.jpg) |
| **Digitizing** | **Attribute table** |
| ![Capturing buildings on an aerial photo](screenshots/digitizing.jpg) | ![Attribute table docked below the map](screenshots/attribute-table.jpg) |

## Installation

In QGIS: **Plugins › Manage and Install Plugins …**, search for *QGIS Ribbon*, **Install**.

Manual installation: download the ZIP of a release and use **Install from ZIP** in the same dialog.

Requirements: QGIS 3.44 or later, including QGIS 4. Developed and tested on Windows with QGIS 3.44.15 and QGIS 4.2.3. The automated tests also run on Linux with the same versions; on macOS they have only had a trial run. On macOS with QGIS 3.44 there are no KeyTips (see Troubleshooting). Older 4.x versions are not tested. No extra Python packages (PyYAML ships with QGIS).

## Documentation

The guide is part of the plugin and also readable here:

- English: [qgis_ribbon/help/en/index.md](qgis_ribbon/help/en/index.md)
- Deutsch: [qgis_ribbon/help/de/index.md](qgis_ribbon/help/de/index.md)

## Relation to ArcGIS Pro

The layout follows the ribbon concept of ArcGIS Pro so that users switching from it find their way around QGIS quickly. QGIS Ribbon is an independent project. It is **not affiliated with, sponsored or endorsed by Esri**. It contains no Esri icons, texts or graphics; all labels, descriptions and icons are its own. ArcGIS and ArcGIS Pro are trademarks of Esri.

## Reporting problems

Please use the [issue tracker](https://github.com/8snv5d5zcy-glitch/qgis-ribbon/issues). Helpful details: QGIS version, operating system, steps to reproduce, and messages from the log panel (tab *QGIS Ribbon*).

## Troubleshooting

**QGIS crashes at every start.** Up to version 1.7.0, QGIS 3.44 on macOS could crash shortly after start with the plugin active; 1.7.1 fixes this. To get QGIS running again, start it once without plugins and update or uninstall QGIS Ribbon in the plugin manager:

```
open -a QGIS --args --noplugins
```

(Windows: `qgis-ltr-bin.exe --noplugins` or `qgis-bin.exe --noplugins` in the `bin` folder of QGIS.) If that does not help, quit QGIS and delete the plugin folder `qgis_ribbon` in the profile folder:

- macOS: `~/Library/Application Support/QGIS/QGIS3/profiles/default/python/plugins/`
- Windows: `%APPDATA%\QGIS\QGIS3\profiles\default\python\plugins\`
- Linux: `~/.local/share/QGIS/QGIS3/profiles/default/python/plugins/`

For QGIS 4 the folder is `QGIS4` instead of `QGIS3`; for another profile, its name instead of `default`.

**No KeyTips on macOS with QGIS 3.44.** There, the application-wide event filter the KeyTips need crashes QGIS (PyQt5 on macOS), so the plugin leaves them out. Menus that other plugins open from their own button then appear where that hidden toolbar button was. QGIS 4 on macOS is not affected.

## Development

```
qgis_ribbon/            the plugin (packaged into the ZIP)
  core/                 pure Python, no qgis imports, tested with pytest
  qgis_integration/     connection to QGIS
  ui/                   widgets and dialogs
  config/               ribbon definition (YAML), icons, themes
  i18n/                 translation catalogs (English -> German)
  help/                 guide pages and screenshots
tests/                  pytest (core without QGIS, qgis_app with QGIS)
tools/                  ZIP build, icon builder, guide screenshots, test runner for QGIS
```

- Tests without QGIS: `python -m pytest` (Python 3, pytest, PyYAML; tests that need QGIS are left out).
- All tests in QGIS Python (Windows): `tools\qgis_pytest.cmd`.
- Build the plugin ZIP: `python tools/build_zip.py` (writes `dist/qgis_ribbon-<version>.zip`).
- English is the source language. German texts are in `qgis_ribbon/i18n/de.json` (texts in the code) and `de_ribbon.json` and `de_ribbon_layout.json` (texts of the ribbon definitions). Other languages can be added as `<lang>.json`, `<lang>_ribbon.json` and `<lang>_ribbon_layout.json`.
- The ribbon definition `qgis_ribbon/config/ribbon_arcgis.yaml` describes tabs, groups, commands (with the QGIS action, menu, dialog or Processing tool they call), conditions and galleries; `core/config_loader.py` checks it on load.
- Icons are drawn at runtime from `config/icons/kontur.yaml`, which `tools/kontur_icons.py` generates.
- Screenshots of the guide: `tools/guide_screenshots.py` (runs inside QGIS, uses the Natural Earth world map shipped with QGIS).

## License

Copyright (C) 2026 Paul Liecke

This program is free software; you can redistribute it and/or modify it under the terms of the GNU General Public License as published by the Free Software Foundation; either version 2 of the License, or (at your option) any later version. See [LICENSE](LICENSE).

Map data in the screenshots above: © GeoBasis-DE/LGB, [dl-de/by-2-0](https://www.govdata.de/dl-de/by-2-0) ([data.geobasis-bb.de](https://data.geobasis-bb.de)); Bayerische Vermessungsverwaltung, [geodaten.bayern.de](https://geodaten.bayern.de), CC BY 4.0. The pictures in the guide show [Natural Earth](https://www.naturalearthdata.com) (public domain). The basemaps offered in the ribbon have their own terms: basemap.de © GeoBasis-DE / BKG (CC BY 4.0), OpenTopoMap © OpenStreetMap contributors, SRTM, © OpenTopoMap (CC-BY-SA).

---

## Deutsch

QGIS Ribbon ersetzt die Werkzeugleisten von QGIS durch ein frei anpassbares Ribbon: Befehle in Tabs und Gruppen, Kontext-Tabs für den aktiven Layer, **Georeferenzieren direkt in der Karte** (Bild verschieben, skalieren, drehen oder Passpunkte setzen), ein eigenes Ribbon im **Layout-Fenster**, Schnellzugriffsleiste, Tastaturkürzel (Alt) und Befehlssuche. Dazu kommen Kartenreiter, Layout-Reiter, eine Start-Seite mit zuletzt benutzten Projekten, die Tastaturbedienung der Attributtabelle und die Verwaltung der Tastenkürzel. Das Ribbon lässt sich grafisch anpassen; Anordnungen lassen sich speichern und als Datei weitergeben. Die Oberfläche gibt es auf Deutsch und Englisch, sie folgt der Sprache von QGIS.

- Installation: **Erweiterungen › Erweiterungen verwalten und installieren …**, nach *QGIS Ribbon* suchen, **Installieren**.
- Anleitung: im Plugin unter **Hilfe › Erweiterungen › Anleitung QGIS Ribbon** oder hier: [qgis_ribbon/help/de/index.md](qgis_ribbon/help/de/index.md).
- Das Ribbon ruft nur vorhandene QGIS-Funktionen auf. Abschalten stellt die Werkzeugleisten von QGIS genau wieder her.
- Das Bedienkonzept folgt ArcGIS Pro. QGIS Ribbon ist ein unabhängiges Projekt, nicht mit Esri verbunden und nicht von Esri unterstützt, und enthält keine Icons, Texte oder Grafiken von Esri.
- Lizenz: GNU GPL Version 2 oder später.
