"""ProxyAction nach Neuaufbau des Ribbons: späte Aufrufe von sync() werfen keinen RuntimeError."""
from qgis.PyQt import sip

from qgis_ribbon.ui.controls.buttons import ProxyAction

from test_anpassung import config, plugin, settle  # noqa: F401 (Fixtures; plugin braucht config)


def test_sync_on_deleted_proxy_is_harmless(plugin):  # noqa: F811
    plugin.widget.select_tab("karte")
    settle()
    acts = [a for a in plugin.widget.findChildren(ProxyAction)]
    assert acts, "no ProxyAction in ribbon"
    act = acts[0]
    sip.delete(act)
    assert sip.isdeleted(act)
    act.sync()  # früher: RuntimeError "wrapped C/C++ object of type ProxyAction has been deleted"
