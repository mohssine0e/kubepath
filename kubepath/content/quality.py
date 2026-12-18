"""Static content audit for Kubepath chapters and solution checks."""

import argparse
import shlex
from dataclasses import dataclass
import yaml

from kubepath.content.loader import get_available_chapters, load_chapter, load_modules
from kubepath.k8s.validator import has_shell_operator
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
    if not ("expected_equals" in spec or any(spec.get(key) for key in (
        "expected_contains", "expected_nonempty", "expected_not_equals", "expected_min_int",
    ))):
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
                containers = resource.get("spec", {}).get("template", {}).get("spec", {}).get("containers", [])
                if not containers or any(
                    not isinstance(container, dict) or not container.get("image")
                    for container in containers
                ):
                    issues.append(ContentIssue(chapter, item, "workload starter has a container without an image"))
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


def _check_practice(chapter: int, item: str, practice: dict) -> list[ContentIssue]:
    spec = practice.get("validation", {})
    issues = []
    if not spec.get("required_command_prefix") and not spec.get("require_hint_command"):
        issues.append(ContentIssue(chapter, item, "practice needs a learner command check"))
    hint = practice.get("command_hint", "")
    if spec.get("required_command_prefix") and not spec.get("allow_heredoc"):
        # Placeholders are instructional and must be filled in by the learner.
        if not ("<" in hint and ">" in hint) and has_shell_operator(hint):
            issues.append(ContentIssue(chapter, item, "displayed command is rejected by its command gate"))
    if spec.get("allow_heredoc"):
        if not spec.get("required_command_prefix") or "<<" not in hint or not hint.rstrip().endswith("EOF"):
            issues.append(ContentIssue(chapter, item, "heredoc practice needs a command check and closing EOF"))
    if spec.get("type") == "resource_absent" and not spec.get("resource"):
        issues.append(ContentIssue(chapter, item, "resource_absent needs a resource"))
    if spec.get("check_cluster_state"):
        issues.extend(_check_validation(chapter, item, spec))
    return issues


def audit_content() -> list[ContentIssue]:
    """Find structural and known semantic defects without touching learner data."""
    issues = []
    for number in get_available_chapters():
        chapter = load_chapter(number)
        if chapter["chapter"]["number"] != number:
            issues.append(ContentIssue(number, "chapter", "chapter number differs from filename"))
        if not chapter["chapter"].get("objectives"):
            issues.append(ContentIssue(number, "chapter", "chapter needs objectives"))
        if chapter["chapter"].get("priority") not in {"essential", "important", "optional"}:
            issues.append(ContentIssue(number, "chapter", "chapter needs a valid priority"))
        if number > 1 and not chapter["chapter"].get("prerequisites"):
            issues.append(ContentIssue(number, "chapter", "chapter needs prerequisites"))
        recall = chapter.get("recall", {})
        if not recall.get("questions"):
            issues.append(ContentIssue(number, "recall", "chapter needs authored recall questions"))
        if not recall.get("explain"):
            issues.append(ContentIssue(number, "recall", "chapter needs an explain prompt"))
        for section in ("command_practice", "scenarios"):
            seen = set()
            for item in chapter.get(section, []):
                identifier = item.get("id", "")
                if not identifier or identifier in seen:
                    issues.append(ContentIssue(number, section, "missing or duplicate item id"))
                seen.add(identifier)
                if section == "command_practice":
                    issues.extend(_check_practice(number, identifier, item))
                    if not item.get("hint"):
                        issues.append(ContentIssue(number, identifier, "practice needs a hint"))
                    hint_command = item.get("command_hint", "")
                    instruction_text = (item.get("title", "") + " " + item.get("instructions", "")).lower()
                    # Require names that the command gate enforces to be visible in the task text.
                    import re as _re
                    resource_names = set(_re.findall(r"\b(?:services?account|serviceaccount|configmap|secret|pod|deployment|job|namespace)\s+([a-z][a-z0-9-]{2,})\b", hint_command.lower()))
                    resource_names |= set(_re.findall(r"(?:--image(?:=)?\s*)?\b([a-z][a-z0-9-]*-(?:pod|sa|svc))\b", hint_command.lower()))
                    ignore_names = {"metadata", "spec", "name", "image", "containers", "container", "generic", "default", "serviceaccount", "app", "redis", "pods"}
                    missing_names = [name for name in sorted(resource_names)
                                     if name not in instruction_text and name not in ignore_names]
                    if missing_names and (item.get("validation", {}).get("required_command_prefix") or item.get("validation", {}).get("require_hint_command")):
                        issues.append(ContentIssue(number, identifier, f"practice command requires named resource(s) not stated in instructions: {', '.join(missing_names)}"))
                if section == "scenarios":
                    debrief = item.get("debrief", {})
                    if not isinstance(debrief, dict) or not debrief.get("cause") or not debrief.get("fix"):
                        issues.append(ContentIssue(number, identifier, "scenario needs debrief cause and fix"))
                    issues.extend(_check_validation(number, identifier, item.get("solution_validation", {})))
                    issues.extend(_check_starter_manifest(number, identifier, item.get("manifest", "")))
                    setup = item.get("helm_setup")
                    if setup and (not setup.get("release") or not setup.get("images") or item.get("manifest")):
                        issues.append(ContentIssue(number, identifier, "Helm fixture needs a release, images, and no manifest"))
                    for resource in item.get("cleanup_resources", []):
                        if not resource.get("kind") or not resource.get("name"):
                            issues.append(ContentIssue(number, identifier, "cleanup resource needs kind and name"))
        engine = QuizEngine(number, chapter.get("quiz", {}))
        questions = chapter.get("quiz", {}).get("questions", [])
        if questions and questions[-1].get("difficulty") != "transfer":
            issues.append(ContentIssue(number, "quiz", "quiz needs a final transfer question"))
        for index, question in enumerate(questions, 1):
            difficulty = question.get("difficulty")
            if difficulty not in {None, "foundation", "application", "transfer"}:
                issues.append(ContentIssue(number, f"quiz-{index}", "unknown difficulty label"))
            if not question.get("hint"):
                issues.append(ContentIssue(number, f"quiz-{index}", "question needs a hint"))
            if not question.get("retry_hint"):
                issues.append(ContentIssue(number, f"quiz-{index}", "question needs a retry hint"))
            authored_concept = question.get("review_concept")
            if authored_concept is not None and (
                type(authored_concept) is not int
                or not 1 <= authored_concept <= len(chapter.get("concepts", []))
            ):
                issues.append(ContentIssue(number, f"quiz-{index}", "review_concept must name an existing concept number"))
            authored_scenario = question.get("review_scenario")
            if authored_scenario is not None and authored_scenario not in {
                item.get("id") for item in chapter.get("scenarios", [])
            }:
                issues.append(ContentIssue(number, f"quiz-{index}", "review_scenario must name an existing scenario ID"))
            if question.get("type") == "command_challenge":
                alternatives = question.get("alternatives", [])
                if not alternatives or any(
                    not engine._validate_command_challenge(question, answer) for answer in alternatives
                ):
                    issues.append(ContentIssue(number, f"quiz-{index}", "command alternatives are missing or rejected"))
    for module in load_modules():
        module_id = module.get("id")
        item = f"module-{module_id}"
        circuit = module.get("review_scenarios", [])
        if len(circuit) < 2:
            issues.append(ContentIssue(0, item, "module review needs at least two scenarios"))
        seen = set()
        for reference in circuit:
            if not isinstance(reference, list) or len(reference) != 2:
                issues.append(ContentIssue(0, item, "review reference needs chapter and scenario ID"))
                continue
            chapter_number, scenario_id = reference
            if not isinstance(chapter_number, int) or chapter_number not in module.get("chapters", []):
                issues.append(ContentIssue(0, item, "review scenario chapter is outside the module"))
                continue
            if not isinstance(scenario_id, str):
                issues.append(ContentIssue(0, item, "review scenario ID must be text"))
                continue
            key = (chapter_number, scenario_id)
            if key in seen:
                issues.append(ContentIssue(0, item, "duplicate review scenario"))
            seen.add(key)
            if scenario_id not in {scenario.get("id") for scenario in load_chapter(chapter_number).get("scenarios", [])}:
                issues.append(ContentIssue(0, item, "review scenario ID does not exist"))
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
