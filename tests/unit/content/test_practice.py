"""Command practice must demonstrate the command being taught."""

from unittest.mock import patch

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


def test_created_resource_is_checked_independently_of_creation_output():
    practice = load_chapter(19)["command_practice"][0]
    command = practice["command_hint"]
    with patch("kubepath.content.practice.validate_from_spec") as check:
        check.return_value = ValidationResult(True, "Found", "data:\n  DB_HOST: localhost")
        assert grade_practice_attempt(
            practice, command, ValidationResult(True, "Created", "configmap/db-config created"),
        ).success
        assert not grade_practice_attempt(
            practice, "echo DB_HOST", ValidationResult(True, "OK", "DB_HOST"),
        ).success
        check.assert_called_once()


def test_heredoc_practice_requires_apply_and_cluster_evidence():
    practice = load_chapter(35)["command_practice"][0]
    command = practice["command_hint"].strip()
    with patch("kubepath.content.practice.validate_from_spec") as check:
        check.return_value = ValidationResult(True, "Found", "{'httpGet': {'path': '/'}}")
        assert grade_practice_attempt(
            practice, command, ValidationResult(True, "Created", "pod/liveness-pod created"),
        ).success
        assert not grade_practice_attempt(
            practice, "echo httpGet", ValidationResult(True, "OK", "httpGet"),
        ).success
        check.assert_called_once()
