"""Shared test fixtures. Tests use configs and synthetic data only, never the recordings."""

from pathlib import Path

import pytest
import yaml

REPO_ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="session")
def repo_root() -> Path:
    return REPO_ROOT


@pytest.fixture(scope="session")
def radar_yaml() -> dict:
    """The chirp settings in configs/radar.yaml as a plain dictionary."""
    with open(REPO_ROOT / "configs" / "radar.yaml", encoding="utf-8") as f:
        return yaml.safe_load(f)
