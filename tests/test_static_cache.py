from pathlib import Path

from server.static_root import (
    STATIC_NO_CACHE,
    should_disable_cache,
    sync_extracted_static_into_public,
)


def test_html_css_js_and_index_disable_cache() -> None:
    assert should_disable_cache("/")
    assert should_disable_cache("/portal.html")
    assert should_disable_cache("/css/portal.css")
    assert should_disable_cache("/js/portal.js")
    assert STATIC_NO_CACHE == "no-cache, no-store, must-revalidate"


def test_other_assets_may_cache() -> None:
    assert not should_disable_cache("/favicon.ico")
    assert not should_disable_cache("/api/v1/portal/meta")


def test_sync_extracted_static_into_public(tmp_path: Path) -> None:
    (tmp_path / "portal.html").write_text("NEW_PORTAL", encoding="utf-8")
    (tmp_path / "js").mkdir()
    (tmp_path / "js" / "portal.js").write_text("NEW_JS", encoding="utf-8")
    public = tmp_path / "public"
    public.mkdir()
    (public / "index.html").write_text("OLD_INDEX", encoding="utf-8")
    (public / "portal.html").write_text("OLD_PORTAL", encoding="utf-8")
    (public / "js").mkdir()
    (public / "js" / "portal.js").write_text("OLD_JS", encoding="utf-8")

    assert sync_extracted_static_into_public(tmp_path) is True
    assert (public / "portal.html").read_text(encoding="utf-8") == "NEW_PORTAL"
    assert (public / "js" / "portal.js").read_text(encoding="utf-8") == "NEW_JS"


def test_sync_extracted_static_skips_when_no_public(tmp_path: Path) -> None:
    (tmp_path / "portal.html").write_text("NEW", encoding="utf-8")
    assert sync_extracted_static_into_public(tmp_path) is False
