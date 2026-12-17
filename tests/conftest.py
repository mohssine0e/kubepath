"""Keep tests away from a learner's real progress file."""

import pytest
import kubepath.config as config


@pytest.fixture(autouse=True)
def isolated_progress(tmp_path, monkeypatch):
    """Give each test, including CLI subprocesses, its own learner data."""
    data_dir = tmp_path / ".kubepath"
    monkeypatch.setenv("KUBEPATH_PROGRESS_DIR", str(data_dir))
    monkeypatch.setenv("KUBEPATH_CONFIG_DIR", str(data_dir))
    monkeypatch.setenv("KUBEPATH_NO_NAMESPACE_SWITCH", "1")
    monkeypatch.setattr(config, "CONFIG_DIR", data_dir)
    monkeypatch.setattr(config, "CONFIG_FILE", data_dir / "config.json")
