from __future__ import annotations

from pathlib import Path

import pytest


@pytest.fixture(autouse=True)
def mxonepeer_services_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Isolate global install records under the test tmp dir."""
    services = tmp_path / "mxonepeer-services"
    services.mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("MXONEPEER_SERVICES_DIR", str(services))
    return services


@pytest.fixture(autouse=True)
def family_center_web_data_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Keep portal staging/jobs outside real Application Support during tests."""
    data = tmp_path / "center-web-data"
    data.mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("FAMILY_CENTER_WEB_DATA", str(data))
    return data
