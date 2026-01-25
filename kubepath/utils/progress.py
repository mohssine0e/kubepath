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
            "active_chapter": 1,
            "active_section": "concepts",
            "chapters": {
                "1": {
                    "current_concept": 0,
                    "section": "concepts",
                    "concepts_completed": false,
                    "practice_completed": false
                },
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

    # Also clear active session if it matches
    if progress.get("active_chapter") == chapter:
        progress.pop("active_chapter", None)
        progress.pop("active_section", None)

    with open(progress_file, "w") as f:
        json.dump(progress, f, indent=2)


def get_active_session() -> dict[str, Any] | None:
    """Get the current active learning session.

    Returns:
        Dictionary with {"chapter": int, "section": str} or None if no active session.
        Section is one of: "concepts", "practice"
    """
    progress = load_progress()

    active_chapter = progress.get("active_chapter")
    active_section = progress.get("active_section")

    if active_chapter is None:
        return None

    return {
        "chapter": active_chapter,
        "section": active_section or "concepts",
    }


def set_active_session(chapter: int, section: str) -> None:
    """Set the current active learning session.

    Args:
        chapter: Chapter number.
        section: Current section ("concepts" or "practice").
    """
    progress_dir = get_progress_dir()
    progress_dir.mkdir(parents=True, exist_ok=True)

    progress = load_progress()
    progress["active_chapter"] = chapter
    progress["active_section"] = section

    progress_file = get_progress_file()
    with open(progress_file, "w") as f:
        json.dump(progress, f, indent=2)


def clear_active_session() -> None:
    """Clear the active session (user quit to menu)."""
    progress = load_progress()
    progress.pop("active_chapter", None)
    progress.pop("active_section", None)

    progress_file = get_progress_file()
    progress_dir = get_progress_dir()
    progress_dir.mkdir(parents=True, exist_ok=True)

    with open(progress_file, "w") as f:
        json.dump(progress, f, indent=2)


def get_chapter_section(chapter: int) -> str:
    """Get the current section for a chapter.

    Args:
        chapter: Chapter number.

    Returns:
        Section name: "concepts", "practice", "scenarios", or "completed".
    """
    progress = load_progress()
    chapter_key = str(chapter)

    if "chapters" not in progress:
        return "concepts"

    chapter_data = progress["chapters"].get(chapter_key, {})
    return chapter_data.get("section", "concepts")


def mark_section_completed(chapter: int, section: str) -> None:
    """Mark a section as completed and advance to next section.

    Args:
        chapter: Chapter number.
        section: Section that was completed ("concepts", "practice", or "scenarios").
    """
    progress_dir = get_progress_dir()
    progress_dir.mkdir(parents=True, exist_ok=True)

    progress = load_progress()
    chapter_key = str(chapter)

    if "chapters" not in progress:
        progress["chapters"] = {}

    if chapter_key not in progress["chapters"]:
        progress["chapters"][chapter_key] = {}

    if section == "concepts":
        progress["chapters"][chapter_key]["concepts_completed"] = True
        progress["chapters"][chapter_key]["section"] = "practice"
        progress["active_section"] = "practice"
    elif section == "practice":
        progress["chapters"][chapter_key]["practice_completed"] = True
        progress["chapters"][chapter_key]["section"] = "scenarios"
        progress["active_section"] = "scenarios"
    elif section == "scenarios":
        progress["chapters"][chapter_key]["scenarios_completed"] = True
        progress["chapters"][chapter_key]["section"] = "completed"
        # Clear active session since chapter is done
        progress.pop("active_chapter", None)
        progress.pop("active_section", None)

    progress_file = get_progress_file()
    with open(progress_file, "w") as f:
        json.dump(progress, f, indent=2)


def is_section_completed(chapter: int, section: str) -> bool:
    """Check if a section has been completed.

    Args:
        chapter: Chapter number.
        section: Section to check ("concepts", "practice", or "scenarios").

    Returns:
        True if the section is completed.
    """
    progress = load_progress()
    chapter_key = str(chapter)

    if "chapters" not in progress:
        return False

    chapter_data = progress["chapters"].get(chapter_key, {})

    if section == "concepts":
        return chapter_data.get("concepts_completed", False)
    elif section == "practice":
        return chapter_data.get("practice_completed", False)
    elif section == "scenarios":
        return chapter_data.get("scenarios_completed", False)

    return False


def save_scenario_state(
    chapter: int,
    current_index: int,
    completed: set[int],
    total_points: int,
    hints_used: int = 0,
    ai_hints_used: int = 0,
    command_history: list[dict] | None = None,
) -> None:
    """Save scenario progress for a chapter.

    Args:
        chapter: Chapter number.
        current_index: Current scenario index (0-based).
        completed: Set of completed scenario indices.
        total_points: Points accumulated in scenarios section.
        hints_used: Number of static hints used in current scenario.
        ai_hints_used: Number of AI hints used in current scenario.
        command_history: List of command dicts for current scenario.
    """
    progress_dir = get_progress_dir()
    progress_dir.mkdir(parents=True, exist_ok=True)

    progress = load_progress()
    chapter_key = str(chapter)

    if "chapters" not in progress:
        progress["chapters"] = {}

    if chapter_key not in progress["chapters"]:
        progress["chapters"][chapter_key] = {}

    progress["chapters"][chapter_key]["scenario_state"] = {
        "current_index": current_index,
        "completed": list(completed),
        "total_points": total_points,
        "current_scenario": {
            "hints_used": hints_used,
            "ai_hints_used": ai_hints_used,
            "command_history": command_history or [],
        },
    }

    progress_file = get_progress_file()
    with open(progress_file, "w") as f:
        json.dump(progress, f, indent=2)


def load_scenario_state(chapter: int) -> dict[str, Any] | None:
    """Load saved scenario state for a chapter.

    Args:
        chapter: Chapter number.

    Returns:
        Dictionary with scenario state:
        - current_index: int
        - completed: list[int]
        - total_points: int
        - current_scenario: dict with hints_used, ai_hints_used, command_history
        Or None if no saved state.
    """
    progress = load_progress()
    chapter_key = str(chapter)

    if "chapters" not in progress:
        return None

    chapter_data = progress["chapters"].get(chapter_key, {})
    return chapter_data.get("scenario_state")


def clear_scenario_state(chapter: int) -> None:
    """Clear scenario state when section is completed.

    Args:
        chapter: Chapter number.
    """
    progress = load_progress()
    chapter_key = str(chapter)

    if "chapters" not in progress:
        return

    if chapter_key not in progress["chapters"]:
        return

    if "scenario_state" in progress["chapters"][chapter_key]:
        del progress["chapters"][chapter_key]["scenario_state"]

        progress_file = get_progress_file()
        with open(progress_file, "w") as f:
            json.dump(progress, f, indent=2)
