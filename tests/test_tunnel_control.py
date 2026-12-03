import plistlib
from pathlib import Path

from server.deploy.tunnel_control import (
    TunnelControl,
    TunnelRequestError,
    TunnelSettings,
    default_runner,
    load_tunnel_settings,
)

CONFIG = """tunnel: family-tunnel
credentials-file: /tmp/cred.json

ingress:
  - hostname: app.mx1024.com
    service: http://localhost:18024
  - service: http_status:404
"""


def _settings(tmp_path: Path) -> TunnelSettings:
    config = tmp_path / "config-family.yml"
    config.write_text(CONFIG, encoding="utf-8")
    plist = tmp_path / "com.cloudflare.cloudflared.plist"
    plist.write_text("<plist/>", encoding="utf-8")
    return TunnelSettings(
        config_path=config,
        tunnel_name="family-tunnel",
        binary="cloudflared",
        label="com.cloudflare.cloudflared",
        plist=plist,
    )


def _control(tmp_path: Path, commands: list[list[str]], responses: dict[str, tuple[int, str]] | None = None):
    settings = _settings(tmp_path)
    scripted = responses or {}

    def runner(args: list[str]) -> tuple[int, str]:
        commands.append(args)
        key = args[0]
        if key == "launchctl":
            key = args[1]
        return scripted.get(key, (0, ""))

    records = [
        {
            "productId": "family_photos",
            "title": "相册",
            "port": 18031,
            "running": True,
        }
    ]
    return TunnelControl(
        tmp_path,
        settings,
        runner=runner,
        records_loader=lambda: records,
        platform="darwin",
    )


def test_existing_config_matches_service_by_port(tmp_path: Path) -> None:
    settings = _settings(tmp_path)
    settings.config_path.write_text(
        """tunnel: family-tunnel
credentials-file: /tmp/cred.json

ingress:
  # 相册
  # - hostname: photo.mx1024.com
  #   service: http://localhost:18031
  - hostname: app.mx1024.com
    service: http://localhost:18024
  - service: http_status:404
""",
        encoding="utf-8",
    )
    control = TunnelControl(
        tmp_path,
        settings,
        runner=lambda args: (0, ""),
        records_loader=lambda: [
            {"productId": "family_photos", "title": "相册", "port": 18031, "running": True}
        ],
        platform="darwin",
    )
    service = control.list_services()["data"]["services"][0]
    assert service["hostname"] == "photo.mx1024.com"
    assert service["published"] is False


def test_enable_writes_rule_binds_dns_and_reloads(tmp_path: Path) -> None:
    commands: list[list[str]] = []
    control = _control(tmp_path, commands)
    result = control.enable("family_photos", "photo.mx1024.com")
    text = control.settings.config_path.read_text(encoding="utf-8")
    assert "- hostname: photo.mx1024.com" in text
    assert text.index("photo.mx1024.com") < text.index("http_status:404")
    assert ["cloudflared", "tunnel", "route", "dns", "family-tunnel", "photo.mx1024.com"] in commands
    assert ["launchctl", "bootout", f"gui/{__import__('os').getuid()}/com.cloudflare.cloudflared"] in commands
    assert any(args[:2] == ["launchctl", "bootstrap"] for args in commands)
    service = result["data"]["services"][0]
    assert service["published"] is True
    assert service["publicUrl"] == "https://photo.mx1024.com/"


def test_disable_comments_rule_without_dns(tmp_path: Path) -> None:
    commands: list[list[str]] = []
    control = _control(tmp_path, commands)
    control.enable("family_photos", "photo.mx1024.com")
    commands.clear()
    control.disable("family_photos")
    text = control.settings.config_path.read_text(encoding="utf-8")
    assert "  # - hostname: photo.mx1024.com\n" in text
    assert not any(args[:3] == ["cloudflared", "tunnel", "route"] for args in commands)
    assert any(args[:2] == ["launchctl", "bootout"] for args in commands)


def test_dns_failure_keeps_ingress_and_warns(tmp_path: Path) -> None:
    commands: list[list[str]] = []
    control = _control(tmp_path, commands, {"cloudflared": (1, "record create failed")})
    result = control.enable("family_photos", "photo.mx1024.com")
    assert result["dnsWarning"] == "record create failed"
    assert "photo.mx1024.com" in control.settings.config_path.read_text(encoding="utf-8")


def test_already_configured_is_success(tmp_path: Path) -> None:
    commands: list[list[str]] = []
    control = _control(tmp_path, commands, {"cloudflared": (1, "already configured")})
    result = control.enable("family_photos", "photo.mx1024.com")
    assert "dnsWarning" not in result


def _plist(path: Path, config: Path, tunnel_name: str, label: str = "com.cloudflare.cloudflared") -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("wb") as handle:
        plistlib.dump(
            {
                "Label": label,
                "ProgramArguments": [
                    "/usr/local/bin/cloudflared",
                    "--config",
                    str(config),
                    "tunnel",
                    "run",
                    tunnel_name,
                ],
            },
            handle,
        )


def _yml(path: Path, tunnel_name: str, service: str = "http_status:404") -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if service.startswith("ssh://") or service.startswith("http://"):
        body = f"""tunnel: {tunnel_name}
ingress:
  - hostname: example.mx1024.com
    service: {service}
  - service: http_status:404
"""
    else:
        body = f"""tunnel: {tunnel_name}
ingress:
  - service: {service}
"""
    path.write_text(body, encoding="utf-8")


def test_discovers_the_running_cloudflared_config(tmp_path: Path) -> None:
    home = tmp_path / "home"
    live = home / ".cloudflared" / "config.yml"
    other = home / ".cloudflared" / "config-family.yml"
    _yml(live, "live-tunnel", "http://localhost:18024")
    _yml(other, "family-tunnel", "http://localhost:18025")
    plist = home / "Library" / "LaunchAgents" / "com.cloudflare.cloudflared.plist"
    _plist(plist, other, "family-tunnel")

    def runner(args: list[str]) -> tuple[int, str]:
        if args[0] == "ps":
            return 0, f"/usr/local/bin/cloudflared --config {live} tunnel run live-tunnel\n"
        return 0, ""

    settings = load_tunnel_settings(env={}, runner=runner, home=home, launch_agents=plist.parent)
    assert settings.config_path == live
    assert settings.tunnel_name == "live-tunnel"
    assert settings.binary == "/usr/local/bin/cloudflared"
    assert settings.plist == plist


def test_uses_launch_agent_when_cloudflared_is_not_running(tmp_path: Path) -> None:
    home = tmp_path / "home"
    default = home / ".cloudflared" / "config.yml"
    agent = home / ".cloudflared" / "config-family.yml"
    _yml(default, "default-tunnel")
    _yml(agent, "from-file", "http://localhost:18024")
    plist = home / "Library" / "LaunchAgents" / "com.cloudflare.cloudflared.plist"
    _plist(plist, agent, "from-plist")

    settings = load_tunnel_settings(
        env={},
        runner=lambda args: (0, ""),
        home=home,
        launch_agents=plist.parent,
    )
    assert settings.config_path == agent
    assert settings.tunnel_name == "from-file"


def test_skips_ssh_cloudflared_config(tmp_path: Path) -> None:
    home = tmp_path / "home"
    ssh_config = home / ".cloudflared" / "config-ssh.yml"
    http_config = home / ".cloudflared" / "config.yml"
    _yml(ssh_config, "macmini-ssh", "ssh://localhost:22")
    _yml(http_config, "web-tunnel", "http://localhost:18024")

    def runner(args: list[str]) -> tuple[int, str]:
        if args[0] == "ps":
            return (
                0,
                "\n".join(
                    [
                        f"/usr/local/bin/cloudflared --config {ssh_config} tunnel run macmini-ssh",
                        f"/usr/local/bin/cloudflared --config {http_config} tunnel run web-tunnel",
                    ]
                ),
            )
        return 0, ""

    settings = load_tunnel_settings(
        env={},
        runner=runner,
        home=home,
        launch_agents=home / "Library" / "LaunchAgents",
    )
    assert settings.config_path == http_config
    assert settings.tunnel_name == "web-tunnel"


def test_env_config_overrides_discovery(tmp_path: Path) -> None:
    chosen = tmp_path / "forced.yml"
    _yml(chosen, "forced-tunnel", "http://localhost:18024")
    settings = load_tunnel_settings(
        env={"CLOUDFLARED_CONFIG": str(chosen)},
        runner=lambda args: (0, f"cloudflared --config {tmp_path / 'other.yml'} tunnel run other\n"),
        home=tmp_path / "home",
        launch_agents=tmp_path / "agents",
    )
    assert settings.config_path == chosen
    assert settings.tunnel_name == "forced-tunnel"


def _local_control(tmp_path: Path, commands: list[list[str]] | None = None):
    cloud = tmp_path / ".cloudflared"
    agents = tmp_path / "Library" / "LaunchAgents"
    first = cloud / "config-family.yml"
    second = cloud / "config-api.yml"
    _yml(first, "family-tunnel", "http://localhost:18024")
    _yml(second, "family-tunnel", "http://localhost:18020")
    _yml(cloud / "config-ssh.yml", "macmini-ssh", "ssh://localhost:22")
    first_plist = agents / "com.cloudflare.cloudflared.plist"
    second_plist = agents / "com.cloudflare.cloudflared.api.plist"
    _plist(first_plist, first, "family-tunnel")
    _plist(second_plist, second, "api-tunnel", label="com.cloudflare.cloudflared.api")
    recorded = commands if commands is not None else []

    def runner(args: list[str]) -> tuple[int, str]:
        recorded.append(args)
        if args and args[0] == "ps":
            return 0, f"/usr/local/bin/cloudflared --config {first} tunnel run family-tunnel\n"
        if args[:3] == ["cloudflared", "tunnel", "create"]:
            return 0, f"Tunnel credentials written to {cloud / 'photos.json'}. Created tunnel photos with id 11111111-1111-1111-1111-111111111111"
        return 0, ""

    settings = TunnelSettings(
        config_path=first,
        tunnel_name="family-tunnel",
        binary="cloudflared",
        label="com.cloudflare.cloudflared",
        plist=first_plist,
        cloud_dir=cloud,
        launch_agents=agents,
    )
    control = TunnelControl(
        tmp_path,
        settings,
        runner=runner,
        records_loader=lambda: [
            {"productId": "family_photos", "title": "相册", "port": 18031, "running": True}
        ],
        platform="darwin",
    )
    return control, first, second, second_plist


def test_broken_plist_still_lists_configs(tmp_path: Path) -> None:
    cloud = tmp_path / ".cloudflared"
    agents = tmp_path / "Library" / "LaunchAgents"
    config = cloud / "config-family.yml"
    _yml(config, "family-tunnel", "http://localhost:18024")
    agents.mkdir(parents=True)
    broken = "<?xml version=\"1.0\" encoding=\"UTF-8\"?>\n" + (" " * 100) + "<plist>\n"
    (agents / "com.cloudflare.cloudflared.plist").write_text(broken, encoding="utf-8")
    settings = load_tunnel_settings(
        env={},
        runner=lambda args: (0, ""),
        home=tmp_path,
        launch_agents=agents,
    )
    control = TunnelControl(
        tmp_path,
        settings,
        runner=lambda args: (0, ""),
        records_loader=lambda: [],
        platform="darwin",
    )
    tunnels = control.list_services()["data"]["tunnels"]
    assert [item["fileName"] for item in tunnels] == ["config-family.yml"]
    assert tunnels[0]["name"] == "family-tunnel"


def test_lists_each_http_config_and_skips_ssh(tmp_path: Path) -> None:
    control, first, second, _plist_path = _local_control(tmp_path)
    tunnels = control.list_services()["data"]["tunnels"]
    assert [item["fileName"] for item in tunnels] == ["config-family.yml", "config-api.yml"]
    assert tunnels[0]["configPath"] == str(first.resolve())
    assert tunnels[0]["running"] is True
    assert tunnels[1]["configPath"] == str(second.resolve())
    assert tunnels[1]["name"] == "family-tunnel"
    assert tunnels[1]["running"] is False


def test_enable_writes_only_the_selected_config(tmp_path: Path) -> None:
    commands: list[list[str]] = []
    control, first, second, second_plist = _local_control(tmp_path, commands)
    before = first.read_text(encoding="utf-8")
    control.for_config(str(second)).enable("family_photos", "photo.mx1024.com")
    assert "photo.mx1024.com" in second.read_text(encoding="utf-8")
    assert first.read_text(encoding="utf-8") == before
    bootstraps = [args for args in commands if args[:2] == ["launchctl", "bootstrap"]]
    assert bootstraps
    assert all(str(second_plist) in args[-1] for args in bootstraps)


def test_create_tunnel_adds_config_and_does_not_touch_the_running_one(tmp_path: Path) -> None:
    commands: list[list[str]] = []
    control, first, _second, _plist_path = _local_control(tmp_path, commands)
    before = first.read_text(encoding="utf-8")
    original_plist = (tmp_path / "Library" / "LaunchAgents" / "com.cloudflare.cloudflared.plist").read_bytes()
    commands.clear()
    result = control.create_tunnel("photos")
    created = tmp_path / ".cloudflared" / "config-photos.yml"
    text = created.read_text(encoding="utf-8")
    assert "tunnel: photos" in text
    assert "credentials-file:" in text
    assert "http_status:404" in text
    agent = tmp_path / "Library" / "LaunchAgents" / "com.cloudflare.cloudflared.photos.plist"
    assert agent.is_file()
    assert ["cloudflared", "tunnel", "create", "photos"] in commands
    assert ["launchctl", "bootstrap", f"gui/{__import__('os').getuid()}", str(agent)] in commands
    assert not any(args[:2] == ["launchctl", "bootout"] for args in commands)
    assert first.read_text(encoding="utf-8") == before
    assert (tmp_path / "Library" / "LaunchAgents" / "com.cloudflare.cloudflared.plist").read_bytes() == original_plist
    assert result["data"]["configPath"] == str(created.resolve())


def test_rejects_config_outside_cloudflared_dir(tmp_path: Path) -> None:
    control, _first, _second, _plist_path = _local_control(tmp_path)
    outside = tmp_path / "outside.yml"
    _yml(outside, "other", "http://localhost:18024")
    try:
        control.for_config(str(outside))
    except TunnelRequestError as exc:
        assert exc.status_code == 400
        return
    raise AssertionError("expected 400")


def test_create_rejects_unsafe_name(tmp_path: Path) -> None:
    commands: list[list[str]] = []
    control, _first, _second, _plist_path = _local_control(tmp_path, commands)
    commands.clear()
    try:
        control.create_tunnel("../photos")
    except TunnelRequestError as exc:
        assert exc.status_code == 400
    else:
        raise AssertionError("expected 400")
    assert commands == []


def test_process_list_with_invalid_bytes_does_not_crash(monkeypatch) -> None:
    class Result:
        returncode = 0
        stdout = b"cloudflared --config /tmp/config-family.yml tunnel run \xff\n"
        stderr = b""

    monkeypatch.setattr(
        "server.deploy.tunnel_control.subprocess.run",
        lambda *args, **kwargs: Result(),
    )
    code, output = default_runner(["ps", "-ax", "-o", "command="])
    assert code == 0
    assert "config-family.yml" in output


def test_reload_rejected_off_mac(tmp_path: Path) -> None:
    control = _control(tmp_path, [])
    control.platform = "linux"
    try:
        control.reload_connector()
    except TunnelRequestError as exc:
        assert exc.status_code == 400
        return
    raise AssertionError("expected 400")
