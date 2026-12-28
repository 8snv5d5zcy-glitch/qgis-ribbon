# Changelog

## 1.9.1 (2026-12-28)

- Passes the security checks of the QGIS plugin repository again; no changes in behavior.

## 1.9.0 (2026-12-28)

New

- Map tabs: several maps in one project, each with its own map theme, extent, rotation and layer style.
- Layout tabs: all layouts in one layout window.
- Project view: start page with recent and pinned projects and templates.
- Attribute table: its own contextual tab and keyboard navigation with zoom and flash.
- Shape tools, your own dropdowns, menus and galleries, optionally the original QGIS names on the buttons.
- Keyboard shortcuts managed directly in the ribbon, with export and import.
- Georeferencing: swipe and flicker to compare the image with the map.
- One settings dialog for the whole ribbon.

Fixed

- QGIS no longer crashes when a ribbon menu command runs while the ribbon is rebuilt.
- QGIS no longer crashes when a large project is opened from a menu and a plugin adds commands while it loads.
- QGIS no longer crashes when a tool is started by clicking a command search result.
- On QGIS 4, the two Remove Vertices mesh commands, which crash QGIS, are no longer offered.
- A changed fill color now shows up in the Layers panel right away.
- The atlas takes over a new coverage layer, filter or sorting immediately.
- Atlas features without a page name are listed as "Page n" instead of an empty line.
- Check boxes in the Items panel of the layout window are visible in dark mode.
- A maximized layout window stays on the screen it is on.
- Buttons for plugin panels keep working after the toolbar context menu has been opened.
- Gallery tiles are no longer cut off on QGIS 4.
- Rotated images are georeferenced without a black area around them.

## 1.8.0 (2026-11-17)

- Georeference in the map: Georeference in the Imagery tab now places an image directly in the map, without the QGIS Georeferencer window (which stays in the dropdown as QGIS Georeferencer). It works on a temporary copy of the active raster layer or of an image file; the image itself is not changed. The new contextual tab Georeference offers Fit to Display, Move, Scale and Rotate Image (drag in the map; Shift scales each axis freely, Ctrl rotates in steps of 15°, Esc cancels the drag), Rotate Left/Right 90°, Flip Horizontally/Vertically, Show Image, Opacity, Undo, Redo and Cancel. Closing the project, the classic interface or unloading the plugin cancel the session; the temporary layer is never saved with the project.
- Control points for Georeference: Add Control Point (click the image, then the target in the map, with snapping), a Control Points panel with residuals, check boxes, delete and zoom, Load and Save Points in the format of the QGIS Georeferencer, and a Transformation list (Automatic, Helmert, Affine, Polynomial 2 and 3, Thin Plate Spline, Projective) that shows the result right away. Save Georeference writes a world file and an .aux.xml next to the image without changing it; Warp to New File writes a GeoTIFF in the background with progress and can replace the original layer. A new guide page describes georeferencing in the map.
- Layout window, Layout tab rearranged with clear weight: Clipboard (Paste with Paste in Place in its dropdown), Selection (the selection commands in one dropdown), Page, Navigate (Full Page large, the other zoom tools as small buttons) and Layout (New Layout with page sizes and Layout from Template, Layouts, and a Manage dropdown). The Layout group moved there from the Insert tab; a saved arrangement that still refers to the old group on the Insert tab loads with a note and without that group.
- Layout window, new page commands, each one undo step: Orientation (portrait or landscape for the page shown), Delete Page (the last page stays), Margin Guides (four guides 5 to 20 mm from the edges) and Go to Page (a list of the pages, from two pages on). Page Properties opens from the small arrow of the Page group. In a report without a selected section, the page commands are gray. Quick Access in the layout window has Export as PDF too.
- Layout window, Insert tab with ready-made items: the dropdowns of Map, Scale Bar and North Arrow offer, after drawing by hand, a map of the current map view, a map theme or a bookmark (filling an empty page), every scale bar style (linked to the map, below it) and the QGIS north arrows (linked to the map, top right in it). Basic Layout adds what the page is missing: title, map, legend, scale bar and north arrow, arranged for the page. Each insert is one undo step and selects the new item.
- Layout window, output without panels: the Share tab has Export (PDF, image and SVG in one button), Resolution, Save World File, PDF to Project Folder (no dialog; the folder is remembered in the project, overwriting asks unless turned off) and Export All Layouts (also in the main window). The Atlas tab has Atlas from Active Layer and fields for coverage layer, page name, filter and sorting. The Format tab has Copy Format and Paste Format.
- Snapping settings one by one in the Edit tab: next to Snapping (with Snapping Options in its dropdown) are Mode, a Snapping Type dropdown with check marks for each type and Tolerance with its unit. The ribbon editor offers more: each snapping type as a toggle, Overlaps, Tolerance Unit, Scale-Dependent Snapping with minimum and maximum scale, Tracing Offset and Advanced Snapping Configuration. The ribbon and the QGIS snapping toolbar always show the same, also after loading a project; with advanced configuration the per-layer fields are grey.
- New commands **New Script**, **Script from Template**, **Open Script**, **Add Script to Toolbox**, **New Model**, **Open Model** and **Add Model to Toolbox** in the dropdown **Scripts and Models** (Analysis tab, group Tools); before, they were only in the toolbar of the Processing Toolbox panel.
- Your own Processing scripts without an icon of their own show a script symbol (a sheet with a run triangle) instead of the QGIS gear, in light and dark mode. Scripts with their own icon, models and QGIS tools keep their icons.
- Extensions tab and ribbon editor find plugin commands they missed before: commands a plugin puts into QGIS's own menus or toolbars (for example Spreadsheet Layers under Layer > Add Layer), commands a plugin registers for keyboard shortcuts under a QGIS-like name (for example Layout Panel), and toolbar buttons that have no action of their own (for example Theme Switcher; the ribbon button keeps the text the plugin button had when the ribbon was built). Commands of Processing and other plugins that come with QGIS stay out.
- Plugins with their own menu in the menu bar (for example HCMGIS or MMQGIS) are now in the Extensions tab and the ribbon editor; before, all of their commands were missing. Submenus with several entries become a dropdown button, each entry stays a command of its own. Several toolbar buttons of a plugin with the same text (for example Clipper) each get their own button; before, only one remained and it ran the last of them. Plugin commands are recognised also when the plugin keeps them deeper in its own objects or not at all.

- Fixed a crash of QGIS (access violation) when clicking Edit, or any other command another plugin listens to, after the ribbon had been rebuilt, reloaded or switched to the classic interface. Python's garbage collection could free the functions other plugins, such as Processing, had connected to QGIS actions, together with the remains of the old ribbon.
- Keyboard shortcuts of commands that only sit in a toolbar the ribbon hides (QGIS toolbars, plugin toolbars, layout window) work again; before, for example, a plugin command with its own shortcut but no menu entry did nothing.
- A plugin that refills its menu each time it opens no longer makes the ribbon rebuild (and close an open menu). The ribbon never rebuilds while a menu is open. Panels and QGIS menus that QGIS recreated are found again instead of reporting an error. Notes about missing entries of an arrangement appear in the log once per session.
- Command search finds every tool of the Processing Toolbox and your own scripts and models, also by their internal name and tags (*fix* finds **Fix Geometries**), also when the tool already sits in the ribbon. Your own scripts and models are listed first; new and deleted scripts are picked up right away. Entries of toolbar dropdowns and embedded buttons are found, hidden actions no longer. The result list is at least 460 pixels wide and shows the location next to the name, shortened first. The functions of the ribbon (customize, arrangements, appearance, classic interface, guide) can be searched with the location *Ribbon*.
- Little room: the contextual tabs of the selected layer stay in view also with German labels in a narrow window, also when you choose one of them and when the tab bar shows scroll arrows; if the tabs still do not fit, the search field becomes narrower and then a magnifier button (click or Alt+Q opens the field over the tabs). Scale fields show 1:1,000,000 completely, number fields in the layout window show their unit, the snapping mode shows "Advanced Configuration" completely. A gallery gives up tiles before neighbouring groups lose their labels. Icons of a group without labels share rows instead of leaving gaps. A collapsed group shows its full name. KeyTips of medium buttons sit below the icon. Tooltips break lines before paragraphs.
- Fixed an error when toggling panel visibility (Ctrl+Tab) with the ribbon.
- Loading a project is no longer slower with the ribbon: the radio buttons of mutually exclusive groups in the layers panel are drawn again once QGIS has finished reading (before, loading took up to 15 % longer in QGIS 4).
- Rebuilding the ribbon of a layout window (every section change in a report) is faster. The ribbon follows palette changes through its own window instead of an application-wide event filter under Qt 6.
- Contextual tabs after switching layers: switching from a raster layer or a group to a vector layer could leave Labeling and Data out of view, and the raster tab could sit at the very edge of the tab bar. This happened with QGIS 3.44 when the tabs did not fit into the window. All tabs of the new context are now in view, right after the main tabs.
- Narrow windows: the tab bar first gets more compact (less padding, then a shorter or no context name) before scroll arrows appear. The right scroll arrow on QGIS 3.44 now reaches the last tab.
- Unloaded or reloaded plugins: clicking a ribbon button whose plugin action was deleted no longer shows an error; a reloaded plugin's new action is used right away. The command search no longer fails on deleted QGIS actions.
- Entries of plugins that are not loaded and of deleted scripts are hidden in the ribbon and in Quick Access until they are available again. The ribbon editor shows them faded and offers "Remove Orphaned Entries ...".
- Tooltips of other plugins and descriptions of Processing tools no longer show raw HTML tags such as `<br>` or broken entities; line breaks are kept and long texts are shortened.

## 1.7.1 (2026-11-02)

- macOS with QGIS 3.44: fixed QGIS crashing shortly after start, and then at every start, while the plugin is active. The cause was an application-wide event filter of the plugin, which PyQt5 on macOS cannot handle. On macOS with QGIS 3.44 the plugin therefore leaves out the KeyTips (Alt) and the entry Customize KeyTips; menus that other plugins open from their own button appear where that hidden toolbar button was. Everything else is unchanged. QGIS 4 on macOS, Windows and Linux are not affected.
- README: new section Troubleshooting, how to start QGIS without plugins or remove the plugin folder if QGIS crashes at start.
- Scroll arrows of the tab bar (narrow window): they have their own place and background now. Before, they were hardly visible, and on macOS with QGIS 4 they lay on top of each other over the last tab.
- Whole interface appearance: placeholder text in input fields gets the theme color on QGIS 4 too; the message field and the buttons of the status bar, scroll areas in panels (e.g. Layer Styling) and the titles of collapsible groups follow the appearance; switching the appearance off restores the panels right away instead of after a restart.
- Thanks to PawelKra (https://github.com/PawelKra) for finding and fixing these on macOS with QGIS 4 (pull request #1). The QGIS 4 fixes in the same pull request had already been made independently for 1.7.0.

## 1.7.0 (2026-11-02)

- QGIS 4: the plugin now loads and runs on QGIS 4.2 as well as on QGIS 3.44 (`qgisMaximumVersion=4.99`, one code base). Fixed on QGIS 4: the plugin did not load (`QUndoCommand` moved), the font style field of the Labeling tab, plugin menus opening under their button, switching Identifiable layers, and the appearance Automatic following a palette change of QGIS. Tested on Windows with QGIS 3.44 and 4.2; the automated tests also run on Linux. macOS should work (the automated tests pass with QGIS 4.2), but nobody has tried it on a real Mac yet; feedback from Mac users is welcome.
- QGIS 4: new commands in the ribbon editor and the command search, offered only on QGIS 4: Digitize with Bézier Curve, Digitize with NURBS Curve, Chamfer / Fillet, Copy Features in an Array, Manage Elevation Profiles, Select Annotations and six commands for editing meshes. The default ribbon is the same on both versions. A saved arrangement with such a command still loads on QGIS 3.44, without that command and with a note.
- macOS: KeyTips continue into the expanded ribbon and into collapsed groups. On the Mac these open as the active window, which ended the KeyTips before (found in an automated test run, not yet checked on a real Mac).
- New in the ribbon editor on both versions: Digitize with Segments. It switches back from curve digitizing while the toolbars are hidden.
- New: ribbon in the print layout window, on by default. It replaces the toolbars of that window with the tabs Layout, Insert, Atlas, View and Share. **Ribbon in Layout Window** in the Quick Access menu switches it off and on, also for open windows. The menu bar and panels stay; the plugins' own toolbars stay as a second row.
- Tabs for the selected item: Format for any selection, and Map, Text, Legend, Scale Bar, Picture, Shape or Table for exactly one item. Values are edited right in the ribbon, the Item Properties panel follows along, and every change is one undo step.
- Atlas tab: a Feature field jumps to a feature during the preview.
- Reports get the ribbon too, with a Report tab (settings, Report Organizer, export, print) instead of Atlas and Share. The tabs work with the section you are editing.
- KeyTips, command search, the ribbon editor, galleries and Quick Access work in the layout window, with settings of their own. The editor there changes only the layout window.
- Saved arrangements and arrangement files now contain both windows (format version 5). Older arrangements still load and leave the layout window as it is.
- Extensions tab in the layout window, only when plugins put their own commands into its toolbars. It updates when a plugin adds or removes one, in that window only.
- New Layout in the layout window has the page sizes A4 and A3. New button **Layout from Template** in the layout window and on the Share tab of the main window: choose a template from the QGIS template folders or any .qpt file.
- New menu **Page Size** on the Layout tab: A4 to A0, landscape or portrait, for the page shown, as one undo step.
- Appearance, whole interface and Hide QGIS Menu Bar apply to all windows. Classic QGIS Interface also brings back the toolbars of the layout window.
- Closing the window, Classic QGIS Interface and deactivating the plugin restore the layout window exactly.
- Guide: new page Ribbon in the Layout Window.

## 1.6.1 (2026-10-30)

- Fixed: on macOS the ribbon failed to load with `AttributeError: 'RibbonTabBar' object has no attribute '_metrics'`. On macOS Qt lays out the tab bar while it is still being created; the tab bar, the tab pages and the guide now set up their state first.
- macOS: shortcuts that macOS uses itself are replaced. Minimize the ribbon with ⌥⌘T (⌘F1 mirrors the displays), add a command to Quick Access in the ribbon editor with ⌃Q (⌘Q quits QGIS), redo in the editor with ⇧⌘Z.
- macOS: tooltips, messages and the KeyTip hints show the Mac keys (⌘Z, ⌥, ⌫) instead of Ctrl, Alt and Del. Windows and Linux are unchanged.
- Hide QGIS Menu Bar is no longer offered when the menu bar is native (macOS, global menus on Linux): it is outside the QGIS window and cannot be hidden there.
- Guide: new section On the Mac on the Keyboard page.

## 1.6.0 (2026-10-29)

- Labeling tab: the new Label Classes button switches between labeling by class (rule-based) and one simple label. With classes on, all groups of the tab (visibility range, text symbol, placement) read and change only the class chosen in the list; before, most of them changed all classes. With classes off, they control the simple label and the class commands are grayed out.
- The scale limits of a class are stored in the scale range of its rule, the values shown in the rule list of the layer properties. Clear Limits removes the range of the rule and any range in the label settings; a hint shows when a class has such an additional range.
- Switching never loses a version: the label version that is not in use is kept as XML in the layer (custom properties) and saved with the project. The first switch turns the simple label into the class Default, switched off, so nothing is labeled twice. New Class switches classes on and creates a class that is switched on.
- Fixed: choosing Graduated in the symbology gallery failed with an error.
- Symbol group: Class is grayed out when the symbology has a single symbol, because there is nothing to choose.

## 1.5.0 (2026-10-29)

- Appearance tab of vector layers, new Symbol group: choose a class (category, class or rule, also by clicking it in the Layers panel) and change its fill color, outline color and width directly; with All … the width applies to every class. Edit Symbol opens the QGIS symbol editor for the class. Works with single symbol, categorized, graduated and rule-based symbology and inside point cluster and displacement; every change is one step on the style undo stack.
- Hide QGIS Menu Bar (▾ menu and right-click menu) for more room: the menu bar gets no height, keyboard shortcuts and Alt+letter keep working, and a ☰ button at the left of the ribbon header opens all QGIS menus. The classic interface and deactivating the plugin always bring the menu bar back.
- 82 further commands in the ribbon editor and the search: every page of the options dialog (**Options: …**), Manage and Install Plugins, the help commands (About, Check QGIS Version, Report an Issue, API documentation …), decorations (grid, scale bar, north arrow, title, copyright, image, layout extents), layer visibility, full screen, map only, panels and toolbars, elevation profile, 3D globe and more, and every menu of the QGIS menu bar as a dropdown (**Project Menu** … and **QGIS Menus** with all of them). Search Settings now opens the Locator page of the options.
- Arrangements: new Save Arrangement saves changes into the current arrangement (the one loaded or saved last); Save Current Arrangement As … creates a new one and asks before overwriting an existing name.
- The dropdowns of split buttons and menus can be customized too, for example Advanced Digitizing: in the ribbon editor drop a command (also of another plugin) onto the middle of a button with ▾, or use Customize Dropdown … in its properties. The change applies wherever the button appears; arrangement format 4 (older formats are still read).
- Every gallery can be customized, also dropdown galleries such as Basemap or Bookmarks: right-click the gallery in the ribbon (Customize Gallery …) or use the new button in the ribbon editor. Galleries accept any button, including commands of other plugins and Toolbox tools; a plugin command stays as a placeholder while its plugin is not loaded.
- Buttons with a dropdown keep their dropdown when the window is wide; their entries are no longer shown again as small buttons next to them (that caused duplicates).
- View tab: Simulate Color Blindness is a single button with the QGIS preview menu; the separate Deuteranopia Preview is still available in the ribbon editor.
- Edit tab, Construction: one Advanced Digitizing button with Construction Panel in its dropdown instead of two buttons side by side. Advanced Digitizing only switches the construction aids on or off and no longer opens the panel (also not when changing tools); Construction Panel only shows or hides the panel.

## 1.4.1 (2026-10-27)

- Qt6 preparation for QGIS 4: all Qt and QGIS enums are fully qualified, `exec()` replaces `exec_()`, mouse and drag positions go through one helper. One code base for QGIS 3.44 (Qt5) and QGIS 4 (Qt6), `supportsQt6=True` in the metadata. Not yet tested on QGIS 4. No change in behavior.

## 1.4.0 (2026-10-27)

- New Fields group in the Data tab of vector layers and tables: Add Field (name, type, length, precision, alias, comment), Delete Fields, Rename Field and the Field Calculator. In edit mode changes go into the edit buffer, otherwise they are written to the data source after confirmation; buttons follow what the data source supports.
- 94 further QGIS commands available in the ribbon editor and in the search (command pool), among them direct access to the pages of the layer, project and options dialogs, Save Style and layer tree actions; QGIS submenus open below the search field.
- Ribbon editor: built-in tabs and groups (also plugin groups in the Extensions tab) can be deleted, not only hidden, and restored later.
- Layer tree shows mutually exclusive groups with round check boxes, wider opacity slider, stronger group separators, no tab jump away from your own tabs, plugin menus open below their button.

## 1.3.0 (2026-10-26)

- Appearance tab for vector and raster layers: visibility range, effects (opacity, blending mode, for vector layers also feature blending mode) and compare (swipe, flicker with adjustable interval).
- Vector layers: aggregation for point layers (point cluster, point displacement, heatmap; None restores the previous symbology).
- New contextual tabs: Group (render as group, mutually exclusive, zoom to group; opacity, blending mode and visibility range for the group), Vector Tiles (symbology, labels on/off), Point Cloud (rendering, point size, maximum error) and Mesh (scalar and vector dataset, mesh frame).
- 15 new commands and controls with icons of the own icon set; guide extended in both languages.

## 1.2.1 (2026-10-26)

- Fix: QGIS could crash on exit (access violation) when a plugin whose commands the ribbon shows in the Extensions tab was unloaded before the ribbon.

## 1.2.0 (2026-10-26)

- Edit tab, Editing: **Save** and **Discard** act on the active layer only and keep editing on; **Discard** asks first. **Save All** and **Discard All** (formerly Save Edits and Discard Edits) act on all layers being edited and show a layer stack in their icons.
- Labeling tab: **New Class** creates a label class from the selected one, **Delete Class** removes the selected one (the last class stays).
- **Label** sets a placement that fits the geometry, for lines Parallel; before, new labels on lines could stay invisible.
- Labeling tab: the separate Expression button is gone; the Field box has its own expression button. Expression is still available in the ribbon editor.

## 1.1.0 (2026-10-26)

- Edit tab: new group Construction with the Advanced Digitizing switch and the Construction Panel; Snapping gains tracing, self-snapping and snapping to intersections.
- Map tab, Labeling: show/hide, pin, highlight pinned, move, rotate and change labels.
- 23 further QGIS commands from the hidden toolbars can be added in the ribbon editor (for example Zoom Out, Refresh, Field Calculator, Temporal Controller) and are found by the command search.
- 28 new icons in the own icon set.

## 1.0.0 (2026-10-26)

First public release.

- Ribbon with the tabs Map, Insert, Analysis, View, Edit, Imagery, Share and Extensions, and contextual tabs for vector layers, tables and rasters.
- Buttons in three sizes, split buttons, menus, galleries, controls for layer and label settings, dialog launchers, rich tooltips, adaptive width.
- Quick Access Toolbar, KeyTips (Alt) with your own KeyTips, command search, minimizing.
- Graphical ribbon editor with drag and drop, keyboard operation and undo; gallery customization; arrangements to save, load, export and import.
- Appearance: automatic, light or dark, accent colors Moss, Cobalt and Amber, own icon set, optional style for the whole QGIS window, Windows high-contrast support.
- Extensions tab for plugin commands; own Processing scripts, models and all toolbox tools in the editor.
- Domains dialog and further own commands where QGIS has no single command.
- Switch to the classic QGIS interface; deactivating the plugin restores QGIS exactly.
- User interface in English and German; built-in guide in both languages.
