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
    # Content is now inside the package at kubepath/data/
    return Path(__file__).parent.parent / "data"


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

    valid_priorities = {"essential", "important", "optional"}
    priority = chapter_meta.get("priority")
    if priority is not None and priority not in valid_priorities:
        raise ChapterValidationError(
            f"Chapter file {filepath}: 'chapter.priority' must be one of {sorted(valid_priorities)}"
        )
    difficulty = chapter_meta.get("difficulty")
    if difficulty is not None and difficulty not in {"beginner", "intermediate", "advanced"}:
        raise ChapterValidationError(
            f"Chapter file {filepath}: 'chapter.difficulty' must be beginner, intermediate, or advanced"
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
        concept_priority = concept.get("priority")
        if concept_priority is not None and concept_priority not in {"essential", "important", "optional"}:
            raise ChapterValidationError(
                f"Chapter file {filepath}: concept {i} priority must be essential, important, or optional"
            )

    for field in ("objectives", "prerequisites"):
        value = chapter_meta.get(field)
        if value is not None and (
            not isinstance(value, list) or any(not isinstance(item, str) or not item.strip() for item in value)
        ):
            raise ChapterValidationError(
                f"Chapter file {filepath}: 'chapter.{field}' must be a list of non-empty text"
            )

    if "chapter_summary" in data:
        summary = data["chapter_summary"]
        if not isinstance(summary, list) or not summary or any(
            not isinstance(point, str) or not point.strip() for point in summary
        ):
            raise ChapterValidationError(
                f"Chapter file {filepath}: 'chapter_summary' must be a non-empty list of text points"
            )

    if "recall" in data:
        _validate_recall(data["recall"], filepath)

    # Validate optional command_practice section
    if "command_practice" in data:
        _validate_command_practice(data["command_practice"], filepath)

    # Validate optional scenarios section
    if "scenarios" in data:
        _validate_scenarios(data["scenarios"], filepath)

    # Validate optional quiz section
    if "quiz" in data:
        _validate_quiz(data["quiz"], filepath)


def _validate_recall(recall: Any, filepath: Path) -> None:
    if not isinstance(recall, dict):
        raise ChapterValidationError(f"Chapter file {filepath}: recall must be a mapping")
    for field in ("takeaways", "commands", "traps"):
        if field in recall and (not isinstance(recall[field], list) or any(
            not isinstance(item, str) or not item.strip() for item in recall[field]
        )):
            raise ChapterValidationError(f"Chapter file {filepath}: recall.{field} must contain non-empty text")
    explain = recall.get("explain", [])
    if not isinstance(explain, list) or any(
        not isinstance(item, dict)
        or not isinstance(item.get("prompt"), str) or not item["prompt"].strip()
        or not isinstance(item.get("model_answer"), str) or not item["model_answer"].strip()
        for item in explain
    ):
        raise ChapterValidationError(f"Chapter file {filepath}: recall.explain must contain prompt and model_answer text")
    questions = recall.get("questions", [])
    if not isinstance(questions, list):
        raise ChapterValidationError(f"Chapter file {filepath}: recall.questions must be a list")
    ids = set()
    for question in questions:
        if not isinstance(question, dict) or not isinstance(question.get("id"), str) or not question["id"].strip():
            raise ChapterValidationError(f"Chapter file {filepath}: each recall question needs a stable id")
        if question["id"] in ids:
            raise ChapterValidationError(f"Chapter file {filepath}: duplicate recall question id {question['id']}")
        ids.add(question["id"])
        if not isinstance(question.get("question"), str) or not question["question"].strip() or not isinstance(question.get("explanation"), str) or not question["explanation"].strip():
            raise ChapterValidationError(f"Chapter file {filepath}: recall question {question['id']} needs a prompt and explanation")
        kind = question.get("type", "multiple_choice")
        answer_field = {"multiple_choice": "correct", "true_false": "correct", "fill_yaml": "expected", "command_challenge": "expected_contains"}.get(kind)
        if answer_field is None or answer_field not in question:
            raise ChapterValidationError(f"Chapter file {filepath}: recall question {question['id']} has no supported answer rule")
        if kind == "multiple_choice" and (not isinstance(question.get("options"), list) or not 2 <= len(question["options"]) <= 4 or any(not isinstance(option, str) or not option.strip() for option in question["options"]) or type(question["correct"]) is not int or not 0 <= question["correct"] < len(question["options"])):
            raise ChapterValidationError(f"Chapter file {filepath}: recall question {question['id']} has invalid choices")
        if kind == "true_false" and type(question["correct"]) is not bool:
            raise ChapterValidationError(f"Chapter file {filepath}: recall question {question['id']} needs a true/false answer")
        if kind in {"fill_yaml", "command_challenge"} and (not isinstance(question[answer_field], str) or not question[answer_field].strip()):
            raise ChapterValidationError(f"Chapter file {filepath}: recall question {question['id']} needs a non-empty answer")


def _validate_command_practice(practices: Any, filepath: Path) -> None:
    """Validate command_practice section.

    Args:
        practices: The command_practice data.
        filepath: Path to the file (for error messages).

    Raises:
        ChapterValidationError: If validation fails.
    """
    if not isinstance(practices, list):
        raise ChapterValidationError(
            f"Chapter file {filepath}: 'command_practice' must be a list"
        )

    required_fields = ["id", "title", "instructions", "command_hint", "validation", "points"]

    for i, practice in enumerate(practices):
        if not isinstance(practice, dict):
            raise ChapterValidationError(
                f"Chapter file {filepath}: command_practice[{i}] must be a dictionary"
            )

        for field in required_fields:
            if field not in practice:
                raise ChapterValidationError(
                    f"Chapter file {filepath}: command_practice[{i}] missing required field '{field}'"
                )

        # Validate validation sub-structure
        validation = practice["validation"]
        if not isinstance(validation, dict):
            raise ChapterValidationError(
                f"Chapter file {filepath}: command_practice[{i}].validation must be a dictionary"
            )

        if "type" not in validation:
            raise ChapterValidationError(
                f"Chapter file {filepath}: command_practice[{i}].validation missing required field 'type'"
            )

        valid_types = ["command_output", "resource_exists", "resource_absent", "resource_state", "resource_state_stable", "all_of"]
        if validation["type"] not in valid_types:
            raise ChapterValidationError(
                f"Chapter file {filepath}: command_practice[{i}].validation.type must be one of {valid_types}"
            )


def _validate_scenarios(scenarios: Any, filepath: Path) -> None:
    """Validate scenarios section.

    Args:
        scenarios: The scenarios data.
        filepath: Path to the file (for error messages).

    Raises:
        ChapterValidationError: If validation fails.
    """
    if not isinstance(scenarios, list):
        raise ChapterValidationError(
            f"Chapter file {filepath}: 'scenarios' must be a list"
        )

    required_fields = ["id", "title", "description", "manifest", "hints", "solution_validation", "points"]

    for i, scenario in enumerate(scenarios):
        if not isinstance(scenario, dict):
            raise ChapterValidationError(
                f"Chapter file {filepath}: scenarios[{i}] must be a dictionary"
            )

        for field in required_fields:
            if field not in scenario:
                raise ChapterValidationError(
                    f"Chapter file {filepath}: scenarios[{i}] missing required field '{field}'"
                )

        # Validate hints is a list
        if not isinstance(scenario["hints"], list) or len(scenario["hints"]) == 0:
            raise ChapterValidationError(
                f"Chapter file {filepath}: scenarios[{i}].hints must be a non-empty list"
            )

        tools = scenario.get("tools", [])
        if not isinstance(tools, list) or any(not isinstance(tool, str) or not tool.strip() for tool in tools):
            raise ChapterValidationError(
                f"Chapter file {filepath}: scenarios[{i}].tools must be a list of non-empty strings"
            )
        debrief = scenario.get("debrief", {})
        if not isinstance(debrief, dict) or (debrief and any(
            key not in debrief or not isinstance(debrief[key], str) or not debrief[key].strip()
            for key in ("cause", "fix")
        )):
            raise ChapterValidationError(
                f"Chapter file {filepath}: scenarios[{i}].debrief needs non-empty cause and fix"
            )

        # Validate solution_validation sub-structure
        validation = scenario["solution_validation"]
        if not isinstance(validation, dict):
            raise ChapterValidationError(
                f"Chapter file {filepath}: scenarios[{i}].solution_validation must be a dictionary"
            )

        if "type" not in validation:
            raise ChapterValidationError(
                f"Chapter file {filepath}: scenarios[{i}].solution_validation missing required field 'type'"
            )


def _validate_quiz(quiz: Any, filepath: Path) -> None:
    """Validate quiz section.

    Args:
        quiz: The quiz data.
        filepath: Path to the file (for error messages).

    Raises:
        ChapterValidationError: If validation fails.
    """
    if not isinstance(quiz, dict):
        raise ChapterValidationError(
            f"Chapter file {filepath}: 'quiz' must be a dictionary"
        )

    if "questions" not in quiz:
        raise ChapterValidationError(
            f"Chapter file {filepath}: quiz missing required field 'questions'"
        )

    questions = quiz["questions"]
    if not isinstance(questions, list) or len(questions) == 0:
        raise ChapterValidationError(
            f"Chapter file {filepath}: quiz.questions must be a non-empty list"
        )

    valid_types = ["multiple_choice", "command_challenge", "fill_yaml", "true_false"]

    for i, question in enumerate(questions):
        if not isinstance(question, dict):
            raise ChapterValidationError(
                f"Chapter file {filepath}: quiz.questions[{i}] must be a dictionary"
            )

        required_fields = ["type", "question", "points"]
        for field in required_fields:
            if field not in question:
                raise ChapterValidationError(
                    f"Chapter file {filepath}: quiz.questions[{i}] missing required field '{field}'"
                )

        q_type = question["type"]
        if q_type not in valid_types:
            raise ChapterValidationError(
                f"Chapter file {filepath}: quiz.questions[{i}].type must be one of {valid_types}"
            )

        # Type-specific validation
        if q_type == "multiple_choice":
            if "options" not in question or not isinstance(question["options"], list):
                raise ChapterValidationError(
                    f"Chapter file {filepath}: quiz.questions[{i}] (multiple_choice) must have 'options' list"
                )
            if "correct" not in question:
                raise ChapterValidationError(
                    f"Chapter file {filepath}: quiz.questions[{i}] (multiple_choice) must have 'correct' field"
                )

        elif q_type == "command_challenge":
            if "expected_contains" not in question:
                raise ChapterValidationError(
                    f"Chapter file {filepath}: quiz.questions[{i}] (command_challenge) must have 'expected_contains'"
                )

        elif q_type == "fill_yaml":
            if "yaml_template" not in question or "expected" not in question:
                raise ChapterValidationError(
                    f"Chapter file {filepath}: quiz.questions[{i}] (fill_yaml) must have 'yaml_template' and 'expected'"
                )

        elif q_type == "true_false":
            if "correct" not in question:
                raise ChapterValidationError(
                    f"Chapter file {filepath}: quiz.questions[{i}] (true_false) must have 'correct' field"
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


def load_modules() -> list[dict[str, Any]]:
    """Load module definitions from content/modules.yaml.

    Returns:
        List of module dictionaries with keys:
        - id: Module number
        - name: Module name (CKAD domain)
        - ckad_weight: Percentage weight in CKAD exam
        - description: Module description
        - chapters: List of chapter numbers in this module
    """
    content_dir = get_content_dir()
    modules_file = content_dir / "modules.yaml"

    if not modules_file.exists():
        return []

    with open(modules_file, "r") as f:
        data = yaml.safe_load(f)

    return data.get("modules", [])


def get_chapter_titles() -> dict[int, str]:
    """Get titles for all available chapters.

    Returns:
        Dictionary mapping chapter number to title.
    """
    titles = {}
    for chapter_num in get_available_chapters():
        try:
            chapter_data = load_chapter(chapter_num)
            titles[chapter_num] = chapter_data["chapter"]["title"]
        except (ChapterNotFoundError, ChapterValidationError):
            titles[chapter_num] = f"Chapter {chapter_num}"
    return titles


def get_chapter_content_counts(chapter_number: int) -> dict[str, int]:
    """Get content item counts for a chapter.

    Args:
        chapter_number: The chapter number to get counts for.

    Returns:
        Dictionary with content counts:
        - concepts: Number of concept items
        - practices: Number of practice items
        - scenarios: Number of scenario items
        - quiz_questions: Number of quiz questions
    """
    try:
        chapter_data = load_chapter(chapter_number)
    except (ChapterNotFoundError, ChapterValidationError):
        return {
            "concepts": 0,
            "practices": 0,
            "scenarios": 0,
            "quiz_questions": 0,
        }

    concepts = chapter_data.get("concepts", [])
    practices = chapter_data.get("command_practice", [])
    scenarios = chapter_data.get("scenarios", [])
    quiz = chapter_data.get("quiz", {})
    quiz_questions = quiz.get("questions", [])

    return {
        "concepts": len(concepts),
        "practices": len(practices),
        "scenarios": len(scenarios),
        "quiz_questions": len(quiz_questions),
    }


# Cache for all chapter content counts
_chapter_content_cache: dict[int, dict[str, int]] | None = None


def get_all_chapter_content_counts() -> dict[int, dict[str, int]]:
    """Get content counts for all chapters (cached for performance).

    Returns:
        Dictionary mapping chapter number to content counts.
    """
    global _chapter_content_cache

    if _chapter_content_cache is not None:
        return _chapter_content_cache

    _chapter_content_cache = {}
    for chapter_num in get_available_chapters():
        _chapter_content_cache[chapter_num] = get_chapter_content_counts(chapter_num)

    return _chapter_content_cache
