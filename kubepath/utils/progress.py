"""Progress tracking for kubepath."""

import json
from pathlib import Path
from typing import Any


def get_progress_dir() -> Path:
    """Get the kubepath data directory (~/.kubepath)."""
    return Path.home() / ".kubepath"


def get_progress_file() -> Path:
    """Get the progress file path."""
    return get_progress_dir() / "progress.json"


def load_progress() -> dict[str, Any]:
    """Load progress data from file.

    Returns:
        Progress dictionary with structure:
        {
            "chapters": {
                "1": {"current_concept": 0},
                ...
            }
        }
    """
    progress_file = get_progress_file()

    if not progress_file.exists():
        return {"chapters": {}}

    try:
        with open(progress_file, "r") as f:
            return json.load(f)
    except (json.JSONDecodeError, IOError):
        return {"chapters": {}}


def save_progress(chapter: int, concept_index: int) -> None:
    """Save progress for a chapter.

    Args:
        chapter: Chapter number.
        concept_index: Current concept index (0-based).
    """
    progress_dir = get_progress_dir()
    progress_dir.mkdir(parents=True, exist_ok=True)

    progress = load_progress()

    if "chapters" not in progress:
        progress["chapters"] = {}

    chapter_key = str(chapter)
    if chapter_key not in progress["chapters"]:
        progress["chapters"][chapter_key] = {}

    progress["chapters"][chapter_key]["current_concept"] = concept_index

    progress_file = get_progress_file()
    with open(progress_file, "w") as f:
        json.dump(progress, f, indent=2)


def get_current_concept(chapter: int) -> int:
    """Get the current concept index for a chapter.

    Args:
        chapter: Chapter number.

    Returns:
        Current concept index (0-based), or 0 if no progress saved.
    """
    progress = load_progress()
    chapter_key = str(chapter)

    if "chapters" not in progress:
        return 0

    if chapter_key not in progress["chapters"]:
        return 0

    return progress["chapters"][chapter_key].get("current_concept", 0)


def clear_progress(chapter: int | None = None) -> None:
    """Clear progress for a chapter or all chapters.

    Args:
        chapter: Chapter number to clear, or None to clear all.
    """
    progress_file = get_progress_file()

    if not progress_file.exists():
        return

    if chapter is None:
        # Clear all progress
        progress_file.unlink()
        return

    # Clear specific chapter
    progress = load_progress()
    chapter_key = str(chapter)

    if "chapters" in progress and chapter_key in progress["chapters"]:
        del progress["chapters"][chapter_key]

        with open(progress_file, "w") as f:
            json.dump(progress, f, indent=2)
