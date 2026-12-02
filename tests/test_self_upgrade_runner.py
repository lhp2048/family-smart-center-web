from pathlib import Path

from server.deploy.service import build_unix_self_upgrade_script


def test_unix_self_upgrade_script_restarts_even_if_install_fails() -> None:
    script = Path("/tmp/portal/service.sh")
    runner = Path("/tmp/portal/data/.portal_self_upgrade_restart.sh")
    body = build_unix_self_upgrade_script(
        target=Path("/tmp/portal"),
        script=script,
        install_args=["install"],
        restart_args=["restart"],
        delay_sec=3,
        runner=runner,
    )
    assert "#!/bin/sh" in body
    assert "bash " not in body
    assert "sh '/tmp/portal/service.sh' 'install'" in body
    assert "sh '/tmp/portal/service.sh' 'restart'" in body
    assert "--force" not in body
    assert "--port" not in body
    assert "restart" in body
    assert "|| " in body
    install_idx = body.find("install")
    restart_idx = body.find("restart")
    assert 0 <= install_idx < restart_idx
