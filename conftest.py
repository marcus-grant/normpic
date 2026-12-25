"""Global pytest configuration and fixture imports."""

import pytest

from normpic.manager import config_manager

# Import specific fixtures to make them available project-wide
# ruff: noqa: F401
from test.fixtures import (
    create_photo_with_exif,
    sample_camera_data,
    burst_sequence_timestamps,
    sample_gps_locations,
    repo,
)


@pytest.fixture(autouse=True)
def clear_normpic_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """Remove normpic's variables so the developer's shell cannot leak in."""
    for name in config_manager.ALLOWED_ENV_VARS:
        monkeypatch.delenv(name, raising=False)
