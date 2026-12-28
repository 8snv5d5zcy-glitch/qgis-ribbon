# Appearance

[Contents](index.md)

The page **Appearance** of the ribbon settings (**Settings …** in the right-click menu of the ribbon or in the ▾ menu of the Quick Access Toolbar) controls the look. Changes apply immediately, **Cancel** takes them back.

![Appearance menu](../images/en/appearance_menu.png)

| Entry | Effect |
|---|---|
| Automatic (like QGIS) | light or dark, following the QGIS theme |
| Light, Dark | fixed mode |
| Accent Moss, Cobalt, Amber | color of the selected tab, highlights and buttons |
| Own Icons | the icons of the ribbon; switched off, the ribbon uses the QGIS icons |
| Animations | short transitions, for example when switching tabs |
| Kontur for All of QGIS | panels, layer tree, menu bar and status bar in the same style as the ribbon, scroll bars of all windows (also the attribute table) in the accent color |

![Ribbon in dark mode](../images/en/dark.png)

With **Kontur for All of QGIS** the whole window follows the ribbon:

![QGIS with Kontur for All of QGIS in dark mode](../images/en/dark_window.jpg)

In dark mode, the buttons in QGIS dialogs also get dark faces (for example the operator buttons in the expression editor), and the indicator icons to the right of a layer in the layer tree (such as "filter active" or "temporary layer") are lightened.

Switching it off restores the previous QGIS style exactly. In the Windows high-contrast mode the ribbon uses the system colors.

## Labels: ribbon names or QGIS names

Many commands have a shorter or different name in the ribbon than in QGIS, so that the buttons stay narrow. If you are used to the names in the QGIS menus, choose under **Labels** on the page **General** of the ribbon settings:

| Setting | The buttons show |
|---|---|
| Ribbon names | the name of the ribbon (default) |
| QGIS names | the name from QGIS, as in menus and toolbars |
| QGIS names (shortened) | the name from QGIS; very long names in a shorter form |

The tooltip always shows the other name as well ("QGIS: …" or "Ribbon: …"), and the command search finds a command under all its names. Tabs, groups, galleries and commands that exist only in the ribbon keep their names.

Some QGIS names are so long that they make the ribbon wider. The settings page shows how many there are and then offers **Use shortened QGIS names**. The ribbon is rebuilt after **OK**, in the layout windows as well.

## Hiding the QGIS menu bar

The ribbon contains the commands of the menu bar. If you need the room for the map, choose **Hide QGIS Menu Bar** on the page **General** of the ribbon settings. The menus stay available:

- via the **☰** button at the far left of the ribbon header (all menus of the menu bar, including those of plugins),
- with **Alt+letter** as before (for example Alt+P for Project),
- via the commands **QGIS Menus** and **Project Menu**, **Settings Menu** … in the editor, which you can put into your own groups or the Quick Access Toolbar.

On the Mac the menu bar is at the top of the screen and the entry is not offered. Keyboard shortcuts such as Ctrl+S keep working. Choosing the entry again shows the menu bar again. QGIS remembers the setting; in the classic QGIS interface and after deactivating the plugin the menu bar is always there.

## Classic QGIS interface

**Classic QGIS Interface** on the page **General** of the ribbon settings removes the ribbon and brings back the QGIS toolbars as they were. QGIS remembers this choice for the next start.

To return to the ribbon, choose **View › Ribbon Interface** in the QGIS menu bar.

Deactivating or uninstalling the plugin also restores the QGIS toolbars and the window layout.
