"""Design „Kontur“: Themes, Icons, adaptive Gruppen, KeyTips, Gesamtbild."""
import pytest
from qgis.core import QgsApplication
from qgis.PyQt.QtCore import QSize
from qgis.PyQt.QtGui import QColor, QIcon, QPixmap
from qgis.PyQt.QtWidgets import QApplication, QLabel, QMenu, QToolButton

from qgis_ribbon.core import extensions as ext
from qgis_ribbon.kit import theme_tokens
from qgis_ribbon.plugin import RibbonPlugin
from qgis_ribbon.qgis_integration.user_settings import KEY_DESIGN_MODE, KEY_DESIGN_WHOLE
from qgis_ribbon.ui import icons
from qgis_ribbon.kit import theme
from qgis_ribbon.ui.group_widget import COLLAPSED
from qgis_ribbon.ui.keytips import KeyTipController
from qgis_ribbon.ui.ribbon_widget import TEXT_WHOLE
from qgis_ribbon.ui.whole_theme import MARKER

from test_plugin import snapshot


def settle():
    for _ in range(3):
        QgsApplication.processEvents()
    QgsApplication.sendPostedEvents(None, 0)
    QgsApplication.processEvents()


@pytest.fixture
def plugin(fake_iface, settings):
    mw = fake_iface.mainWindow()
    mw.resize(1600, 900)
    mw.show()
    settle()
    p = RibbonPlugin(fake_iface, settings=settings)
    p.initGui()
    settle()
    yield p
    p.unload()
    settle()
    theme._set_current(theme.themes().tokens("hell"), {"mode": "auto", "whole": False, "icons": True})


def design_page(w):
    dlg = w.settings_dialog("design")
    return dlg, dlg.page("design")


def choose(combo, text):
    index = combo.findText(text)
    assert index >= 0, text
    combo.setCurrentIndex(index)


def pixel(icon, mode=QIcon.Mode.Normal):
    img = icon.pixmap(QSize(32, 32), mode).toImage()
    seen = set()
    for x in range(32):
        for y in range(32):
            c = img.pixelColor(x, y)
            if c.alpha() > 200:
                seen.add(c.name())
    return seen


def test_mode_switch_restyles_without_rebuild(plugin, settings):
    w = plugin.widget
    page = w.page("karte")
    dlg, page_d = design_page(w)       # die Seite „Tastatur“ baut alle Tabs (Kürzel je Element)
    buttons = len(w.findChildren(QToolButton))
    assert [page_d.mode.itemText(i) for i in range(page_d.mode.count())] == ["Automatisch (wie QGIS)", "Hell",
                                                                             "Dunkel"]
    assert page_d.accent.findText("Moos") >= 0
    assert page_d.icons.text() == "Eigene Icons" and page_d.motion.text() == "Animationen"
    assert page_d.whole.text() == TEXT_WHOLE and page_d.whole.isEnabled()
    choose(page_d.mode, "Dunkel")                                  # wirkt sofort (Vorschau)
    settle()
    assert settings.value(KEY_DESIGN_MODE) == "dunkel"
    assert theme.current()["mode"] == "dunkel"
    assert theme.current()["win"] in w.styleSheet()
    assert theme.css("win") in plugin.toolbar.styleSheet()
    assert w.page("karte") is page and len(w.findChildren(QToolButton)) == buttons
    choose(page_d.accent, "Kobalt")
    settle()
    assert theme.current()["accent"] == "kobalt"
    dlg.accept()
    assert settings.value(KEY_DESIGN_MODE) == "dunkel"
    dlg.deleteLater()


def test_design_cancel_restores(plugin, settings):
    w = plugin.widget
    before = dict(plugin.themes.settings())
    dlg, page_d = design_page(w)
    choose(page_d.mode, "Dunkel")
    page_d.motion.setChecked(not before["animations"])
    settle()
    assert theme.current()["mode"] == "dunkel"
    dlg.reject()
    settle()
    assert plugin.themes.settings() == before
    dlg.deleteLater()


def test_icons_follow_theme_and_switch_off(plugin):
    w = plugin.widget
    act = next(b.defaultAction() for b in w.findChildren(QToolButton)
               if b.defaultAction() is not None and hasattr(b.defaultAction(), "command")
               and b.defaultAction().isEnabled())
    assert isinstance(act.icon(), QIcon) and not act.icon().isNull()
    light = pixel(act.icon())
    assert theme.current()["text"].lower()[:7] in light
    plugin.themes.set("mode", "dunkel")
    dark = pixel(act.icon())
    assert theme.current()["text"].lower()[:7] in dark and dark != light
    faint = QColor(theme.current()["faint"][:7])
    for name in pixel(act.icon(), QIcon.Mode.Disabled):   # gesperrt: nur „faint“ (± Kantenglättung)
        c = QColor(name)
        assert max(abs(c.red() - faint.red()), abs(c.green() - faint.green()),
                   abs(c.blue() - faint.blue())) <= 3, name
    # Eigene Icons aus: QGIS-Icon (Rückfall) statt Kontur
    red = QPixmap(32, 32)
    red.fill(QColor("#ff0000"))
    icon = icons.command_icon(act.command, QIcon(red))
    assert "#ff0000" not in pixel(icon)
    plugin.themes.set("icons", False)
    assert pixel(icon) == {"#ff0000"}
    plugin.themes.set("icons", True)
    assert "#ff0000" not in pixel(icon)


def test_every_shown_command_uses_kontur_icon(plugin):
    s = icons.icon_set()
    assert s is not None
    w = plugin.widget
    for tab in w.tab_ids():
        w.ensure_built(w.tab_ids().index(tab))
    for btn in w.findChildren(QToolButton):
        act = btn.defaultAction()
        if act is None or not hasattr(act, "command") or ext.is_runtime(act.command.id):
            continue   # Plugin-Aktionen und Werkzeuge behalten ihr QGIS-Icon
        assert s.for_command(act.command.id) is not None, act.command.id


def used_width(page):
    groups = [g for g in page.groups if not g.isHidden()]
    return sum(g.width() for g in groups) + theme.GROUP_GAP * (len(groups) - 1)


@pytest.mark.parametrize("tab", ["karte", "bearbeiten", "einfuegen"])
def test_groups_use_available_width(plugin, fake_iface, tab):
    mw = fake_iface.mainWindow()
    w = plugin.widget
    w.select_tab(tab)
    settle()
    page = w.page(tab)
    targets = len(w.targets(tab))
    history = []
    for width in (700, 1000, 1400, 1900, 2600):
        mw.resize(width, 900)
        settle()
        avail = page.available_width()
        used = used_width(page)
        choice = [g.variant for g in page.groups]
        history.append(used)   # nicht die Summe der Fassungen: Ihre Schritte sind je Gruppe verschieden breit
        assert used <= avail or all(v == 0 for v in choice), (width, used, avail)
        # Kein Schritt nach oben hätte noch gepasst (Fläche ausgenutzt)
        for g in page.groups:
            if g.variant + 1 < len(g.variants()):
                grow = g.variants()[g.variant + 1][1] - g.width()
                assert used + grow > avail, (width, g.group.id)
        assert len(w.targets(tab)) == targets   # KeyTip-Ziele stabil
    assert history == sorted(history)
    assert history[0] < history[-1]


def test_narrow_collapses_and_keytips_reach_group(plugin, fake_iface):
    mw = fake_iface.mainWindow()
    w = plugin.widget
    # Tab mit einer Gruppe, die eingeklappt schmaler ist als ihre kleinste Fassung
    tab = next(t for i, t in enumerate(w.tab_ids()) if w.is_tab_visible(t)
               and any(g.variants()[0][0] == COLLAPSED for g in w.ensure_built(i).groups))
    w.select_tab(tab)
    settle()
    page = w.page(tab)
    # Schmaler als das Hauptfenster werden kann (Mindestgröße der Docks)
    page.available_width = lambda: 40
    page.relayout(force=True)
    settle()
    collapsed = w.collapsed_groups(tab)
    expected = [g for g in page.groups if g.variants()[0][0] == COLLAPSED]
    assert expected and collapsed == expected
    assert all(g.variant == 0 for g in page.groups)
    # Der Knopf ist so breit wie seine Beschriftung (nie gekürzt)
    for g in collapsed:
        btn = g.collapse_button
        text = max(btn.fontMetrics().horizontalAdvance(line) for line in btn.text().splitlines())
        assert btn.width() >= text + 8, (g.group.id, btn.width(), text)
    mw.activateWindow()
    QApplication.setActiveWindow(mw)
    keys = KeyTipController(w, mw)
    keys.install()
    try:
        keys.start()
        hit = next(i for i in keys.items if i.tab_id == tab)
        for ch in hit.code:
            keys.type_char(ch)
        settle()
        assert keys.level == 1
        group_items = [i for i in keys.items if i.group is not None]
        assert {i.group for i in group_items} == set(g for g in collapsed if g.collapse_button.isVisible())
        item = group_items[0]
        codes = [i.code for i in keys.items]
        assert len(set(codes)) == len(codes)
        for ch in item.code:
            keys.type_char(ch)
        settle()
        assert keys.level == 2 and item.group.popup.isVisible(), ("aktives Fenster", QApplication.activeWindow())
        assert keys.items and all(i.widget.window() is item.group.popup for i in keys.items)
        labels = [l for l in item.group.popup.findChildren(QLabel, "ribbon_keytip") if l.isVisible()]
        assert len(labels) == len(keys.items)
        keys.back()
        settle()
        assert keys.level == 1 and not item.group.popup.isVisible()
    finally:
        keys.uninstall()
        del page.available_width
        page.relayout(force=True)


def test_whole_theme_applies_and_unload_restores(fake_iface, settings):
    mw = fake_iface.mainWindow()
    mw.setStyleSheet("QStatusBar { margin: 0px; }")
    settle()
    before = snapshot(mw)
    p = RibbonPlugin(fake_iface, settings=settings)
    p.initGui()
    settle()
    assert MARKER not in mw.styleSheet()
    p.themes.set("whole", True)
    assert settings.value(KEY_DESIGN_WHOLE) == "true"
    assert mw.styleSheet().startswith("QStatusBar { margin: 0px; }") and MARKER in mw.styleSheet()
    p.themes.set("mode", "dunkel")
    assert theme.css("win") in mw.styleSheet()
    p.themes.set("whole", False)
    assert mw.styleSheet() == "QStatusBar { margin: 0px; }"
    p.themes.set("whole", True)
    p.unload()
    settle()
    after = snapshot(mw)
    for key in before:
        assert after[key] == before[key], key
    mw.setStyleSheet("")
    theme._set_current(theme.themes().tokens("hell"), {"mode": "auto", "whole": False})


def test_scrollbars_use_the_accent_everywhere_and_restore(fake_iface, settings):
    """Rollbalken im Akzent: im Ribbon und in Dialogen immer, mit „ganz QGIS“ in allen Fenstern."""
    app = QgsApplication.instance()
    old = app.styleSheet()
    app.setStyleSheet("QToolTip { margin: 0px; }")
    dark = theme.themes().tokens("dunkel")
    assert "QScrollBar::handle { background: %s;" % theme.css("acc", dark) in theme.widgets_qss(dark)
    assert theme.css("bord", dark) not in theme.scrollbar_qss(dark)
    p = RibbonPlugin(fake_iface, settings=settings)
    loaded = False
    try:
        p.initGui()
        loaded = True
        settle()
        assert app.styleSheet() == "QToolTip { margin: 0px; }"   # ohne „ganz QGIS“ unberührt
        p.themes.set("mode", "dunkel")
        p.themes.set("whole", True)
        sheet = app.styleSheet()
        assert sheet.startswith("QToolTip { margin: 0px; }\n" + MARKER)
        assert "QScrollBar::handle { background: %s;" % theme.css("acc") in sheet
        # Attributtabelle und andere Fenster außerhalb des Hauptfensters erreicht nur dieses Stylesheet
        p.themes.set("whole", False)
        assert app.styleSheet() == "QToolTip { margin: 0px; }"
        # ein anderes Plugin hängt etwas an: bleibt beim Wechsel des Akzents und beim Abschalten erhalten
        p.themes.set("whole", True)
        app.setStyleSheet(app.styleSheet() + "\nQLabel#fremd { margin: 1px; }")
        p.themes.set("mode", "hell")
        sheet = app.styleSheet()
        assert sheet.count(MARKER) == 1 and "QLabel#fremd { margin: 1px; }" in sheet
        assert "QScrollBar::handle { background: %s;" % theme.css("acc") in sheet
        p.themes.set("whole", False)
        assert app.styleSheet() == "QToolTip { margin: 0px; }\nQLabel#fremd { margin: 1px; }"
        app.setStyleSheet("QToolTip { margin: 0px; }")
        p.themes.set("whole", True)
        app.setStyleSheet(app.styleSheet() + "\nQLabel#fremd { margin: 1px; }")
        p.unload()
        loaded = False
        settle()
        assert app.styleSheet() == "QToolTip { margin: 0px; }\nQLabel#fremd { margin: 1px; }"
    finally:
        if loaded:
            p.unload()
            settle()
        app.setStyleSheet(old)
        theme._set_current(theme.themes().tokens("hell"), {"mode": "auto", "whole": False})


def test_whole_theme_starts_on_when_saved(fake_iface, settings):
    settings.setValue(KEY_DESIGN_WHOLE, "true")
    mw = fake_iface.mainWindow()
    before = mw.styleSheet()
    p = RibbonPlugin(fake_iface, settings=settings)
    p.initGui()
    settle()
    assert MARKER in mw.styleSheet()
    p.unload()
    settle()
    assert mw.styleSheet() == before


def test_auto_mode_follows_qgis_palette(plugin):
    app = QApplication.instance()
    old = app.palette()
    try:
        pal = app.palette()
        from qgis.PyQt.QtGui import QPalette
        pal.setColor(QPalette.ColorRole.Window, QColor("#202124"))
        app.setPalette(pal)
        settle()
        assert theme.current()["mode"] == "dunkel"
    finally:
        app.setPalette(old)
        settle()
    assert theme.current()["mode"] == "hell"


def test_shipped_tokens_pass_contrast():
    themes = theme_tokens.load()
    assert theme_tokens.check(themes) == []


# Keine Dopplungen, Menüpfeile, Palette im Gesamtbild

def visible_commands(group):
    out = []
    for btn in group.findChildren(QToolButton):
        act = btn.defaultAction()
        if btn.isVisibleTo(group) and act is not None and hasattr(act, "command"):
            out.append(act.command.id)
    return out


def test_wide_groups_show_no_command_twice(plugin, fake_iface):
    """Viel Platz: Dropdowns bleiben Dropdowns, nichts steht doppelt."""
    from qgis_ribbon.ui.controls.buttons import LargeSplitButton

    w = plugin.widget
    fake_iface.mainWindow().resize(3000, 900)
    splits = 0
    for i, tab in enumerate(w.tab_ids()):
        page = w.ensure_built(i)
        page.available_width = lambda: 10000   # Gruppe Kartenthemen: Tab Karte unter 3.44 über 5000 px
        page.relayout(force=True)
        settle()
        for g in page.groups:
            ids = visible_commands(g)
            assert len(ids) == len(set(ids)), (tab, g.group.id, ids)
            for v, mode in zip(g.views, g.mode_names()):
                if v.kind in ("split", "button"):
                    assert mode == v.ideal(), (tab, g.group.id, mode)
                if isinstance(v.widget, LargeSplitButton):
                    splits += 1
                    assert v.widget.isVisibleTo(g)
        assert not [b for b in page.findChildren(QToolButton)
                    if b.objectName().startswith(("ribbon_inline_", "ribbon_open_"))]
        del page.available_width
        page.relayout(force=True)
    assert splits > 0


def test_neuer_layer_stays_dropdown_when_wide(plugin):
    w = plugin.widget
    w.select_tab("einfuegen")
    settle()
    page = w.page("einfuegen")
    group = next(g for g in page.groups if g.group.id == "neue_layer")
    # Breiteste Fassung = definierte Fassung: kein Aufklappen
    assert len(group.variants()) - 1 == group.ideal_index()
    group.apply(len(group.variants()) - 1)
    settle()
    split = group.views[0].widget
    menu = split.menu if hasattr(split, "bottom") else split.menu()
    assert split.isVisibleTo(group)
    labels = [a.text() for a in menu.actions()]
    assert labels[0] == "GeoPackage-Layer" and "Shapefile-Layer" in labels


def test_split_with_single_qgis_menu_uses_it_directly(plugin, fake_iface):
    from qgis_ribbon.core.model import Split

    w = plugin.widget
    page = w.page("karte")
    for g in page.groups:
        for v in g.views:
            el = v.element
            if isinstance(el, Split) and len(el.items) == 1:
                res = plugin.resolver.resolve(el.items[0])
                if res.menu is not None:
                    menu = v.widget.menu if hasattr(v.widget, "bottom") else v.widget.menu()
                    assert menu is res.menu


def test_whole_theme_styles_menu_buttons_of_other_toolbars(plugin, fake_iface):
    from qgis.PyQt.QtWidgets import QToolBar

    mw = fake_iface.mainWindow()
    tb = mw.findChild(QToolBar, "mPluginToolBar")
    btn = QToolButton(tb)
    btn.setText("Plugin")
    btn.setMenu(QMenu(btn))
    btn.setPopupMode(QToolButton.ToolButtonPopupMode.MenuButtonPopup)
    tb.addWidget(btn)
    tb.show()
    plugin.themes.set("mode", "dunkel")
    plugin.themes.set("whole", True)
    settle()
    try:
        img = btn.grab().toImage()
        surf = QColor(theme.current()["win"][:7])
        dark = 0
        for x in range(img.width() - 12, img.width()):
            for y in range(img.height()):
                c = img.pixelColor(x, y)
                if c.lightness() < surf.lightness() - 12:
                    dark += 1
        assert dark == 0   # kein schwarzes Feld im Menüteil
    finally:
        plugin.themes.set("whole", False)


def test_whole_theme_sets_palette_for_layer_tree_and_restores(plugin):
    from qgis.PyQt.QtGui import QPalette

    app = QApplication.instance()
    before = QPalette(app.palette())
    plugin.themes.set("mode", "dunkel")
    plugin.themes.set("whole", True)
    settle()
    pal = app.palette()
    assert pal.color(QPalette.ColorRole.Text).name() == theme.current()["text"].lower()[:7]
    assert pal.color(QPalette.ColorRole.Base).name() == theme.current()["surf"].lower()[:7]
    assert pal.color(QPalette.ColorRole.Text).lightness() > 180   # helle Schrift im dunklen Modus
    # „Automatisch“ richtet sich weiter nach QGIS (hell), nicht nach der eigenen Palette
    plugin.themes.set("mode", "auto")
    settle()
    assert theme.current()["mode"] == "hell"
    assert app.palette().color(QPalette.ColorRole.Window).name() == theme.current()["win"].lower()[:7]
    plugin.themes.set("whole", False)
    settle()
    assert app.palette() == before


def test_tab_scroll_arrows_have_their_own_place(plugin, fake_iface):
    """Schmales Fenster: beide Scrollpfeile der Tableiste nebeneinander, nicht übereinander auf einem Tab."""
    mw = fake_iface.mainWindow()
    mw.resize(420, 700)
    settle()
    bar = plugin.widget.tabbar
    arrows = [b for b in bar.findChildren(QToolButton) if b.isVisible()]
    assert len(arrows) == 2
    left, right = sorted(arrows, key=lambda b: b.x())
    assert left.geometry().right() <= right.geometry().left()   # Qt legt sie um höchstens ein Pixel übereinander
    assert left.width() >= 20 and right.width() >= 20               # eigener Platz (::scroller)
    assert "left-arrow" in plugin.widget.styleSheet()


def test_whole_theme_colors_qgis_status_message_and_restores(plugin, fake_iface):
    """QGIS schreibt die Schriftfarbe des Meldungsfelds fest in dessen Stylesheet."""
    from qgis.PyQt.QtWidgets import QLineEdit, QStatusBar

    mw = fake_iface.mainWindow()
    bar = mw.findChild(QStatusBar) or mw.statusBar()
    edit = QLineEdit(bar)
    original = "* { border: 0; background-color: rgba(0, 0, 0, 0); color: #000000; }"
    edit.setStyleSheet(original)
    try:
        plugin.themes.set("mode", "dunkel")
        plugin.themes.set("whole", True)
        settle()
        muted = theme.color("muted", theme.current()).name()
        assert edit.styleSheet() == original.replace("#000000", muted)
        plugin.themes.set("mode", "hell")                  # Wechsel: wieder aus dem Original
        settle()
        assert edit.styleSheet() == original.replace("#000000", theme.color("muted", theme.current()).name())
        plugin.themes.set("whole", False)
        settle()
        assert edit.styleSheet() == original
    finally:
        edit.deleteLater()


def test_whole_theme_rules_for_qgis_widgets_with_own_palettes():
    from qgis_ribbon.ui.whole_theme import whole_palette, whole_qss
    from qgis.PyQt.QtGui import QPalette

    t = theme.themes().tokens("dunkel")
    qss = whole_qss(t)
    for part in ("QStatusBar QToolButton", "qt_scrollarea_viewport", "scrollAreaWidgetContents",
                 "QgsCollapsibleGroupBox::title"):
        assert part in qss
    pal = whole_palette(t, QPalette())
    assert pal.color(QPalette.ColorRole.PlaceholderText).name() == theme.color("muted", t).name()


def test_icons_share_a_row_when_labels_are_gone(plugin, fake_iface):
    """Gruppe Einrasten ohne Beschriftungen: Schalter und Einrasttyp in einer Zeile, keine Lücke."""
    w = plugin.widget
    fake_iface.mainWindow().resize(1600, 900)
    w.select_tab("bearbeiten")
    settle()
    group = next(g for g in w.page("bearbeiten").groups if g.group.id == "einrasten")
    index = next(i for i, (modes, _w) in enumerate(group.variants())
                 if modes != COLLAPSED and modes[0] == "small" and modes[2] == "small")
    group.apply(index)
    settle()
    first = group.views[0]
    switch = first._compact if first.kind == "split" else first.widget
    kind = group.views[2].widget
    assert switch.isVisibleTo(group) and kind.isVisibleTo(group)
    assert abs(switch.geometry().top() - kind.geometry().top()) < 3
    assert kind.geometry().left() > switch.geometry().right()
    assert group.width() == group.variants()[index][1]


# Kontur für ganz QGIS, dunkel: Hinweis-Symbole im Layerbaum, Druckknöpfe

def icon_lightness(icon):
    """Mittlere Helligkeit der deckenden Pixel eines Icons (24 px)."""
    img = icon.pixmap(QSize(24, 24)).toImage()
    values = [img.pixelColor(x, y).lightness() for x in range(img.width()) for y in range(img.height())
              if img.pixelColor(x, y).alpha() > 60]
    return sum(values) / len(values)


@pytest.fixture
def indicator_layer():
    """Speicherlayer im Projekt, dazu ein Indikator wie „Filter aktiv“ (QGIS-Icon)."""
    from qgis.core import QgsProject, QgsVectorLayer

    layer = QgsVectorLayer("Point?crs=EPSG:4326", "Hinweise", "memory")
    QgsProject.instance().addMapLayer(layer)
    yield layer
    QgsProject.instance().removeMapLayer(layer.id())
    settle()


def add_indicator(view, layer, name="/mIndicatorFilter.svg"):
    from qgis.core import QgsProject
    from qgis.gui import QgsLayerTreeViewIndicator

    node = QgsProject.instance().layerTreeRoot().findLayer(layer.id())
    ind = QgsLayerTreeViewIndicator(view)
    ind.setIcon(QgsApplication.getThemeIcon(name))
    view.addIndicator(node, ind)
    return node, ind


def test_lighter_pixels_keep_alpha_and_hue():
    from qgis_ribbon.ui.layer_tree_indicators import lighter_rgba

    grey = lighter_rgba(0xB42C2C2C)          # Grau der QGIS-Indikatoren, 70 % deckend
    assert grey >> 24 == 0xB4
    assert QColor.fromRgba(grey).lightness() > 200
    red = QColor.fromRgba(lighter_rgba(0xB49F0000))
    assert red.red() > 200 and red.green() < red.red() and red.lightness() > 150   # bleibt rot, heller
    assert lighter_rgba(0xFFE6E9ED) == 0xFFE6E9ED   # Helles bleibt
    assert lighter_rgba(0x00000000) == 0x00000000


def test_indicator_tint_follows_qgis_and_restores_exactly(fake_iface, indicator_layer):
    from qgis_ribbon.ui.layer_tree_indicators import IndicatorTint

    fake_iface.mainWindow().show()     # nachgezogen wird beim Zeichnen der sichtbaren Liste
    view = fake_iface.layerTreeView()
    view.show()
    settle()
    node, ind = add_indicator(view, indicator_layer)
    original = ind.icon()
    tint = IndicatorTint(view)
    tint.install()
    try:
        assert ind.icon().cacheKey() != original.cacheKey()
        assert icon_lightness(ind.icon()) > icon_lightness(original) + 80
        # QGIS setzt das Icon neu (Indikator aktualisiert) und legt neue Indikatoren an
        ind.setIcon(original)
        _node, second = add_indicator(view, indicator_layer, "/mIndicatorMemory.svg")
        second_original = second.icon()
        settle()
        assert icon_lightness(ind.icon()) > icon_lightness(original) + 80
        assert second.icon().cacheKey() != second_original.cacheKey()
    finally:
        tint.restore()
    assert ind.icon().cacheKey() == original.cacheKey()
    assert second.icon().cacheKey() == second_original.cacheKey()
    # Abgeschaltet: neue Icons bleiben, wie QGIS sie setzt
    ind.setIcon(QgsApplication.getThemeIcon("/mIndicatorNotes.svg"))
    settle()
    assert ind.icon().cacheKey() == QgsApplication.getThemeIcon("/mIndicatorNotes.svg").cacheKey()
    for i in (ind, second):
        view.removeIndicator(node, i)


def test_whole_dark_tints_indicators_only_in_dark_and_unload_restores(fake_iface, settings, indicator_layer):
    view = fake_iface.layerTreeView()
    node, ind = add_indicator(view, indicator_layer)
    original = ind.icon().cacheKey()
    p = RibbonPlugin(fake_iface, settings=settings)
    p.initGui()
    settle()
    try:
        p.themes.set("mode", "dunkel")
        settle()
        assert ind.icon().cacheKey() == original          # ohne Kontur für ganz QGIS: unverändert
        p.themes.set("whole", True)
        settle()
        assert ind.icon().cacheKey() != original
        p.themes.set("mode", "hell")
        settle()
        assert ind.icon().cacheKey() == original          # heller Modus: unverändert
        p.themes.set("mode", "dunkel")
        p.themes.set("accent", "kobalt")
        settle()
        assert ind.icon().cacheKey() != original
        p.themes.set("whole", False)
        settle()
        assert ind.icon().cacheKey() == original
        p.themes.set("whole", True)
        settle()
    finally:
        p.unload()
        settle()
        theme._set_current(theme.themes().tokens("hell"), {"mode": "auto", "whole": False, "accent": ""})
    assert ind.icon().cacheKey() == original
    view.removeIndicator(node, ind)


def test_whole_dark_styles_push_buttons_light_mode_unchanged():
    from qgis_ribbon.ui.whole_theme import whole_qss

    assert "QPushButton" not in whole_qss(theme.themes().tokens("hell"))
    dark = whole_qss(theme.themes().tokens("dunkel"))
    assert "QPushButton {" in dark and "QFrame#mOperatorsGroupBox QPushButton" in dark


@pytest.mark.parametrize("style", ["Fusion", "windowsvista"])
def test_expression_operator_buttons_readable_in_dark(plugin, fake_iface, style):
    """Fläche aus dem Bild, Schrift aus der Palette des Knopfs.

    Die Schrift wird nicht im Bild gesucht: Unter Windows zeichnet die
    Plattform „offscreen“ keine Zeichen und kennt keine Schriften (jedes
    Zeichen 17 px breit); die Breite der Knöpfe wird dann nicht geprüft.
    „windowsvista“ ist der Stil von QGIS unter Windows (UI-Thema „default“),
    nur dort vorhanden.
    """
    from qgis.gui import QgsExpressionBuilderDialog
    from qgis.PyQt.QtGui import QPalette
    from qgis.PyQt.QtWidgets import QFrame, QPushButton, QStyleFactory

    from qgis_ribbon.ui.qt_compat import font_families

    if style not in QStyleFactory.keys():
        pytest.skip("Stil %s fehlt" % style)
    fonts = bool(font_families())
    old = QApplication.style().objectName()
    QApplication.setStyle(style)
    plugin.themes.set("mode", "dunkel")
    plugin.themes.set("whole", True)
    dlg = QgsExpressionBuilderDialog(None, "", fake_iface.mainWindow())
    dlg.resize(800, 600)
    dlg.show()
    settle()
    try:
        frame = dlg.findChild(QFrame, "mOperatorsGroupBox")
        buttons = frame.findChildren(QPushButton)
        assert len(buttons) >= 10
        surf = QColor(theme.current()["surf"][:7])
        for btn in buttons:
            if btn.text() == "'\\n'":
                continue    # auch ohne Kontur breiter als der Knopf
            # Platz für das Zeichen: Knopf breiter als Zeichen, Rand und Innenabstand
            if fonts:
                assert btn.width() >= btn.fontMetrics().horizontalAdvance(btn.text()) + 2 + 8, btn.text()
            img = btn.grab().toImage()
            corner = img.pixelColor(3, img.height() // 2)
            assert abs(corner.lightness() - surf.lightness()) < 12, btn.text()   # dunkle Fläche
            text = btn.palette().color(QPalette.ColorRole.ButtonText)
            assert text.lightness() - surf.lightness() > 120, btn.text()          # helle Schrift
        assert sum(b.width() for b in buttons) + 2 * (len(buttons) - 1) <= frame.width()
    finally:
        dlg.close()
        dlg.deleteLater()
        plugin.themes.set("whole", False)
        QApplication.setStyle(old)
        settle()
