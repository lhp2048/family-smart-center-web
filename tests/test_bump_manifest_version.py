from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from bump_manifest_version import stamp_html_version


def test_stamp_html_version_fills_footer(tmp_path: Path) -> None:
    html = tmp_path / "portal.html"
    html.write_text(
        '<p>Family Smart Center <span id="portalVersion" class="portal-version">v1.0</span></p>\n'
        '<link rel="stylesheet" href="/css/portal.css" />\n'
        '<script src="/js/portal.js"></script>\n',
        encoding="utf-8",
    )
    assert stamp_html_version(tmp_path, "26.830.1716") == 1
    text = html.read_text(encoding="utf-8")
    assert ">v26.830.1716</span>" in text
    assert 'href="/css/portal.css?v=26.830.1716"' in text
    assert 'src="/js/portal.js?v=26.830.1716"' in text
