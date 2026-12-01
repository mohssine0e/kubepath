"""Prepare and grade command-practice items."""

import copy
import shlex
from pathlib import Path
from typing import Any

from kubepath.k8s.validator import ValidationResult, validate_output


HELM_CHART = Path(__file__).resolve().parents[1] / "data" / "fixtures" / "helm-nginx"


def prepare_practice(practice: dict[str, Any]) -> dict[str, Any]:
    """Resolve paths supplied by the package in a chapter's command hint."""
    prepared = copy.deepcopy(practice)

    def replace(value: Any) -> Any:
        if isinstance(value, str):
            return value.replace("{helm_chart}", str(HELM_CHART))
        if isinstance(value, dict):
            return {key: replace(item) for key, item in value.items()}
        if isinstance(value, list):
            return [replace(item) for item in value]
        return value

    return replace(prepared)


def grade_practice_attempt(
    practice: dict[str, Any], command: str, result: ValidationResult,
) -> ValidationResult:
    """Check the learner's command and its observed output.

    Older content keeps its existing output rule. Repaired items can specify
    ``required_command_prefix`` to require the actual command being taught.
    """
    if not result.success:
        return result

    validation = practice.get("validation", {})
    required = validation.get("required_command_prefix")
    if required:
        try:
            actual_parts = shlex.split(command)
            required_parts = shlex.split(required)
        except ValueError:
            return ValidationResult(False, "Command has invalid quoting")
        if (not required_parts or actual_parts[:len(required_parts)] != required_parts
                or any(operator in command for operator in ("&&", "||", ";", "|", "`", "$(", "\n", ">", "<"))):
            return ValidationResult(False, f"Run the requested command: {required}")

    output = result.output
    expected = validation.get("expected_contains")
    if not validate_output(output, expected):
        return ValidationResult(False, f"Output does not contain '{expected}'", output)
    forbidden = validation.get("expected_not_contains")
    if forbidden and forbidden.lower() in output.lower():
        return ValidationResult(False, f"Output contains unexpected '{forbidden}'", output)
    if validation.get("expected_nonempty") and not output.strip():
        return ValidationResult(False, "Command produced no output", output)
    return ValidationResult(True, "Command and output match the exercise", output)
