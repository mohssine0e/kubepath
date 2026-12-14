"""Prepare and grade command-practice items."""

import copy
import shlex
import time
import re
from pathlib import Path
from typing import Any

import yaml

from kubepath.k8s.validator import ValidationResult, validate_output, validate_from_spec, has_shell_operator


HELM_CHART = Path(__file__).resolve().parents[1] / "data" / "fixtures" / "helm-nginx"


def diagnose_heredoc_practice(practice: dict[str, Any], command: str) -> list[str]:
    """Explain common manifest mistakes before a practice command reaches kubectl."""
    if not practice.get("validation", {}).get("allow_heredoc") or "<<" not in command:
        return []
    lines = command.splitlines()
    if len(lines) < 3:
        return []
    marker = lines[0].rsplit("<<", 1)[-1].strip().strip("'\"")
    if not marker or lines[-1] != marker:
        return []

    body = lines[1:-1]
    issues = []
    quoted_marker = (f"'{marker}'", f'"{marker}"')
    if any(line.strip() in quoted_marker for line in body):
        issues.append(
            f"The final {marker} must be alone, without quotes. Remove the extra quoted {marker} line."
        )
        body = [line for line in body if line.strip() not in quoted_marker]
    try:
        documents = list(yaml.safe_load_all("\n".join(body)))
    except yaml.YAMLError as exc:
        location = getattr(exc, "problem_mark", None)
        where = f" near YAML line {location.line + 1}" if location else ""
        issues.append(f"The manifest has invalid YAML{where}. Check indentation and `key: value` pairs.")
        return issues
    if not documents or any(not isinstance(doc, dict) for doc in documents):
        issues.append("The YAML must contain a Kubernetes object with `apiVersion`, `kind`, and `metadata`.")
        return issues

    for document in documents:
        if document.get("kind") != "Pod":
            continue
        spec = document.get("spec") or {}
        if not isinstance(spec, dict):
            continue
        misplaced_resources = "requests" in spec or "limits" in spec or "resources" in spec
        if misplaced_resources:
            issues.append("Put `resources:`, then `requests:` and `limits:`, inside the container entry under `spec.containers`.")
        containers = spec.get("containers") or []
        if not isinstance(containers, list):
            continue
        for container in containers:
            if not isinstance(container, dict):
                continue
            resources = container.get("resources") or {}
            if not isinstance(resources, dict):
                continue
            for check in ([] if misplaced_resources else practice.get("validation", {}).get("checks", [])):
                path = re.search(r"\.spec\.containers\[0\]\.resources\.(requests|limits)\.(cpu|memory)", check.get("command", ""))
                if not path:
                    continue
                section, resource = path.groups()
                expected = check.get("expected_equals")
                values = resources.get(section) or {}
                if not isinstance(values, dict):
                    continue
                actual = values.get(resource)
                if expected is not None and str(actual) != str(expected):
                    current = "missing" if actual is None else str(actual)
                    issues.append(f"This exercise asks for {section}.{resource}: {expected}; your YAML has {current}.")
    return issues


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
    if validation.get("require_hint_command") and command.strip() != practice.get("command_hint", "").strip():
        return ValidationResult(False, "Run the command shown for this exercise")
    required = validation.get("required_command_prefix")
    if required:
        first_line = command.splitlines()[0] if command else ""
        has_heredoc = bool(validation.get("allow_heredoc") and len(command.splitlines()) > 2)
        if has_heredoc:
            marker = first_line.rsplit("<<", 1)[-1].strip().strip("'\"")
            if not marker or command.splitlines()[-1] != marker:
                return ValidationResult(False, "Finish the YAML input with its closing marker")
        try:
            actual_parts = shlex.split(first_line if has_heredoc else command)
            required_parts = shlex.split(required)
        except ValueError:
            return ValidationResult(False, "Command has invalid quoting")
        checked_line = first_line if has_heredoc else command
        if has_heredoc:
            checked_line = first_line.split("<<", 1)[0]
        if (not required_parts or actual_parts[:len(required_parts)] != required_parts
                or (validation.get("required_extra_argument") and (
                    len(actual_parts) <= len(required_parts)
                    or actual_parts[len(required_parts)].startswith("<")))
                or has_shell_operator(checked_line)):
            return ValidationResult(False, f"Run the requested command: {required}")

    if validation.get("check_cluster_state") or validation.get("type") in {"resource_state", "resource_absent"}:
        checked = validate_from_spec(validation)
        if validation.get("type") == "resource_state":
            deadline = time.monotonic() + min(validation.get("timeout", 30), 60)
            while not checked.success and time.monotonic() < deadline:
                time.sleep(2)
                checked = validate_from_spec(validation)
        if not checked.success:
            return checked
        output = checked.output
    else:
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
