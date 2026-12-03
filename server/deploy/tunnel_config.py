from __future__ import annotations

import re
from dataclasses import dataclass

_HOST_RE = re.compile(
    r"^(?P<indent>[ \t]*)(?P<mark>#\s*)?- hostname:[ \t]*(?P<host>\S+)[ \t]*$"
)
_SERVICE_RE = re.compile(
    r"^(?P<indent>[ \t]*)(?P<mark>#\s*)?service:[ \t]*(?P<service>\S+)[ \t]*$"
)
_CATCH_RE = re.compile(r"^[ \t]*(?:#\s*)?- service:[ \t]*http_status:404[ \t]*$")
_FQDN_RE = re.compile(
    r"^(?=.{1,253}$)(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,}$"
)


class HostnameError(ValueError):
    pass


@dataclass(frozen=True)
class IngressRule:
    hostname: str
    service: str
    enabled: bool


def read_tunnel_name(text: str) -> str:
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if stripped.startswith("tunnel:"):
            return stripped.split(":", 1)[1].strip().strip("'\"")
    return ""


def validate_hostname(hostname: str) -> str:
    host = str(hostname or "").strip().lower().rstrip(".")
    if not host or "://" in host or "/" in host or ":" in host or " " in host:
        raise HostnameError("主机名必须是域名，不能带协议、端口或路径")
    if not _FQDN_RE.match(host):
        raise HostnameError("主机名必须是域名，不能带协议、端口或路径")
    return host


def service_url(port: int) -> str:
    return f"http://localhost:{int(port)}"


def rule_port(service: str) -> int | None:
    match = re.search(r"://(?:localhost|127\.0\.0\.1):(\d+)/*$", service.strip())
    if not match:
        return None
    return int(match.group(1))


def find_rule_by_port(text: str, port: int) -> IngressRule | None:
    for rule in parse_rules(text):
        if rule_port(rule.service) == int(port):
            return rule
    return None


def bind_port(text: str, port: int, hostname: str, *, enabled: bool) -> str:
    host = hostname.strip().lower()
    service = service_url(port)
    lines = text.splitlines()
    pair = _find_pair_by_port(lines, int(port))
    if pair is None:
        return upsert_rule(text, host, service, enabled=enabled)
    host_at, service_at = pair
    lines[host_at] = _render_host(host, enabled)
    lines[service_at] = _render_service(service, enabled)
    newline = "\r\n" if "\r\n" in text else "\n"
    return _join(lines, newline, True)


def find_rule(text: str, hostname: str) -> IngressRule | None:
    host = hostname.strip().lower()
    for rule in parse_rules(text):
        if rule.hostname == host:
            return rule
    return None


def parse_rules(text: str) -> list[IngressRule]:
    lines = text.splitlines()
    rules: list[IngressRule] = []
    index = 0
    while index < len(lines) - 1:
        host_match = _HOST_RE.match(lines[index])
        service_match = _SERVICE_RE.match(lines[index + 1])
        if host_match and service_match:
            commented = bool(host_match.group("mark") or service_match.group("mark"))
            rules.append(
                IngressRule(
                    hostname=host_match.group("host").strip().lower(),
                    service=service_match.group("service").strip(),
                    enabled=not commented,
                )
            )
            index += 2
            continue
        index += 1
    return rules


def comment_rule(text: str, hostname: str) -> str:
    return _rewrite(text, hostname.strip().lower(), service=None, enabled=False)


def upsert_rule(text: str, hostname: str, service: str, *, enabled: bool) -> str:
    return _rewrite(text, hostname.strip().lower(), service=service.strip(), enabled=enabled)


def _rewrite(text: str, hostname: str, service: str | None, *, enabled: bool) -> str:
    newline = "\r\n" if "\r\n" in text else "\n"
    lines = text.splitlines()
    pair = _find_pair(lines, hostname)
    if pair is None:
        if not enabled or service is None:
            return _join(lines, newline, text.endswith("\n") or text.endswith("\r\n") or text == "")
        block = [f"  - hostname: {hostname}", f"    service: {service}"]
        catch = _catch_index(lines)
        if catch is None:
            raise HostnameError("配置文件缺少最后的 http_status:404 规则")
        lines[catch:catch] = block
    else:
        host_at, service_at = pair
        current = _SERVICE_RE.match(lines[service_at])
        service_value = service or (current.group("service") if current else "")
        lines[host_at] = _render_host(hostname, enabled)
        lines[service_at] = _render_service(service_value, enabled)
    return _join(lines, newline, True)


def _find_pair_by_port(lines: list[str], port: int) -> tuple[int, int] | None:
    for index in range(len(lines) - 1):
        if not _HOST_RE.match(lines[index]):
            continue
        service_match = _SERVICE_RE.match(lines[index + 1])
        if service_match and rule_port(service_match.group("service")) == port:
            return index, index + 1
    return None


def _find_pair(lines: list[str], hostname: str) -> tuple[int, int] | None:
    for index in range(len(lines) - 1):
        host_match = _HOST_RE.match(lines[index])
        if not host_match or host_match.group("host").strip().lower() != hostname:
            continue
        if _SERVICE_RE.match(lines[index + 1]):
            return index, index + 1
    return None


def _catch_index(lines: list[str]) -> int | None:
    for index, line in enumerate(lines):
        if _CATCH_RE.match(line):
            return index
    return None


def _render_host(hostname: str, enabled: bool) -> str:
    line = f"  - hostname: {hostname}"
    return line if enabled else f"  # - hostname: {hostname}"


def _render_service(service: str, enabled: bool) -> str:
    line = f"    service: {service}"
    return line if enabled else f"  #   service: {service}"


def _join(lines: list[str], newline: str, trailing: bool) -> str:
    text = newline.join(lines)
    if trailing and not text.endswith(newline):
        text += newline
    return text

