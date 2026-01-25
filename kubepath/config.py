"""Configuration management for kubepath."""

import json
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, Optional


# Default config directory
CONFIG_DIR = Path.home() / ".kubepath"
CONFIG_FILE = CONFIG_DIR / "config.json"


@dataclass
class Config:
    """Configuration settings for kubepath."""

    gemini_api_key: Optional[str] = None
    gemini_model: str = "gemini-2.5-flash"

    def to_dict(self) -> Dict[str, Any]:
        """Convert config to dictionary."""
        return {
            "gemini_api_key": self.gemini_api_key,
            "gemini_model": self.gemini_model,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Config":
        """Create config from dictionary."""
        return cls(
            gemini_api_key=data.get("gemini_api_key"),
            gemini_model=data.get("gemini_model", "gemini-2.5-flash"),
        )


def ensure_config_dir() -> None:
    """Ensure the config directory exists."""
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)


def load_config() -> Config:
    """Load configuration from file.

    Returns:
        Config object with loaded settings.
    """
    if not CONFIG_FILE.exists():
        return Config()

    try:
        with open(CONFIG_FILE, "r") as f:
            data = json.load(f)
            return Config.from_dict(data)
    except (json.JSONDecodeError, IOError):
        return Config()


def save_config(config: Config) -> bool:
    """Save configuration to file.

    Args:
        config: Config object to save.

    Returns:
        True if save succeeded.
    """
    try:
        ensure_config_dir()
        with open(CONFIG_FILE, "w") as f:
            json.dump(config.to_dict(), f, indent=2)
        return True
    except IOError:
        return False


def get_gemini_api_key() -> Optional[str]:
    """Get Gemini API key from config or environment.

    Checks in order:
    1. Config file (~/.kubepath/config.json)
    2. GEMINI_API_KEY environment variable
    3. GOOGLE_API_KEY environment variable

    Returns:
        API key string or None if not configured.
    """
    # First check config file
    config = load_config()
    if config.gemini_api_key:
        return config.gemini_api_key

    # Then check environment variables
    return os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")


def set_gemini_api_key(api_key: str) -> bool:
    """Save Gemini API key to config file.

    Args:
        api_key: The API key to save.

    Returns:
        True if save succeeded.
    """
    config = load_config()
    config.gemini_api_key = api_key
    return save_config(config)


def clear_gemini_api_key() -> bool:
    """Remove Gemini API key from config file.

    Returns:
        True if clear succeeded.
    """
    config = load_config()
    config.gemini_api_key = None
    return save_config(config)


def is_gemini_configured() -> bool:
    """Check if Gemini API key is configured.

    Returns:
        True if API key is available.
    """
    return get_gemini_api_key() is not None


def get_gemini_model() -> str:
    """Get the configured Gemini model.

    Returns:
        Model name string.
    """
    config = load_config()
    return config.gemini_model


def set_gemini_model(model: str) -> bool:
    """Set the Gemini model to use.

    Args:
        model: Model name (e.g., "gemini-2.5-flash").

    Returns:
        True if save succeeded.
    """
    config = load_config()
    config.gemini_model = model
    return save_config(config)


def get_config_status() -> Dict[str, Any]:
    """Get current configuration status.

    Returns:
        Dictionary with configuration status.
    """
    config = load_config()
    has_key = is_gemini_configured()

    return {
        "config_file": str(CONFIG_FILE),
        "config_exists": CONFIG_FILE.exists(),
        "gemini_configured": has_key,
        "gemini_key_source": _get_key_source(),
        "gemini_model": config.gemini_model,
    }


def _get_key_source() -> Optional[str]:
    """Determine where the API key is configured.

    Returns:
        Source string or None if not configured.
    """
    config = load_config()
    if config.gemini_api_key:
        return "config_file"
    if os.getenv("GEMINI_API_KEY"):
        return "GEMINI_API_KEY"
    if os.getenv("GOOGLE_API_KEY"):
        return "GOOGLE_API_KEY"
    return None
