"""Absturzprotokoll im Profil (crash_log): Datei während der Sitzung, weg beim sauberen Ende, gemeldet beim Start."""
import faulthandler
import os

import pytest

from qgis_ribbon.qgis_integration import crash_log


@pytest.fixture(autouse=True)
def clean():
    was_enabled = faulthandler.is_enabled()
    crash_log.stop()
    if was_enabled:
        faulthandler.disable()      # pytest schaltet faulthandler selbst ein; der Test braucht es aus
    yield
    crash_log.stop()
    if was_enabled and not faulthandler.is_enabled():
        faulthandler.enable()


def test_file_exists_while_running_and_is_deleted_on_clean_stop(tmp_path):
    assert crash_log.start(str(tmp_path)) is None
    assert crash_log.active() and faulthandler.is_enabled()
    assert (tmp_path / crash_log.NAME).exists()
    crash_log.stop()
    assert not (tmp_path / crash_log.NAME).exists()
    assert not crash_log.active() and not faulthandler.is_enabled()


def test_leftover_with_content_is_reported_and_kept_as_previous(tmp_path):
    (tmp_path / crash_log.NAME).write_text("Fatal Python error\n", encoding="utf-8")
    previous = crash_log.start(str(tmp_path))
    assert previous == str(tmp_path / crash_log.PREVIOUS)
    assert (tmp_path / crash_log.PREVIOUS).read_text(encoding="utf-8") == "Fatal Python error\n"
    assert (tmp_path / crash_log.NAME).exists()


def test_empty_leftover_is_not_a_crash(tmp_path):
    (tmp_path / crash_log.NAME).write_text("", encoding="utf-8")
    assert crash_log.start(str(tmp_path)) is None
    assert not (tmp_path / crash_log.PREVIOUS).exists()


def test_foreign_faulthandler_is_left_alone(tmp_path):
    faulthandler.enable()
    try:
        assert crash_log.start(str(tmp_path)) is None
        assert not crash_log.active() and not (tmp_path / crash_log.NAME).exists()
        crash_log.stop()
        assert faulthandler.is_enabled()
    finally:
        faulthandler.disable()


def test_unwritable_directory_is_no_reason_to_fail(tmp_path):
    blocker = tmp_path / "datei"
    blocker.write_text("x", encoding="utf-8")
    assert crash_log.start(os.path.join(str(blocker), "unterordner")) is None
    assert not crash_log.active()
