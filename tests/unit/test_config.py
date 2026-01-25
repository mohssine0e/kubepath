"""Unit tests for config module."""

import json
import pytest
from pathlib import Path
from unittest.mock import patch, MagicMock

from kubepath.config import (
    Config,
    load_config,
    save_config,
    get_gemini_api_key,
    set_gemini_api_key,
    clear_gemini_api_key,
    is_gemini_configured,
    get_gemini_model,
    set_gemini_model,
    get_config_status,
    _get_key_source,
)


class TestConfig:
    """Tests for Config dataclass."""

    def test_default_values(self):
        """Test default config values."""
        config = Config()
        assert config.gemini_api_key is None
        assert config.gemini_model == "gemini-2.5-flash"

    def test_to_dict(self):
        """Test converting config to dict."""
        config = Config(gemini_api_key="test-key", gemini_model="gemini-pro")
        data = config.to_dict()
        assert data["gemini_api_key"] == "test-key"
        assert data["gemini_model"] == "gemini-pro"

    def test_from_dict(self):
        """Test creating config from dict."""
        data = {"gemini_api_key": "my-key", "gemini_model": "gemini-2.5-pro"}
        config = Config.from_dict(data)
        assert config.gemini_api_key == "my-key"
        assert config.gemini_model == "gemini-2.5-pro"

    def test_from_dict_defaults(self):
        """Test from_dict with missing keys uses defaults."""
        config = Config.from_dict({})
        assert config.gemini_api_key is None
        assert config.gemini_model == "gemini-2.5-flash"


class TestLoadConfig:
    """Tests for load_config function."""

    def test_load_missing_file(self, tmp_path):
        """Test loading config when file doesn't exist."""
        with patch("kubepath.config.CONFIG_FILE", tmp_path / "nonexistent.json"):
            config = load_config()
            assert config.gemini_api_key is None

    def test_load_valid_config(self, tmp_path):
        """Test loading valid config file."""
        config_file = tmp_path / "config.json"
        config_file.write_text(json.dumps({
            "gemini_api_key": "saved-key",
            "gemini_model": "gemini-pro"
        }))

        with patch("kubepath.config.CONFIG_FILE", config_file):
            config = load_config()
            assert config.gemini_api_key == "saved-key"
            assert config.gemini_model == "gemini-pro"

    def test_load_invalid_json(self, tmp_path):
        """Test loading config with invalid JSON."""
        config_file = tmp_path / "config.json"
        config_file.write_text("not valid json {{{")

        with patch("kubepath.config.CONFIG_FILE", config_file):
            config = load_config()
            # Should return default config
            assert config.gemini_api_key is None


class TestSaveConfig:
    """Tests for save_config function."""

    def test_save_config(self, tmp_path):
        """Test saving config file."""
        config_dir = tmp_path / ".kubepath"
        config_file = config_dir / "config.json"

        with patch("kubepath.config.CONFIG_DIR", config_dir):
            with patch("kubepath.config.CONFIG_FILE", config_file):
                config = Config(gemini_api_key="my-key")
                result = save_config(config)

                assert result is True
                assert config_file.exists()

                saved = json.loads(config_file.read_text())
                assert saved["gemini_api_key"] == "my-key"

    def test_save_creates_directory(self, tmp_path):
        """Test that save creates config directory."""
        config_dir = tmp_path / "nested" / ".kubepath"
        config_file = config_dir / "config.json"

        with patch("kubepath.config.CONFIG_DIR", config_dir):
            with patch("kubepath.config.CONFIG_FILE", config_file):
                config = Config(gemini_api_key="key")
                save_config(config)

                assert config_dir.exists()


class TestGetGeminiApiKey:
    """Tests for get_gemini_api_key function."""

    def test_get_from_config(self, tmp_path):
        """Test getting API key from config file."""
        config_file = tmp_path / "config.json"
        config_file.write_text(json.dumps({"gemini_api_key": "config-key"}))

        with patch("kubepath.config.CONFIG_FILE", config_file):
            with patch.dict("os.environ", {}, clear=True):
                key = get_gemini_api_key()
                assert key == "config-key"

    def test_get_from_env_gemini(self, tmp_path):
        """Test getting API key from GEMINI_API_KEY env var."""
        config_file = tmp_path / "config.json"

        with patch("kubepath.config.CONFIG_FILE", config_file):
            with patch.dict("os.environ", {"GEMINI_API_KEY": "env-key"}, clear=True):
                key = get_gemini_api_key()
                assert key == "env-key"

    def test_get_from_env_google(self, tmp_path):
        """Test getting API key from GOOGLE_API_KEY env var."""
        config_file = tmp_path / "config.json"

        with patch("kubepath.config.CONFIG_FILE", config_file):
            with patch.dict("os.environ", {"GOOGLE_API_KEY": "google-key"}, clear=True):
                key = get_gemini_api_key()
                assert key == "google-key"

    def test_config_takes_priority(self, tmp_path):
        """Test that config file takes priority over env vars."""
        config_file = tmp_path / "config.json"
        config_file.write_text(json.dumps({"gemini_api_key": "config-key"}))

        with patch("kubepath.config.CONFIG_FILE", config_file):
            with patch.dict("os.environ", {"GEMINI_API_KEY": "env-key"}):
                key = get_gemini_api_key()
                assert key == "config-key"

    def test_get_returns_none_when_not_configured(self, tmp_path):
        """Test that None is returned when no key configured."""
        config_file = tmp_path / "config.json"

        with patch("kubepath.config.CONFIG_FILE", config_file):
            with patch.dict("os.environ", {}, clear=True):
                key = get_gemini_api_key()
                assert key is None


class TestSetGeminiApiKey:
    """Tests for set_gemini_api_key function."""

    def test_set_api_key(self, tmp_path):
        """Test setting API key."""
        config_dir = tmp_path / ".kubepath"
        config_file = config_dir / "config.json"

        with patch("kubepath.config.CONFIG_DIR", config_dir):
            with patch("kubepath.config.CONFIG_FILE", config_file):
                result = set_gemini_api_key("new-key")

                assert result is True
                saved = json.loads(config_file.read_text())
                assert saved["gemini_api_key"] == "new-key"


class TestClearGeminiApiKey:
    """Tests for clear_gemini_api_key function."""

    def test_clear_api_key(self, tmp_path):
        """Test clearing API key."""
        config_dir = tmp_path / ".kubepath"
        config_file = config_dir / "config.json"
        config_dir.mkdir(parents=True)
        config_file.write_text(json.dumps({"gemini_api_key": "existing-key"}))

        with patch("kubepath.config.CONFIG_DIR", config_dir):
            with patch("kubepath.config.CONFIG_FILE", config_file):
                result = clear_gemini_api_key()

                assert result is True
                saved = json.loads(config_file.read_text())
                assert saved["gemini_api_key"] is None


class TestIsGeminiConfigured:
    """Tests for is_gemini_configured function."""

    def test_configured_from_config(self, tmp_path):
        """Test detecting config file key."""
        config_file = tmp_path / "config.json"
        config_file.write_text(json.dumps({"gemini_api_key": "key"}))

        with patch("kubepath.config.CONFIG_FILE", config_file):
            assert is_gemini_configured() is True

    def test_not_configured(self, tmp_path):
        """Test when not configured."""
        config_file = tmp_path / "config.json"

        with patch("kubepath.config.CONFIG_FILE", config_file):
            with patch.dict("os.environ", {}, clear=True):
                assert is_gemini_configured() is False


class TestGetGeminiModel:
    """Tests for get_gemini_model function."""

    def test_get_default_model(self, tmp_path):
        """Test getting default model."""
        config_file = tmp_path / "config.json"

        with patch("kubepath.config.CONFIG_FILE", config_file):
            model = get_gemini_model()
            assert model == "gemini-2.5-flash"

    def test_get_custom_model(self, tmp_path):
        """Test getting custom model from config."""
        config_file = tmp_path / "config.json"
        config_file.write_text(json.dumps({"gemini_model": "gemini-pro"}))

        with patch("kubepath.config.CONFIG_FILE", config_file):
            model = get_gemini_model()
            assert model == "gemini-pro"


class TestSetGeminiModel:
    """Tests for set_gemini_model function."""

    def test_set_model(self, tmp_path):
        """Test setting model."""
        config_dir = tmp_path / ".kubepath"
        config_file = config_dir / "config.json"

        with patch("kubepath.config.CONFIG_DIR", config_dir):
            with patch("kubepath.config.CONFIG_FILE", config_file):
                result = set_gemini_model("gemini-2.5-pro")

                assert result is True
                saved = json.loads(config_file.read_text())
                assert saved["gemini_model"] == "gemini-2.5-pro"


class TestGetConfigStatus:
    """Tests for get_config_status function."""

    def test_status_with_config(self, tmp_path):
        """Test status when config exists."""
        config_dir = tmp_path / ".kubepath"
        config_file = config_dir / "config.json"
        config_dir.mkdir(parents=True)
        config_file.write_text(json.dumps({
            "gemini_api_key": "key",
            "gemini_model": "gemini-pro"
        }))

        with patch("kubepath.config.CONFIG_DIR", config_dir):
            with patch("kubepath.config.CONFIG_FILE", config_file):
                status = get_config_status()

                assert status["config_exists"] is True
                assert status["gemini_configured"] is True
                assert status["gemini_key_source"] == "config_file"
                assert status["gemini_model"] == "gemini-pro"

    def test_status_no_config(self, tmp_path):
        """Test status when no config."""
        config_file = tmp_path / "config.json"

        with patch("kubepath.config.CONFIG_FILE", config_file):
            with patch.dict("os.environ", {}, clear=True):
                status = get_config_status()

                assert status["config_exists"] is False
                assert status["gemini_configured"] is False


class TestGetKeySource:
    """Tests for _get_key_source function."""

    def test_source_config_file(self, tmp_path):
        """Test detecting config file as source."""
        config_file = tmp_path / "config.json"
        config_file.write_text(json.dumps({"gemini_api_key": "key"}))

        with patch("kubepath.config.CONFIG_FILE", config_file):
            assert _get_key_source() == "config_file"

    def test_source_gemini_env(self, tmp_path):
        """Test detecting GEMINI_API_KEY env var."""
        config_file = tmp_path / "config.json"

        with patch("kubepath.config.CONFIG_FILE", config_file):
            with patch.dict("os.environ", {"GEMINI_API_KEY": "key"}, clear=True):
                assert _get_key_source() == "GEMINI_API_KEY"

    def test_source_google_env(self, tmp_path):
        """Test detecting GOOGLE_API_KEY env var."""
        config_file = tmp_path / "config.json"

        with patch("kubepath.config.CONFIG_FILE", config_file):
            with patch.dict("os.environ", {"GOOGLE_API_KEY": "key"}, clear=True):
                assert _get_key_source() == "GOOGLE_API_KEY"

    def test_source_none(self, tmp_path):
        """Test when no key source."""
        config_file = tmp_path / "config.json"

        with patch("kubepath.config.CONFIG_FILE", config_file):
            with patch.dict("os.environ", {}, clear=True):
                assert _get_key_source() is None
