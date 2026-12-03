from server.deploy.tunnel_config import (
    HostnameError,
    comment_rule,
    find_rule,
    upsert_rule,
    validate_hostname,
)

SAMPLE = """tunnel: family-tunnel
credentials-file: /tmp/cred.json

ingress:
  # 门户
  - hostname: app.mx1024.com
    service: http://localhost:18024
  # 媒体
  - hostname: media.mx1024.com
    service: http://localhost:18026
  # 默认规则（必须放在最后）
  - service: http_status:404
"""


def test_validate_hostname_rejects_url_and_port() -> None:
    assert validate_hostname("Photo.mx1024.com") == "photo.mx1024.com"
    for bad in ("https://photo.mx1024.com", "photo.mx1024.com:443", "photo.mx1024.com/a", "localhost", ""):
        try:
            validate_hostname(bad)
        except HostnameError:
            continue
        raise AssertionError(bad)


def test_comment_and_restore_one_rule() -> None:
    commented = comment_rule(SAMPLE, "media.mx1024.com")
    assert "  # - hostname: media.mx1024.com\n" in commented
    assert "  #   service: http://localhost:18026\n" in commented
    assert "- hostname: app.mx1024.com" in commented
    assert find_rule(commented, "media.mx1024.com").enabled is False
    assert find_rule(commented, "app.mx1024.com").enabled is True

    restored = upsert_rule(commented, "media.mx1024.com", "http://localhost:18026", enabled=True)
    assert "\n  - hostname: media.mx1024.com\n    service: http://localhost:18026\n" in restored
    assert find_rule(restored, "app.mx1024.com").service == "http://localhost:18024"


def test_insert_before_catch_all() -> None:
    updated = upsert_rule(SAMPLE, "photo.mx1024.com", "http://localhost:18031", enabled=True)
    photo = updated.index("- hostname: photo.mx1024.com")
    catch = updated.index("- service: http_status:404")
    media = updated.index("- hostname: media.mx1024.com")
    assert media < photo < catch
    assert find_rule(updated, "app.mx1024.com").enabled is True
