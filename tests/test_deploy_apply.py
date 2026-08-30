from __future__ import annotations

from server.deploy.service import post_extract_service_plan


def test_windows_upgrade_must_restart() -> None:
    assert post_extract_service_plan("windows", self_upgrade=False, action="upgrade") == "restart"


def test_windows_install_must_install() -> None:
    assert post_extract_service_plan("windows", self_upgrade=False, action="install") == "install"


def test_unix_still_installs_then_restarts() -> None:
    assert post_extract_service_plan("linux", self_upgrade=False, action="upgrade") == "install_then_restart"
    assert post_extract_service_plan("darwin", self_upgrade=False, action="install") == "install_then_restart"


def test_self_upgrade_is_scheduled() -> None:
    assert post_extract_service_plan("windows", self_upgrade=True, action="upgrade") == "schedule"
