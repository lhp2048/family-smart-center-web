from __future__ import annotations

import os
import plistlib
import re
import shlex
import shutil
import subprocess
import sys
from xml.parsers.expat import ExpatError
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Mapping

from server.deploy.records import list_installed
from server.deploy.tunnel_config import (
    HostnameError,
    bind_port,
    find_rule_by_port,
    parse_rules,
    read_tunnel_name,
    rule_port,
    validate_hostname,
)

Runner = Callable[[list[str]], tuple[int, str]]
_TUNNEL_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,62}$")


class TunnelRequestError(Exception):
    def __init__(self, status_code: int, detail: str) -> None:
        super().__init__(detail)
        self.status_code = status_code
        self.detail = detail


@dataclass(frozen=True)
class TunnelSettings:
    config_path: Path
    tunnel_name: str
    binary: str
    label: str
    plist: Path
    cloud_dir: Path | None = None
    launch_agents: Path | None = None


def load_tunnel_settings(
    env: Mapping[str, str] | None = None,
    runner: Runner | None = None,
    home: Path | None = None,
    launch_agents: Path | None = None,
) -> TunnelSettings:
    source = os.environ if env is None else env
    home_dir = home or Path.home()
    agents = launch_agents or (home_dir / "Library" / "LaunchAgents")
    run = runner or default_runner

    def optional(name: str) -> str:
        raw = source.get(name)
        if raw is None or not str(raw).strip():
            return ""
        return str(raw).strip()

    plist_path = Path(
        optional("CLOUDFLARED_PLIST") or (agents / "com.cloudflare.cloudflared.plist")
    ).expanduser()
    plist = _read_plist(plist_path)
    plist_args = [str(item) for item in (plist.get("ProgramArguments") or [])]
    label = optional("CLOUDFLARED_LABEL") or str(plist.get("Label") or "com.cloudflare.cloudflared")

    explicit_config = optional("CLOUDFLARED_CONFIG")
    if explicit_config:
        config_path = Path(explicit_config).expanduser()
    else:
        config_path = _discover_config(run, home_dir, plist_args)

    file_name = ""
    if config_path.is_file():
        try:
            file_name = read_tunnel_name(config_path.read_text(encoding="utf-8"))
        except OSError:
            file_name = ""
    tunnel_name = file_name or optional("CLOUDFLARED_TUNNEL_NAME") or _tunnel_run_name(plist_args)

    binary = optional("CLOUDFLARED_BIN") or _binary_from_args(plist_args) or _which_cloudflared()
    return TunnelSettings(
        config_path=config_path,
        tunnel_name=tunnel_name,
        binary=binary,
        label=label,
        plist=plist_path,
        cloud_dir=(home_dir / ".cloudflared"),
        launch_agents=agents,
    )


def _discover_config(runner: Runner, home: Path, plist_args: list[str]) -> Path:
    running = _first_http_config(_configs_from_ps(runner, home))
    if running is not None:
        return running
    from_plist = _flag_value(plist_args, "--config")
    if from_plist:
        plist_config = Path(from_plist).expanduser()
        if not _ssh_only(plist_config):
            return plist_config
    default = home / ".cloudflared" / "config.yml"
    if default.is_file() and not _ssh_only(default):
        return default
    cloud_dir = home / ".cloudflared"
    if cloud_dir.is_dir():
        candidates = [
            path
            for pattern in ("*.yml", "*.yaml")
            for path in sorted(cloud_dir.glob(pattern))
            if not _ssh_only(path)
        ]
        if len(candidates) == 1:
            return candidates[0]
    return default


def _configs_from_ps(runner: Runner, home: Path) -> list[Path]:
    code, output = runner(["ps", "-ax", "-o", "command="])
    if code != 0:
        return []
    found: list[Path] = []
    for line in output.splitlines():
        if "cloudflared" not in line:
            continue
        try:
            args = shlex.split(line)
        except ValueError:
            continue
        raw = _flag_value(args, "--config")
        if raw:
            found.append(Path(raw).expanduser())
        elif "tunnel" in args and "run" in args:
            found.append(home / ".cloudflared" / "config.yml")
    return found


def _first_http_config(paths: list[Path]) -> Path | None:
    for path in paths:
        if not _ssh_only(path):
            return path
    return None


def _ssh_only(path: Path) -> bool:
    if not path.is_file():
        return "ssh" in path.name.lower()
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return "ssh" in path.name.lower()
    rules = parse_rules(text)
    if any(rule.service.startswith(("http://", "https://", "http_status:")) for rule in rules):
        return False
    if any(rule.service.startswith("ssh://") for rule in rules):
        return True
    return "ssh" in path.name.lower()


def _read_plist(path: Path) -> dict[str, Any]:
    if not path.is_file():
        return {}
    try:
        with path.open("rb") as handle:
            data = plistlib.load(handle)
    except (OSError, plistlib.InvalidFileException, ValueError, SyntaxError, ExpatError):
        return {}
    return data if isinstance(data, dict) else {}


def _flag_value(args: list[str], flag: str) -> str:
    for index, arg in enumerate(args):
        if arg == flag and index + 1 < len(args):
            return args[index + 1]
        prefix = flag + "="
        if arg.startswith(prefix):
            return arg[len(prefix) :]
    return ""


def _tunnel_run_name(args: list[str]) -> str:
    for index, arg in enumerate(args):
        if arg == "run" and index + 1 < len(args) and not args[index + 1].startswith("-"):
            return args[index + 1]
    return ""


def _binary_from_args(args: list[str]) -> str:
    if args and Path(args[0]).name == "cloudflared":
        return args[0]
    return ""


def _parse_credentials(output: str) -> str:
    match = re.search(r"credentials written to\s+(\S+)", output, re.I)
    if not match:
        match = re.search(r"(/[^\s:]+\.json)", output)
    if not match:
        return ""
    token = match.group(1).strip().rstrip(".,)")
    if token.endswith(".json"):
        return token
    return ""


def _which_cloudflared() -> str:
    found = shutil.which("cloudflared")
    if found:
        return found
    for candidate in ("/opt/homebrew/bin/cloudflared", "/usr/local/bin/cloudflared"):
        if Path(candidate).is_file():
            return candidate
    return "cloudflared"


def default_runner(args: list[str]) -> tuple[int, str]:
    try:
        completed = subprocess.run(args, capture_output=True)
    except OSError as exc:
        return 1, str(exc)
    output = (completed.stdout or b"") + (completed.stderr or b"")
    return completed.returncode, output.decode("utf-8", errors="replace")


class TunnelControl:
    def __init__(
        self,
        root: Path,
        settings: TunnelSettings,
        runner: Runner | None = None,
        records_loader: Callable[[], list[dict[str, Any]]] | None = None,
        platform: str | None = None,
    ) -> None:
        self.root = root
        self.settings = settings
        self.runner = runner or default_runner
        self.platform = platform or sys.platform
        self._records_loader = records_loader or (
            lambda: list_installed(root, probe_runtime=True)
        )

    def list_services(self) -> dict[str, Any]:
        return {"ok": True, "data": self._payload()}

    def for_config(self, config: str) -> TunnelControl:
        path = self._authorized_config(config)
        plist_path, label = self._plist_for_config(path)
        name = ""
        try:
            name = read_tunnel_name(path.read_text(encoding="utf-8"))
        except OSError:
            name = ""
        agents = self._agents_dir()
        settings = TunnelSettings(
            config_path=path,
            tunnel_name=name,
            binary=self.settings.binary,
            label=label,
            plist=plist_path if label else agents / f"{path.stem}.plist",
            cloud_dir=self._cloud_dir(),
            launch_agents=agents,
        )
        return TunnelControl(
            self.root,
            settings,
            runner=self.runner,
            records_loader=self._records_loader,
            platform=self.platform,
        )

    def create_tunnel(self, name: str) -> dict[str, Any]:
        tunnel_name = str(name or "").strip()
        if not _TUNNEL_NAME_RE.match(tunnel_name):
            raise TunnelRequestError(400, "隧道名只能包含字母、数字、连字符和下划线")
        self._require_darwin()
        cloud = self._cloud_dir()
        cloud.mkdir(parents=True, exist_ok=True)
        config_path = cloud / f"config-{tunnel_name}.yml"
        if config_path.exists():
            raise TunnelRequestError(400, "同名配置文件已存在")
        if any(item["name"] == tunnel_name for item in self._scan_configs()):
            raise TunnelRequestError(400, "同名隧道配置已存在")
        label = f"com.cloudflare.cloudflared.{tunnel_name}"
        plist_path = self._agents_dir() / f"{label}.plist"
        if plist_path.exists():
            raise TunnelRequestError(400, "同名启动项已存在")
        code, output = self.runner([self.settings.binary, "tunnel", "create", tunnel_name])
        if code != 0:
            raise TunnelRequestError(400, output.strip() or "创建隧道失败")
        credentials = _parse_credentials(output)
        if not credentials:
            raise TunnelRequestError(502, output.strip() or "没有解析到隧道凭证路径")
        config_path.write_text(
            (
                f"tunnel: {tunnel_name}\n"
                f"credentials-file: {credentials}\n"
                "\n"
                "ingress:\n"
                "  - service: http_status:404\n"
            ),
            encoding="utf-8",
        )
        self._write_agent_plist(plist_path, label, config_path, tunnel_name)
        uid = os.getuid()
        boot_code, boot_out = self.runner(["launchctl", "bootstrap", f"gui/{uid}", str(plist_path)])
        payload = self.for_config(str(config_path)).list_services()
        if boot_code != 0:
            payload["startWarning"] = boot_out.strip() or "launchctl bootstrap 失败"
        return payload

    def status(self) -> dict[str, Any]:
        return {
            "ok": True,
            "data": {
                "tunnelName": self._active_tunnel_name(),
                "configPath": str(self.settings.config_path),
                "connectorRunning": self.connector_running(),
            },
        }

    def set_hostname(self, product_id: str, hostname: str) -> dict[str, Any]:
        host = self._hostname(hostname)
        record = self._require_record(product_id)
        port = self._port(record)
        text = self._read_config()
        self._reject_duplicate(text, port, host)
        current = find_rule_by_port(text, port)
        enabled = bool(current and current.enabled)
        self._write_config(bind_port(text, port, host, enabled=enabled))
        if enabled and (not current or current.hostname != host):
            self.reload_connector()
        return self.list_services()

    def enable(self, product_id: str, hostname: str | None = None) -> dict[str, Any]:
        record = self._require_record(product_id)
        port = self._port(record)
        text = self._read_config()
        current = find_rule_by_port(text, port)
        raw_host = hostname if hostname else (current.hostname if current else "")
        if not str(raw_host).strip():
            raise TunnelRequestError(400, "打开时没有主机名")
        host = self._hostname(raw_host)
        self._reject_duplicate(text, port, host)
        self._write_config(bind_port(text, port, host, enabled=True))
        dns_warning = self._route_dns(host)
        self.reload_connector()
        payload = self.list_services()
        if dns_warning:
            payload["dnsWarning"] = dns_warning
        return payload

    def disable(self, product_id: str) -> dict[str, Any]:
        record = self._require_record(product_id)
        port = self._port(record)
        text = self._read_config()
        current = find_rule_by_port(text, port)
        if current is None:
            raise TunnelRequestError(400, "打开时没有主机名")
        if current.enabled:
            self._write_config(bind_port(text, port, current.hostname, enabled=False))
            self.reload_connector()
        return self.list_services()

    def reload_connector(self) -> dict[str, Any]:
        self._require_darwin()
        self._require_plist()
        uid = os.getuid()
        target = f"gui/{uid}/{self.settings.label}"
        self.runner(["launchctl", "bootout", target])
        code, output = self.runner(["launchctl", "bootstrap", f"gui/{uid}", str(self.settings.plist)])
        if code != 0:
            raise TunnelRequestError(502, output.strip() or "launchctl bootstrap 失败")
        return self.status()

    def stop_connector(self) -> dict[str, Any]:
        self._require_darwin()
        uid = os.getuid()
        code, output = self.runner(["launchctl", "bootout", f"gui/{uid}/{self.settings.label}"])
        lowered = output.lower()
        missing = "not found" in lowered or "no such" in lowered or "could not find" in lowered
        if code != 0 and not missing:
            raise TunnelRequestError(502, output.strip() or "launchctl bootout 失败")
        return self.status()

    def start_connector(self) -> dict[str, Any]:
        self._require_darwin()
        self._require_plist()
        uid = os.getuid()
        code, output = self.runner(["launchctl", "bootstrap", f"gui/{uid}", str(self.settings.plist)])
        if code != 0:
            raise TunnelRequestError(502, output.strip() or "launchctl bootstrap 失败")
        return self.status()

    def connector_running(self) -> bool:
        code, output = self.runner(["ps", "-ax", "-o", "command="])
        if code != 0:
            return False
        needle = str(self.settings.config_path)
        return any("cloudflared" in line and needle in line for line in output.splitlines())

    def _payload(self) -> dict[str, Any]:
        by_port: dict[int, Any] = {}
        if self.settings.config_path.is_file():
            text = self.settings.config_path.read_text(encoding="utf-8")
            for rule in parse_rules(text):
                port = rule_port(rule.service)
                if port is not None and port not in by_port:
                    by_port[port] = rule
        services = []
        for record in self._records_loader():
            product_id = str(record.get("productId") or "")
            port = record.get("port")
            rule = by_port.get(int(port)) if port is not None else None
            hostname = rule.hostname if rule else ""
            published = bool(rule and rule.enabled)
            services.append(
                {
                    "productId": product_id,
                    "title": record.get("title") or product_id,
                    "port": port,
                    "running": record.get("running"),
                    "hostname": hostname,
                    "published": published,
                    "publicUrl": f"https://{hostname}/" if published and hostname else "",
                }
            )
        return {
            "tunnelName": self._active_tunnel_name(),
            "configPath": str(self.settings.config_path) if self.settings.config_path.is_file() else "",
            "connectorRunning": self.connector_running(),
            "tunnels": self._scan_configs(),
            "services": services,
        }

    def _cloud_dir(self) -> Path:
        if self.settings.cloud_dir is not None:
            return self.settings.cloud_dir
        return self.settings.config_path.parent

    def _agents_dir(self) -> Path:
        if self.settings.launch_agents is not None:
            return self.settings.launch_agents
        return self.settings.plist.parent

    def _scan_configs(self) -> list[dict[str, Any]]:
        cloud = self._cloud_dir()
        if not cloud.is_dir():
            return []
        running = self._running_config_paths()
        items: list[dict[str, Any]] = []
        paths = list(cloud.glob("*.yml")) + list(cloud.glob("*.yaml"))
        for path in sorted(paths, key=lambda item: item.name):
            if _ssh_only(path):
                continue
            try:
                text = path.read_text(encoding="utf-8")
                resolved = path.resolve()
            except (OSError, UnicodeError):
                continue
            _plist, label = self._plist_for_config(resolved)
            items.append(
                {
                    "name": read_tunnel_name(text),
                    "configPath": str(resolved),
                    "fileName": path.name,
                    "running": resolved in running or path in running,
                    "label": label,
                }
            )
        items.sort(key=lambda item: (not item["running"], item["name"], item["fileName"]))
        return items

    def _running_config_paths(self) -> set[Path]:
        found: set[Path] = set()
        for path in _configs_from_ps(self.runner, self._cloud_dir().parent):
            found.add(path)
            try:
                found.add(path.resolve())
            except OSError:
                continue
        return found

    def _authorized_config(self, raw: str) -> Path:
        path = Path(str(raw or "")).expanduser()
        try:
            resolved = path.resolve()
        except OSError as exc:
            raise TunnelRequestError(400, "只能选择本机 cloudflared 目录里的配置") from exc
        cloud = self._cloud_dir()
        try:
            cloud_resolved = cloud.resolve()
        except OSError as exc:
            raise TunnelRequestError(400, "只能选择本机 cloudflared 目录里的配置") from exc
        if not resolved.is_relative_to(cloud_resolved):
            raise TunnelRequestError(400, "只能选择本机 cloudflared 目录里的配置")
        if resolved.suffix.lower() not in {".yml", ".yaml"}:
            raise TunnelRequestError(400, "只能选择本机 cloudflared 目录里的配置")
        if not resolved.is_file():
            raise TunnelRequestError(500, f"找不到配置文件 {resolved}")
        if _ssh_only(resolved):
            raise TunnelRequestError(400, "不能选择 SSH 隧道")
        return resolved

    def _plist_for_config(self, config: Path) -> tuple[Path, str]:
        agents = self._agents_dir()
        if not agents.is_dir():
            return Path(), ""
        try:
            wanted = config.resolve()
        except OSError:
            wanted = config
        matches: list[tuple[Path, str]] = []
        for path in sorted(agents.glob("com.cloudflare.cloudflared*.plist")):
            data = _read_plist(path)
            args = [str(item) for item in (data.get("ProgramArguments") or [])]
            raw = _flag_value(args, "--config")
            if not raw:
                continue
            candidate = Path(raw).expanduser()
            try:
                candidate = candidate.resolve()
            except OSError:
                pass
            if candidate != wanted:
                continue
            matches.append((path, str(data.get("Label") or path.stem)))
        for path, label in matches:
            if label == "com.cloudflare.cloudflared":
                return path, label
        if matches:
            return matches[0]
        return Path(), ""

    def _write_agent_plist(self, path: Path, label: str, config_path: Path, tunnel_name: str) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        logs = path.parent.parent / "Logs"
        payload = {
            "Label": label,
            "ProgramArguments": [
                self.settings.binary,
                "--config",
                str(config_path),
                "tunnel",
                "run",
                tunnel_name,
            ],
            "RunAtLoad": True,
            "KeepAlive": True,
            "StandardOutPath": str(logs / f"{label}.out.log"),
            "StandardErrorPath": str(logs / f"{label}.err.log"),
        }
        with path.open("wb") as handle:
            plistlib.dump(payload, handle)

    def _require_record(self, product_id: str) -> dict[str, Any]:
        for record in self._records_loader():
            if record.get("productId") == product_id:
                return record
        raise TunnelRequestError(400, "产品未安装")

    def _port(self, record: dict[str, Any]) -> int:
        port = record.get("port")
        if port is None or str(port).strip() == "":
            raise TunnelRequestError(400, "服务没有端口")
        return int(port)

    def _hostname(self, hostname: str) -> str:
        try:
            return validate_hostname(hostname)
        except HostnameError as exc:
            raise TunnelRequestError(400, str(exc)) from exc

    def _reject_duplicate(self, text: str, port: int, hostname: str) -> None:
        for rule in parse_rules(text):
            if rule.hostname == hostname and rule_port(rule.service) not in (None, port):
                raise TunnelRequestError(400, "主机名已被其他服务使用")

    def _read_config(self) -> str:
        path = self.settings.config_path
        if not path.is_file():
            raise TunnelRequestError(500, f"找不到配置文件 {path}")
        return path.read_text(encoding="utf-8")

    def _write_config(self, text: str) -> None:
        self.settings.config_path.write_text(text, encoding="utf-8")

    def _require_plist(self) -> None:
        if not self.settings.plist.is_file():
            raise TunnelRequestError(500, f"找不到 plist {self.settings.plist}")

    def _require_darwin(self) -> None:
        if self.platform != "darwin":
            raise TunnelRequestError(400, "当前只支持在 Mac 上通过 launchd 管理隧道")

    def _active_tunnel_name(self) -> str:
        path = self.settings.config_path
        if path.is_file():
            try:
                name = read_tunnel_name(path.read_text(encoding="utf-8"))
            except OSError:
                name = ""
            if name:
                return name
        return self.settings.tunnel_name

    def _route_dns(self, hostname: str) -> str:
        tunnel_name = self._active_tunnel_name()
        if not tunnel_name:
            return "配置里没有 tunnel 名称"
        code, output = self.runner(
            [self.settings.binary, "tunnel", "route", "dns", tunnel_name, hostname]
        )
        if code == 0 or "already" in output.lower():
            return ""
        return output.strip() or "DNS 绑定失败"
