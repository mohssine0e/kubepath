"""Command practice must demonstrate the command being taught."""

from kubepath.content.loader import load_chapter
from kubepath.content.practice import grade_practice_attempt, prepare_practice
from kubepath.k8s.validator import ValidationResult


def test_helm_practice_rejects_unrelated_output_and_shell_spoof():
    practice = prepare_practice(load_chapter(32)["command_practice"][1])
    output = ValidationResult(True, "OK", "1 chart(s) linted, 0 chart(s) failed")

    assert "{helm_chart}" not in practice["command_hint"]
    assert not grade_practice_attempt(practice, "echo '0 chart(s) failed'", output).success
    assert not grade_practice_attempt(
        practice, practice["command_hint"] + " && echo fake", output,
    ).success
    assert grade_practice_attempt(practice, practice["command_hint"], output).success


def test_helm_practice_requires_actual_expected_output():
    practice = prepare_practice(load_chapter(32)["command_practice"][2])
    command = practice["command_hint"]
    assert not grade_practice_attempt(practice, command, ValidationResult(True, "OK", "")).success
    assert grade_practice_attempt(
        practice, command,
        ValidationResult(True, "OK", 'image: "nginx:1.27-alpine"'),
    ).success
