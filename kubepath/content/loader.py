"""Chapter content loader for kubepath."""

import glob
import re
from pathlib import Path
from typing import Any

import yaml


class ChapterNotFoundError(Exception):
    """Raised when a chapter file cannot be found."""

    pass


class ChapterValidationError(Exception):
    """Raised when chapter content fails validation."""

    pass


def get_content_dir() -> Path:
    """Get the content directory path."""
    # Go up from kubepath/content/loader.py to project root
    return Path(__file__).parent.parent.parent / "content"


def load_chapter(chapter_number: int) -> dict[str, Any]:
    """Load a chapter by its number.

    Args:
        chapter_number: The chapter number to load (1, 2, etc.)

    Returns:
        Dictionary containing the chapter data with 'chapter' and 'concepts' keys.

    Raises:
        ChapterNotFoundError: If no chapter file found for the given number.
        ChapterValidationError: If chapter file is missing required fields.
        yaml.YAMLError: If YAML parsing fails.
    """
    content_dir = get_content_dir()
    chapters_dir = content_dir / "chapters"

    # Look for chapter file matching the pattern
    pattern = str(chapters_dir / f"{chapter_number:02d}-*.yaml")
    matching_files = glob.glob(pattern)

    if not matching_files:
        raise ChapterNotFoundError(
            f"Chapter {chapter_number} not found. "
            f"Expected file matching: {pattern}"
        )

    # Use the first matching file
    chapter_file = Path(matching_files[0])

    # Load and parse YAML
    with open(chapter_file, "r") as f:
        data = yaml.safe_load(f)

    # Validate required fields
    _validate_chapter(data, chapter_file)

    return data


def _validate_chapter(data: dict[str, Any], filepath: Path) -> None:
    """Validate chapter data has required fields.

    Args:
        data: The parsed YAML data.
        filepath: Path to the file (for error messages).

    Raises:
        ChapterValidationError: If validation fails.
    """
    if not isinstance(data, dict):
        raise ChapterValidationError(
            f"Chapter file {filepath} must contain a YAML dictionary"
        )

    if "chapter" not in data:
        raise ChapterValidationError(
            f"Chapter file {filepath} missing required 'chapter' field"
        )

    chapter_meta = data["chapter"]
    if not isinstance(chapter_meta, dict):
        raise ChapterValidationError(
            f"Chapter file {filepath}: 'chapter' must be a dictionary"
        )

    required_chapter_fields = ["number", "title"]
    for field in required_chapter_fields:
        if field not in chapter_meta:
            raise ChapterValidationError(
                f"Chapter file {filepath}: 'chapter' missing required field '{field}'"
            )

    if "concepts" not in data:
        raise ChapterValidationError(
            f"Chapter file {filepath} missing required 'concepts' field"
        )

    concepts = data["concepts"]
    if not isinstance(concepts, list) or len(concepts) == 0:
        raise ChapterValidationError(
            f"Chapter file {filepath}: 'concepts' must be a non-empty list"
        )

    for i, concept in enumerate(concepts):
        if not isinstance(concept, dict):
            raise ChapterValidationError(
                f"Chapter file {filepath}: concept {i} must be a dictionary"
            )
        if "title" not in concept:
            raise ChapterValidationError(
                f"Chapter file {filepath}: concept {i} missing required 'title' field"
            )
        if "content" not in concept:
            raise ChapterValidationError(
                f"Chapter file {filepath}: concept {i} missing required 'content' field"
            )


def get_available_chapters() -> list[int]:
    """Scan content/chapters/ directory for available chapter files.

    Returns:
        Sorted list of chapter numbers found.
    """
    content_dir = get_content_dir()
    chapters_dir = content_dir / "chapters"

    if not chapters_dir.exists():
        return []

    chapters = []
    for file in chapters_dir.glob("*.yaml"):
        match = re.match(r"(\d+)-", file.name)
        if match:
            chapters.append(int(match.group(1)))

    return sorted(chapters)
