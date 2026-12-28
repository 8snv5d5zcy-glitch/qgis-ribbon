"""Dropdown „Digitalisiertechnik“: Einträge je QGIS-Version, Wahl geht an QGIS, Icon folgt der Technik."""
import pytest
from qgis.core import Qgis, QgsApplication
from qgis.PyQt.QtWidgets import QAction, QActionGroup, QToolButton

from qgis_ribbon.plugin import RibbonPlugin
from qgis_ribbon.ui.controls.buttons import ProxyAction

from test_erweiterungen import native
from test_plugin import settle

ALL = [("mActionDigitizeWithSegment", "/mActionDigitizeWithSegment.svg"),
       ("mActionDigitizeWithCurve", "/mActionDigitizeWithCurve.svg"),
       ("mActionStreamDigitize", "/mActionStreamingDigitize.svg"),
       ("mActionDigitizeShape", "/mActionDigitizeShape.svg"),
       ("mActionDigitizeWithBezier", "/mActionDigitizeWithBezier.svg"),
       ("mActionDigitizeWithNurbs", "/mActionDigitizeWithNurbs.svg")]
QGIS4 = Qgis.QGIS_VERSION_INT >= 40000


@pytest.fixture
def techniques(fake_iface):
    """Aktionen wie in QGIS: exklusive Gruppe, abhakbar, Segment angehakt (Bezier/NURBS nur in QGIS 4)."""
    mw = fake_iface.mainWindow()
    group = QActionGroup(mw)
    group.setExclusive(True)
    acts = {}
    for name, icon in ALL[:6 if QGIS4 else 4]:
        act = native(QAction(QgsApplication.getThemeIcon(icon), name, mw))
        act.setObjectName(name)
        act.setCheckable(True)
        group.addAction(act)
        mw.addAction(act)
        acts[name] = act
    acts["mActionDigitizeWithSegment"].setChecked(True)
    yield acts
    for act in acts.values():
        mw.removeAction(act)
        act.deleteLater()
    settle()


@pytest.fixture
def ribbon(fake_iface, settings, techniques):
    p = RibbonPlugin(fake_iface, settings=settings)
    p.initGui()
    settle()
    p.widget.select_tab("bearbeiten")
    settle()
    yield p
    p.unload()
    settle()


def technique_button(p):
    return next(b for b in p.widget.findChildren(QToolButton) if b.menu() is not None and any(
        isinstance(a, ProxyAction) and a.command.id == "digitalisieren_kurve" for a in b.menu().actions()))


def test_entries_per_version(ribbon):
    entries = [a.command.id for a in technique_button(ribbon).menu().actions() if isinstance(a, ProxyAction)]
    first = ["digitalisieren_segment", "digitalisieren_kurve", "digitalisieren_laufend", "digitalisieren_form"]
    assert entries == first + (["digitalisieren_bezier", "digitalisieren_nurbs"] if QGIS4 else [])


def test_choice_goes_to_qgis_and_icon_follows(ribbon, techniques):
    btn = technique_button(ribbon)
    proxies = {a.command.id: a for a in btn.menu().actions() if isinstance(a, ProxyAction)}

    def shows(cid):
        return btn.icon().cacheKey() == proxies[cid].icon().cacheKey()

    assert shows("digitalisieren_segment")
    proxies["digitalisieren_kurve"].trigger()               # Wahl im Ribbon
    settle()
    assert techniques["mActionDigitizeWithCurve"].isChecked()
    assert shows("digitalisieren_kurve")
    techniques["mActionStreamDigitize"].trigger()            # Wahl in QGIS (Leiste, Kürzel)
    settle()
    assert proxies["digitalisieren_laufend"].isChecked() and shows("digitalisieren_laufend")
