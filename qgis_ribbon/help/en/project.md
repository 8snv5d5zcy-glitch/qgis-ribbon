# Project view

The **Project** button sits at the far left of the tab row, in the accent color of the design. A click opens a full-window view over the map and the panels, with a sidebar on the left. The map and the panels stay untouched: **Back to Map**, **Esc**, a second click on the button or a click on a tab closes the view, and everything is back as it was.

The Quick Access Toolbar (New, Open, Save) and the QGIS **Project** menu stay as they are. The view is in addition to them.

## Pages

| Page | Content |
|---|---|
| **Start** | New Project, New from Template, Open Project; on the right the **Recently Opened** list |
| **Templates** | Project templates from the QGIS templates folder; a click creates a new project from one |
| **Save** | Save, Save As, Revert Project, Close Project; above them the file name and the time of the last save |
| **Properties** | Title, file, coordinate reference system and number of layers; a **Project Properties** button |
| **Output** | Map as PDF or image, project as DXF, layout manager |
| **Settings** | Ribbon settings, Customize Ribbon, QGIS options |
| **Info** | Version of the ribbon, guide, QGIS help |

Buttons that open a dialog close the view first, so the dialog does not appear underneath.

## Recently Opened

The list takes over the recently used projects of QGIS, with a preview image (when QGIS stored one, otherwise a placeholder), title, path and date (today, yesterday or the date). Pinned projects stay on top and carry a **Pinned** tag.

- **Search:** the field above the list filters by title and path; every word must match.
- **Open:** double-click or Enter. With unsaved changes QGIS asks first whether to save, discard or cancel.
- **Right-click:** Open, Show in Folder, Pin to Top or Unpin, Remove from List, Copy Path. The Delete key removes the selected entry from the list (the file stays).
- **Missing files** are grayed out and marked **File not found**; a click on one shows a **Remove from List** button. The check runs in the background and never blocks the interface, even on network drives.

The list is the one of QGIS: pinning and removing also take effect on the QGIS start page.

## Show at startup

When QGIS starts without a project, the ribbon opens the **Start** page automatically. Switch this off under **Ribbon Settings › General › Show the Project view when QGIS starts without a project**. When a project is loaded from the command line or from a session, the view stays closed. The QGIS welcome page is left untouched.

## Switching the Project tab off

If you prefer the ribbon without the Project tab, clear **Ribbon Settings › General › Show the Project tab** and confirm with OK. The ribbon is rebuilt without the button and without the project view; New, Open and Save remain in the Quick Access Toolbar. Switching it on again restores everything; the recent list and the pinned projects are untouched.

## Keyboard

Tab focus stays inside the view. The arrow keys change the page in the sidebar and the entries of the lists, Enter opens, **Esc** closes.
