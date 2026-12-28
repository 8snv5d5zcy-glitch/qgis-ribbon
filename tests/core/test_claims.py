"""Ansprüche auf Funktionen (kit/claims.py): Vorrang, Wartende, Freigabe."""
import pytest

from qgis_ribbon.kit import claims


@pytest.fixture(autouse=True)
def clean():
    claims.release_all("gesamt")
    claims.release_all("einzel")
    claims.release_all("einzel2")
    yield
    assert claims.is_empty()


def test_single_claim_and_release():
    assert claims.claim("map_tabs", "einzel", claims.EINZEL)
    assert claims.holder("map_tabs") == "einzel"
    claims.release("map_tabs", "einzel")
    assert claims.holder("map_tabs") is None


def test_overall_plugin_wins_and_revokes_single():
    events = []
    assert claims.claim("map_tabs", "einzel", claims.EINZEL, lambda: events.append("revoked"),
                        lambda: events.append("available"))
    assert claims.claim("map_tabs", "gesamt", claims.GESAMT)
    assert events == ["revoked"]
    assert claims.holder("map_tabs") == "gesamt"
    claims.release("map_tabs", "gesamt")          # Gesamtplugin geht: Einzel-Plugin darf wieder
    assert events == ["revoked", "available"]
    assert claims.claim("map_tabs", "einzel", claims.EINZEL)
    claims.release_all("einzel")


def test_single_waits_when_overall_holds():
    events = []
    assert claims.claim("map_tabs", "gesamt", claims.GESAMT)
    assert not claims.claim("map_tabs", "einzel", claims.EINZEL, None, lambda: events.append("available"))
    assert claims.holder("map_tabs") == "gesamt"
    claims.release_all("gesamt")
    assert events == ["available"]
    claims.release_all("einzel")


def test_unload_of_waiting_plugin_leaves_nothing():
    claims.claim("georef", "gesamt", claims.GESAMT)
    claims.claim("georef", "einzel", claims.EINZEL, None, lambda: None)
    claims.release_all("einzel")
    claims.release_all("gesamt")


def test_features_are_independent():
    assert claims.claim("map_tabs", "einzel", claims.EINZEL)
    assert claims.claim("layout_tabs", "einzel2", claims.EINZEL)
    claims.release_all("einzel")
    claims.release_all("einzel2")


def test_failing_callback_does_not_stop_the_claim(capsys):
    def boom():
        raise ValueError("x")
    claims.claim("map_tabs", "einzel", claims.EINZEL, boom)
    assert claims.claim("map_tabs", "gesamt", claims.GESAMT)
    claims.release_all("gesamt")
    claims.release_all("einzel")
