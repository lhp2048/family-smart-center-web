from server.deploy.service import post_extract_service_plan


def test_install_only_install() -> None:
    assert post_extract_service_plan("linux", self_upgrade=False, action="install") == "install"
    assert post_extract_service_plan("windows", self_upgrade=False, action="install") == "install"


def test_upgrade_install_then_restart() -> None:
    assert post_extract_service_plan("linux", self_upgrade=False, action="upgrade") == "install_then_restart"
    assert post_extract_service_plan("windows", self_upgrade=False, action="upgrade") == "install_then_restart"


def test_self_upgrade_schedules() -> None:
    assert post_extract_service_plan("darwin", self_upgrade=True, action="upgrade") == "schedule"
