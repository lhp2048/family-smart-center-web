from server.deploy.manifest import resolve_action


def test_no_record_means_install() -> None:
    result = resolve_action(None)
    assert result["action"] == "install"
    assert result["actionLabel"] == "安装"


def test_record_means_upgrade() -> None:
    result = resolve_action({"id": "x", "version": "1.0.0"})
    assert result["action"] == "upgrade"
    assert result["actionLabel"] == "更新"
