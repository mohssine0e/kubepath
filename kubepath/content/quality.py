"""Static content audit for Kubepath chapters and solution checks."""

import argparse
import shlex
from dataclasses import dataclass
import yaml

from kubepath.content.loader import get_available_chapters, load_chapter
from kubepath.quiz.engine import QuizEngine


@dataclass(frozen=True)
class ContentIssue:
    chapter: int
    item: str
    message: str


def _check_validation(chapter: int, item: str, spec: dict) -> list[ContentIssue]:
    kind = spec.get("type")
    if kind in {"all_of", "any_of"}:
        checks = spec.get("checks", [])
        if not checks:
            return [ContentIssue(chapter, item, f"{kind} has no checks")]
        return [issue for check in checks for issue in _check_validation(chapter, item, check)]
    if kind == "history_output":
        if not spec.get("command_prefix") or not spec.get("expected_contains"):
            return [ContentIssue(chapter, item, "history_output needs a command and expected evidence")]
        return []
    if kind == "history_command":
        if not spec.get("command_prefix"):
            return [ContentIssue(chapter, item, "history_command needs a command")]
        return []
    if kind != "command_output":
        return []

    issues = []
    if not any(spec.get(key) for key in (
        "expected_contains", "expected_equals", "expected_nonempty",
        "expected_not_equals", "expected_min_int",
    )):
        issues.append(ContentIssue(chapter, item, "command_output has no positive outcome check"))
    command = spec.get("command", "")
    try:
        tokens = shlex.split(command)
    except ValueError:
        return [*issues, ContentIssue(chapter, item, "validation command has invalid quoting")]
    if any(token in {"|", "||", "&&", ";", ">"} or token.startswith("2>") for token in tokens):
        issues.append(ContentIssue(chapter, item, "validation command contains shell syntax but runs without a shell"))
    return issues


def _check_starter_manifest(chapter: int, item: str, manifest: str) -> list[ContentIssue]:
    """Catch common starter fixtures that Kubernetes rejects before a learner can start."""
    issues = []
    try:
        resources = [resource for resource in yaml.safe_load_all(manifest)
                     if isinstance(resource, dict)]
        namespaces = {resource.get("metadata", {}).get("name"): index
                      for index, resource in enumerate(resources)
                      if resource.get("kind") == "Namespace"}
        accounts = {(resource.get("metadata", {}).get("namespace", "default"),
                     resource.get("metadata", {}).get("name")): index
                    for index, resource in enumerate(resources)
                    if resource.get("kind") == "ServiceAccount"}
        for index, resource in enumerate(resources):
            if not isinstance(resource, dict):
                continue
            metadata = resource.get("metadata", {})
            resource_namespace = metadata.get("namespace", "default")
            if (resource.get("kind") != "Namespace"
                    and resource_namespace in namespaces
                    and index < namespaces[resource_namespace]):
                issues.append(ContentIssue(chapter, item, "Namespace appears after a dependent resource"))
            if resource.get("kind") == "Pod":
                account = resource.get("spec", {}).get("serviceAccountName")
                if account and (resource_namespace, account) in accounts and index < accounts[(resource_namespace, account)]:
                    issues.append(ContentIssue(chapter, item, "ServiceAccount appears after its Pod"))
            if resource.get("kind") in {"Deployment", "StatefulSet", "DaemonSet", "ReplicaSet"}:
                if resource.get("apiVersion") != "apps/v1":
                    issues.append(ContentIssue(chapter, item, "workload starter uses an invalid API version"))
            if resource.get("kind") != "Pod":
                continue
            if resource.get("apiVersion") != "v1":
                issues.append(ContentIssue(chapter, item, "Pod starter uses an invalid API version"))
            containers = resource.get("spec", {}).get("containers", [])
            if not containers or any(
                not isinstance(container, dict) or not container.get("image")
                for container in containers
            ):
                issues.append(ContentIssue(chapter, item, "Pod starter has a container without an image"))
    except yaml.YAMLError:
        issues.append(ContentIssue(chapter, item, "scenario manifest is invalid YAML"))
    return issues


def audit_content() -> list[ContentIssue]:
    """Find structural and known semantic defects without touching learner data."""
    issues = []
    for number in get_available_chapters():
        chapter = load_chapter(number)
        if chapter["chapter"]["number"] != number:
            issues.append(ContentIssue(number, "chapter", "chapter number differs from filename"))
        for section in ("command_practice", "scenarios"):
            seen = set()
            for item in chapter.get(section, []):
                identifier = item.get("id", "")
                if not identifier or identifier in seen:
                    issues.append(ContentIssue(number, section, "missing or duplicate item id"))
                seen.add(identifier)
                if section == "scenarios":
                    issues.extend(_check_validation(number, identifier, item.get("solution_validation", {})))
                    issues.extend(_check_starter_manifest(number, identifier, item.get("manifest", "")))
                    setup = item.get("helm_setup")
                    if setup and (not setup.get("release") or not setup.get("images") or item.get("manifest")):
                        issues.append(ContentIssue(number, identifier, "Helm fixture needs a release, images, and no manifest"))
                    for resource in item.get("cleanup_resources", []):
                        if not resource.get("kind") or not resource.get("name"):
                            issues.append(ContentIssue(number, identifier, "cleanup resource needs kind and name"))
        engine = QuizEngine(number, chapter.get("quiz", {}))
        for index, question in enumerate(chapter.get("quiz", {}).get("questions", []), 1):
            if question.get("type") == "command_challenge":
                alternatives = question.get("alternatives", [])
                if not alternatives or any(
                    not engine._validate_command_challenge(question, answer) for answer in alternatives
                ):
                    issues.append(ContentIssue(number, f"quiz-{index}", "command alternatives are missing or rejected"))
    return issues


def main() -> None:
    parser = argparse.ArgumentParser(description="Audit Kubepath chapter content")
    parser.add_argument("--strict", action="store_true", help="Return nonzero while issues remain")
    args = parser.parse_args()
    issues = audit_content()
    for issue in issues:
        print(f"Chapter {issue.chapter} {issue.item}: {issue.message}")
    print(f"{len(issues)} content issue(s) found")
    if args.strict and issues:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
