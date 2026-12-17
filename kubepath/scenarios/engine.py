"""Core scenario engine for debugging challenges."""

import json
import time
import shlex
import subprocess
import tempfile
from pathlib import Path
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional

import yaml

from kubepath.k8s.deployer import (
    DeployedResource,
    DeploymentResult,
    deploy_manifest,
    parse_manifest_resources,
)
from kubepath.k8s.namespace import get_default_namespace
from kubepath.k8s.validator import (
    ValidationResult,
    execute_command,
    validate_from_spec,
    validate_resource_exists,
    has_shell_operator,
)
from kubepath.scenarios.cleanup import CleanupManager
from kubepath.scenarios.hints import HintManager
from kubepath.scenarios.history import CommandHistory
from kubepath.ai.gemini import GeminiClient, GeminiHint, get_gemini_client


def has_yaml_content(manifest: str) -> bool:
    """Check if manifest has actual YAML content (not just comments).

    Args:
        manifest: YAML manifest string.

    Returns:
        True if the manifest contains actual YAML documents with content.
    """
    if not manifest or not manifest.strip():
        return False

    try:
        docs = list(yaml.safe_load_all(manifest))
        return any(doc is not None for doc in docs)
    except yaml.YAMLError:
        return False


class ScenarioState(Enum):
    """Current state of a scenario."""

    NOT_STARTED = "not_started"
    DEPLOYING = "deploying"
    ACTIVE = "active"  # Learner is investigating
    VALIDATING = "validating"
    COMPLETED = "completed"
    FAILED = "failed"
    SKIPPED = "skipped"


@dataclass
class ScenarioResult:
    """Result of completing a scenario."""

    scenario_id: str
    success: bool
    points_earned: int
    max_points: int
    hints_used: int
    ai_hints_used: int
    hint_penalty: int
    commands_executed: int


@dataclass
class ScenarioContext:
    """Runtime context for an active scenario."""

    scenario_id: str
    title: str
    description: str
    manifest: str
    solution_validation: Dict[str, Any]
    base_points: int
    hint_penalty: int

    state: ScenarioState = ScenarioState.NOT_STARTED
    deployed_resources: List[DeployedResource] = field(default_factory=list)
    hint_manager: Optional[HintManager] = None
    command_history: Optional[CommandHistory] = None
    cleanup_manager: Optional[CleanupManager] = None
    helm_release: Optional[str] = None
    helm_namespace: str = "default"


class ScenarioEngine:
    """Orchestrates scenario deployment, validation, and cleanup.

    The main orchestrator for debugging scenarios. Handles:
    - Deploying broken manifests to the cluster
    - Executing learner commands
    - Validating solutions
    - Managing hints (static and AI)
    - Cleanup of deployed resources

    Example:
        engine = ScenarioEngine()
        result = engine.start_scenario(scenario_dict)
        if result.success:
            # Scenario is active, learner can investigate
            cmd_result = engine.execute_learner_command("kubectl get pods")
            # ...
            validation = engine.validate_solution()
            if validation.success:
                score = engine.calculate_score()
            engine.cleanup()
    """

    def __init__(
        self,
        gemini_client: Optional[GeminiClient] = None,
    ):
        """Initialize the scenario engine.

        Args:
            gemini_client: Optional Gemini client for AI hints.
        """
        self.gemini_client = gemini_client
        self.current_context: Optional[ScenarioContext] = None

    def _cleanup_stale_manifest_resources(self, scenario: Dict[str, Any]) -> None:
        """Remove leftover resources from an interrupted attempt of this lab.

        Only resources declared in the scenario manifest that carry kubectl's
        last-applied annotation are removed. Unknown pre-existing resources are
        left alone so the deployer can refuse them safely.
        """
        scenario_namespace = scenario.get("namespace") or get_default_namespace()
        manifest = self._apply_work_namespace(scenario.get("manifest", ""), scenario_namespace)
        if not has_yaml_content(manifest):
            return
        for resource in parse_manifest_resources(manifest):
            if resource.kind == "Namespace":
                continue
            namespace = resource.namespace
            try:
                lookup = subprocess.run(
                    ["kubectl", "get", resource.kind, resource.name, "-n", namespace, "-o", "json"],
                    capture_output=True, text=True, timeout=30,
                )
                if lookup.returncode != 0:
                    continue
                live = json.loads(lookup.stdout)
                annotations = live.get("metadata", {}).get("annotations", {}) or {}
                if "kubectl.kubernetes.io/last-applied-configuration" not in annotations:
                    continue
                subprocess.run(
                    ["kubectl", "delete", resource.kind, resource.name, "-n", namespace,
                     "--ignore-not-found", "--wait=true"],
                    capture_output=True, text=True, timeout=60,
                )
            except (subprocess.TimeoutExpired, FileNotFoundError, OSError, ValueError, json.JSONDecodeError):
                continue

    @staticmethod
    def _apply_work_namespace(manifest: str, namespace: str) -> str:
        """Place default-namespace scenario resources into the lab namespace."""
        if namespace == "default" or not manifest.strip():
            return manifest
        try:
            documents = list(yaml.safe_load_all(manifest))

            def visit(node: Any) -> None:
                if isinstance(node, dict):
                    for key, value in node.items():
                        if key == "namespace" and (value in (None, "", "default")):
                            node[key] = namespace
                        else:
                            visit(value)
                elif isinstance(node, list):
                    for value in node:
                        visit(value)

            for document in documents:
                if not isinstance(document, dict):
                    continue
                if document.get("kind") == "Namespace":
                    continue
                meta = document.setdefault("metadata", {})
                if isinstance(meta, dict) and meta.get("namespace") in (None, "", "default"):
                    meta["namespace"] = namespace
                visit(document)
            return yaml.safe_dump_all([doc for doc in documents if doc is not None], sort_keys=False)
        except yaml.YAMLError:
            return manifest

    @staticmethod
    def _ensure_pull_policy(manifest: str) -> str:
        """Prefer locally loaded images on kind while preserving broken-image labs."""
        if not manifest.strip():
            return manifest
        try:
            documents = list(yaml.safe_load_all(manifest))

            def visit(node: Any) -> None:
                if isinstance(node, dict):
                    if ("image" in node and isinstance(node["image"], str)
                            and "name" in node and "imagePullPolicy" not in node):
                        node["imagePullPolicy"] = "IfNotPresent"
                    for value in node.values():
                        visit(value)
                elif isinstance(node, list):
                    for value in node:
                        visit(value)

            for document in documents:
                visit(document)
            if all(document is None for document in documents):
                return manifest
            return yaml.safe_dump_all([doc for doc in documents if doc is not None], sort_keys=False)
        except yaml.YAMLError:
            return manifest

    @staticmethod
    def _is_intentionally_broken_image(image: str) -> bool:
        lowered = image.lower()
        return (
            "ngnix" in lowered
            or "not-a-real-tag" in lowered
            or lowered.startswith("my-private-registry.com/")
        )

    @staticmethod
    def _collect_images(manifest: str) -> set[str]:
        images: set[str] = set()

        def visit(node: Any) -> None:
            if isinstance(node, dict):
                image = node.get("image")
                if isinstance(image, str) and image.strip() and "name" in node:
                    images.add(image.strip())
                for value in node.values():
                    visit(value)
            elif isinstance(node, list):
                for value in node:
                    visit(value)

        try:
            for document in yaml.safe_load_all(manifest):
                visit(document)
        except yaml.YAMLError:
            pass
        return images

    def start_scenario(
        self,
        scenario: Dict[str, Any],
        resume_existing: bool = False,
        fresh: bool = False,
        preload_images: bool = False,
    ) -> ValidationResult:
        """Start a new scenario.

        Deploys the broken manifest and sets up tracking.

        Args:
            scenario: Scenario dict from chapter YAML with keys:
                - id: Unique scenario identifier
                - title: Display title
                - description: Problem description
                - manifest: YAML manifest to deploy
                - hints: List of hint strings
                - solution_validation: Validation spec dict
                - points: Base points (default 25)
                - hint_penalty: Points per hint (default 5)
            fresh: Remove leftover Kubepath-created resources from an
                interrupted attempt before deploying the starter again.

        Returns:
            ValidationResult indicating if deployment succeeded.
        """
        # Create context
        self.current_context = ScenarioContext(
            scenario_id=scenario["id"],
            title=scenario["title"],
            description=scenario.get("description", ""),
            manifest=scenario.get("manifest", ""),
            solution_validation=scenario.get("solution_validation", {}),
            base_points=scenario.get("points", 25),
            hint_penalty=scenario.get("hint_penalty", 5),
        )

        # Initialize managers
        hints = scenario.get("hints", [])
        self.current_context.hint_manager = HintManager(
            hints=hints,
            hint_penalty=scenario.get("hint_penalty", 5),
            ai_hint_penalty=scenario.get("ai_hint_penalty", 2),
        )
        self.current_context.command_history = CommandHistory()
        self.current_context.cleanup_manager = CleanupManager()

        # A learner-created resource must not overwrite or later remove an
        # unrelated resource already present in the selected namespace.
        work_namespace = scenario.get("namespace") or get_default_namespace()
        for resource in scenario.get("cleanup_resources", []):
            namespace = resource.get("namespace") or work_namespace
            if namespace == "default":
                namespace = work_namespace
            target = f"{resource['kind'].lower()}/{resource['name']}"
            if validate_resource_exists(target, namespace=namespace).success:
                self.current_context.state = ScenarioState.FAILED
                return ValidationResult(
                    False,
                    f"{target} already exists in namespace {namespace}; use a clean practice cluster",
                )

        def track_learner_resources() -> None:
            for resource in scenario.get("cleanup_resources", []):
                self.current_context.cleanup_manager.register([
                    DeployedResource(
                        kind=resource["kind"],
                        name=resource["name"],
                        namespace=(work_namespace if (resource.get("namespace") in (None, "", "default")) else resource.get("namespace")),
                    )
                ])

        # Check if there's a manifest to deploy (actual YAML content, not just comments)
        work_namespace = scenario.get("namespace") or get_default_namespace()
        manifest = self._apply_work_namespace(scenario.get("manifest", ""), work_namespace)
        if not has_yaml_content(manifest):
            # No manifest or only comments - just activate for investigation scenarios
            track_learner_resources()
            if scenario.get("helm_setup"):
                return self._start_helm_fixture(scenario["helm_setup"], fresh=fresh)
            self.current_context.state = ScenarioState.ACTIVE
            return ValidationResult(
                success=True,
                message="Scenario started (no manifest to deploy)",
                output="",
            )

        # Deploy the broken manifest
        self.current_context.state = ScenarioState.DEPLOYING

        if fresh:
            self._cleanup_stale_manifest_resources(scenario)

        if preload_images or scenario.get("preload_kind_images"):
            image_result = self._preload_kind_images(manifest)
            if not image_result.success:
                self.current_context.state = ScenarioState.FAILED
                return image_result
            manifest = self._ensure_pull_policy(manifest)

        deploy_result = deploy_manifest(
            manifest_yaml=manifest,
            namespace=work_namespace,
            resume_existing=resume_existing,
            migrate_existing_pods=scenario.get("migrate_existing_pods", False),
        )

        if deploy_result.success:
            self.current_context.deployed_resources = deploy_result.resources
            self.current_context.cleanup_manager.register(deploy_result.resources)
            track_learner_resources()
            self.current_context.state = ScenarioState.ACTIVE

            return ValidationResult(
                success=True,
                message=deploy_result.message,
                output=deploy_result.output,
            )
        else:
            self.current_context.state = ScenarioState.FAILED

            # Improve error message for kubectl PATH issues
            message = deploy_result.message
            if message.lower().startswith("kubectl not found"):
                message = (
                    "kubectl not found. If you just installed kubectl, "
                    "close this terminal and open a new one to update your PATH."
                )

            return ValidationResult(
                success=False,
                message=message,
                output=deploy_result.output,
            )

    def _preload_kind_images(self, manifest: str) -> ValidationResult:
        """Load a scenario's images into kind when its node cannot reach a registry."""
        try:
            context = subprocess.run(
                ["kubectl", "config", "current-context"], capture_output=True,
                text=True, timeout=10,
            )
            if context.returncode != 0 or not context.stdout.strip().startswith("kind-"):
                return ValidationResult(True, "Image preparation not needed")
            cluster = context.stdout.strip()[len("kind-"):]
            images = self._collect_images(manifest)
            for image in list(images):
                if self._is_intentionally_broken_image(image):
                    images.discard(image)
                    if image.lower().startswith("ngnix"):
                        images.add("nginx:1.21" if "1.21" in image else "nginx")
            if any("not-a-real-tag" in value.lower() for value in self._collect_images(manifest)):
                images.add("nginx")
            node_name = f"{cluster}-control-plane"
            node_images: set[str] = set()
            try:
                listed = subprocess.run(
                    ["docker", "exec", node_name, "ctr", "-n", "k8s.io", "images", "ls", "-q"],
                    capture_output=True, text=True, timeout=15,
                )
                if listed.returncode == 0:
                    node_images = {line.strip() for line in listed.stdout.splitlines() if line.strip()}
            except (subprocess.TimeoutExpired, FileNotFoundError, OSError):
                node_images = set()

            def node_ref(image: str) -> str:
                if image.startswith("docker.io/"):
                    return image
                name = image
                tag = "latest"
                last = name.rsplit("/", 1)[-1]
                if ":" in last:
                    name, tag = name.rsplit(":", 1)
                if "/" not in name:
                    name = f"library/{name}"
                return f"docker.io/{name}:{tag}"

            node_aliases = {
                "postgres:13": ["postgres:17", "postgres:16-alpine"],
                "nginx:1.21": ["nginx:latest", "nginx:alpine"],
                "nginx:1.27-alpine": ["nginx:alpine", "nginx:latest"],
                "nginx:latest": ["nginx:alpine"],
                "nginx": ["nginx:alpine"],
            }
            for image in sorted(images):
                if node_ref(image) in node_images:
                    continue
                for source in node_aliases.get(image.lower(), []):
                    if node_ref(source) in node_images:
                        tagged = subprocess.run(
                            ["docker", "exec", node_name, "ctr", "-n", "k8s.io", "images", "tag",
                             node_ref(source), node_ref(image)],
                            capture_output=True, text=True, timeout=15,
                        )
                        if tagged.returncode == 0:
                            node_images.add(node_ref(image))
                            break
                if node_ref(image) in node_images:
                    continue
                cached = subprocess.run(
                    ["docker", "image", "inspect", image], capture_output=True,
                    text=True, timeout=15,
                )
                if cached.returncode != 0:
                    aliases = ["nginx:alpine", "nginx:1.27-alpine"] if image.lower().startswith("nginx") else (
                        ["postgres:17", "postgres:16-alpine"] if image.lower().startswith("postgres") else []
                    )
                    aliased = False
                    for alias in aliases:
                        if subprocess.run(["docker", "image", "inspect", alias], capture_output=True, text=True).returncode == 0:
                            if subprocess.run(["docker", "tag", alias, image], capture_output=True, text=True).returncode == 0:
                                aliased = True
                                break
                    if not aliased:
                        pulled = subprocess.run(
                            ["docker", "pull", image], capture_output=True,
                            text=True, timeout=180,
                        )
                        if pulled.returncode != 0:
                            return ValidationResult(False, f"Could not download {image} for kind: {pulled.stderr.strip()}")
                loaded = subprocess.run(
                    ["kind", "load", "docker-image", image, "--name", cluster],
                    capture_output=True, text=True, timeout=180,
                )
                if loaded.returncode != 0:
                    inspected = subprocess.run(
                        ["docker", "image", "inspect", image,
                         "--format", "{{.Os}}/{{.Architecture}}"],
                        capture_output=True, text=True, timeout=15,
                    )
                    platform = inspected.stdout.strip()
                    if inspected.returncode != 0 or "/" not in platform:
                        return ValidationResult(False, f"Could not inspect {image} after kind import failed: {inspected.stderr.strip()}")
                    archive_path = None
                    try:
                        with tempfile.NamedTemporaryFile(suffix=".tar", delete=False) as archive:
                            archive_path = archive.name
                        saved = subprocess.run(
                            ["docker", "image", "save", "--platform", platform,
                             "--output", archive_path, image],
                            capture_output=True, text=True, timeout=180,
                        )
                        if saved.returncode != 0:
                            return ValidationResult(False, f"Could not export {image} for kind: {saved.stderr.strip()}")
                        loaded = subprocess.run(
                            ["kind", "load", "image-archive", archive_path,
                             "--name", cluster],
                            capture_output=True, text=True, timeout=180,
                        )
                        if loaded.returncode != 0:
                            return ValidationResult(False, f"Could not load {image} into kind: {loaded.stderr.strip()}")
                    finally:
                        if archive_path:
                            Path(archive_path).unlink(missing_ok=True)
            return ValidationResult(True, "Images ready in kind")
        except (FileNotFoundError, subprocess.TimeoutExpired, OSError, yaml.YAMLError) as exc:
            return ValidationResult(False, f"Could not prepare kind images: {exc}")

    def _start_helm_fixture(self, setup: Dict[str, Any], fresh: bool = False) -> ValidationResult:
        """Create a local-chart release with known revision history."""
        release = setup["release"]
        namespace = setup.get("namespace") or get_default_namespace()
        if namespace == "default":
            namespace = get_default_namespace()
        images = setup["images"]
        chart = Path(__file__).resolve().parents[1] / "data" / "fixtures" / "helm-nginx"
        if not chart.is_dir() or not images:
            return ValidationResult(False, "Chapter 32 Helm fixture is missing or incomplete")
        try:
            existing = subprocess.run(
                ["helm", "status", release, "--namespace", namespace],
                capture_output=True, text=True, timeout=30,
            )
            if existing.returncode == 0:
                if not fresh:
                    self.current_context.state = ScenarioState.FAILED
                    return ValidationResult(False, f"Helm release {release} already exists; use a clean practice cluster")
                removed_stale = subprocess.run(
                    ["helm", "uninstall", release, "--namespace", namespace],
                    capture_output=True, text=True, timeout=60,
                )
                if removed_stale.returncode != 0:
                    self.current_context.state = ScenarioState.FAILED
                    return ValidationResult(False, f"Could not remove stale Helm release {release}: {removed_stale.stderr.strip()}")
            for index, image in enumerate(images):
                action = "install" if index == 0 else "upgrade"
                command = ["helm", action, release, str(chart), "--namespace", namespace,
                           "--set-string", f"image={image}"]
                result = subprocess.run(command, capture_output=True, text=True, timeout=60)
                if result.returncode != 0:
                    self.current_context.state = ScenarioState.FAILED
                    subprocess.run(["helm", "uninstall", release, "--namespace", namespace],
                                   capture_output=True, text=True, timeout=30)
                    self.current_context.helm_release = None
                    return ValidationResult(False, f"Helm fixture setup failed: {result.stderr.strip()}")
                self.current_context.helm_release = release
                self.current_context.helm_namespace = namespace
        except (FileNotFoundError, subprocess.TimeoutExpired, OSError) as error:
            self.current_context.state = ScenarioState.FAILED
            if self.current_context.helm_release:
                self.cleanup()
            return ValidationResult(False, f"Helm fixture setup failed: {error}")
        self.current_context.state = ScenarioState.ACTIVE
        return ValidationResult(True, f"Helm release {release} is ready. Local chart: {chart}")

    def execute_learner_command(self, command: str) -> ValidationResult:
        """Execute a command typed by the learner.

        Records the command in history for AI context.

        Args:
            command: The kubectl (or other) command to run.

        Returns:
            ValidationResult with command output.
        """
        if not self.current_context:
            return ValidationResult(
                success=False,
                message="No active scenario",
                output="",
            )

        if self.current_context.state != ScenarioState.ACTIVE:
            return ValidationResult(
                success=False,
                message=f"Scenario not active (state: {self.current_context.state.value})",
                output="",
            )

        start = time.time()
        result = execute_command(command)
        duration_ms = int((time.time() - start) * 1000)

        # Record in history
        self.current_context.command_history.add(command, result, duration_ms)

        return result

    def validate_solution(self) -> ValidationResult:
        """Check if the learner has fixed the scenario.

        Uses the solution_validation spec to check the cluster state.

        Returns:
            ValidationResult indicating if the fix is correct.
        """
        if not self.current_context:
            return ValidationResult(
                success=False,
                message="No active scenario",
                output="",
            )

        validation_spec = self.current_context.solution_validation
        if not validation_spec:
            return ValidationResult(
                success=False,
                message="No validation spec defined for this scenario",
                output="",
            )

        self.current_context.state = ScenarioState.VALIDATING
        result = self._validate_scenario_spec(validation_spec)

        if result.success:
            self.current_context.state = ScenarioState.COMPLETED
        else:
            self.current_context.state = ScenarioState.ACTIVE

        return result

    def _validate_scenario_spec(self, spec: Dict[str, Any]) -> ValidationResult:
        """Check cluster state or evidence gathered during this scenario."""
        kind = spec.get("type")
        if kind in {"all_of", "any_of"}:
            checks = spec.get("checks", [])
            if not checks:
                return ValidationResult(False, "No solution checks configured")
            results = [self._validate_scenario_spec(check) for check in checks]
            if kind == "all_of" and all(result.success for result in results):
                return ValidationResult(True, "All solution checks passed")
            if kind == "any_of" and any(result.success for result in results):
                return ValidationResult(True, "A solution check passed")
            failures = [result.message for result in results if not result.success]
            return ValidationResult(False, "; ".join(failures))

        if kind in {"history_output", "history_command"}:
            expected_command = spec.get("command_prefix", "")
            expected_text = spec.get("expected_contains", "")
            if not expected_command or (kind == "history_output" and not expected_text):
                return ValidationResult(False, "History check needs a command and expected output")
            try:
                prefix = shlex.split(expected_command)
            except ValueError:
                return ValidationResult(False, "History check has invalid command quoting")
            history = self.current_context.command_history
            for record in history.records if history else []:
                try:
                    actual = shlex.split(record.command)
                except ValueError:
                    continue
                if (record.result.success and actual[:len(prefix)] == prefix
                        and not has_shell_operator(record.command)
                        and (kind == "history_command" or expected_text in record.result.output)):
                    return ValidationResult(True, "Required diagnostic evidence found", record.result.output)
            return ValidationResult(False, f"Run {expected_command} and inspect its output")

        return validate_from_spec(spec)

    def get_hint(self) -> Optional[Dict[str, Any]]:
        """Get the next static hint.

        Returns:
            Dict with hint info (text, number, total, penalty, has_more),
            or None if no hints left.
        """
        if not self.current_context or not self.current_context.hint_manager:
            return None

        hint_result = self.current_context.hint_manager.get_next_hint()
        if not hint_result:
            return None

        return {
            "text": hint_result.hint_text,
            "number": hint_result.hint_number,
            "total": hint_result.total_hints,
            "penalty": hint_result.penalty_applied,
            "has_more": hint_result.has_more_hints,
        }

    def get_ai_hint(self, current_error: str = "") -> Optional[GeminiHint]:
        """Get an AI-powered hint from Gemini.

        Args:
            current_error: Current error message or cluster state.

        Returns:
            GeminiHint with AI suggestions, or None if unavailable.
        """
        if not self.current_context:
            return None

        # Get or create Gemini client
        client = self.gemini_client or get_gemini_client()
        if not client.is_available:
            return None

        # Learner commands and output may contain credentials. AI sees only
        # the authored scenario until the learner explicitly supplies context.
        hint = client.get_debugging_hint(
            scenario_description=self.current_context.description,
            manifest=self.current_context.manifest,
            command_history="",
            current_error=current_error,
        )

        if hint:
            # Record AI hint usage for scoring
            self.current_context.hint_manager.record_ai_hint()

        return hint

    def calculate_score(self) -> int:
        """Calculate the final score for the scenario.

        Returns:
            Final score after hint penalties (minimum 0).
        """
        if not self.current_context:
            return 0

        if self.current_context.state != ScenarioState.COMPLETED:
            return 0

        return self.current_context.hint_manager.calculate_final_score(
            self.current_context.base_points
        )

    def get_result(self) -> Optional[ScenarioResult]:
        """Get the final result for the scenario.

        Returns:
            ScenarioResult with all statistics, or None if no scenario.
        """
        if not self.current_context:
            return None

        return ScenarioResult(
            scenario_id=self.current_context.scenario_id,
            success=self.current_context.state == ScenarioState.COMPLETED,
            points_earned=self.calculate_score(),
            max_points=self.current_context.base_points,
            hints_used=self.current_context.hint_manager.hints_used,
            ai_hints_used=self.current_context.hint_manager.ai_hints_used,
            hint_penalty=self.current_context.hint_manager.total_penalty,
            commands_executed=self.current_context.command_history.command_count,
        )

    def skip_scenario(self) -> bool:
        """Skip the current scenario without completing."""
        if self.current_context:
            self.current_context.state = ScenarioState.SKIPPED
            return self.cleanup()
        return True

    def cleanup(self) -> bool:
        """Clean up all resources from the current scenario.

        Returns:
            True if cleanup succeeded.
        """
        if not self.current_context:
            return True

        if not self.current_context.cleanup_manager:
            return True

        resources_cleaned = self.current_context.cleanup_manager.cleanup(force=True)
        if not self.current_context.helm_release:
            return resources_cleaned
        release = self.current_context.helm_release
        namespace = self.current_context.helm_namespace
        try:
            result = subprocess.run(
                ["helm", "uninstall", release, "--namespace", namespace],
                capture_output=True, text=True, timeout=30,
            )
        except (FileNotFoundError, subprocess.TimeoutExpired, OSError):
            return False
        if result.returncode == 0:
            self.current_context.helm_release = None
        return resources_cleaned and result.returncode == 0

    @property
    def is_active(self) -> bool:
        """Check if a scenario is currently active.

        Returns:
            True if a scenario is in ACTIVE state.
        """
        return (
            self.current_context is not None
            and self.current_context.state == ScenarioState.ACTIVE
        )

    @property
    def is_completed(self) -> bool:
        """Check if the current scenario is completed.

        Returns:
            True if scenario is in COMPLETED state.
        """
        return (
            self.current_context is not None
            and self.current_context.state == ScenarioState.COMPLETED
        )

    def get_status(self) -> Dict[str, Any]:
        """Get current scenario status.

        Returns:
            Dictionary with scenario status information.
        """
        if not self.current_context:
            return {"active": False}

        return {
            "active": True,
            "scenario_id": self.current_context.scenario_id,
            "title": self.current_context.title,
            "state": self.current_context.state.value,
            "hints_used": self.current_context.hint_manager.hints_used if self.current_context.hint_manager else 0,
            "hints_remaining": self.current_context.hint_manager.hints_remaining if self.current_context.hint_manager else 0,
            "commands_executed": self.current_context.command_history.command_count if self.current_context.command_history else 0,
            "resources_deployed": len(self.current_context.deployed_resources),
        }

    def get_command_history_for_persistence(self) -> List[Dict[str, Any]]:
        """Get command history in a format suitable for JSON persistence.

        Returns last 10 commands to keep size reasonable.

        Returns:
            List of command dicts with command, success, and output.
        """
        if not self.current_context or not self.current_context.command_history:
            return []

        recent = self.current_context.command_history.get_recent(10)
        return [
            {
                "command": r.command,
                "success": r.result.success,
                "output": r.result.output[:200] if r.result.output else "",
            }
            for r in recent
        ]

    def restore_hint_state(self, hints_used: int, ai_hints_used: int) -> None:
        """Restore hint manager state when resuming a scenario.

        Args:
            hints_used: Number of static hints already used.
            ai_hints_used: Number of AI hints already used.
        """
        if self.current_context and self.current_context.hint_manager:
            self.current_context.hint_manager._hints_used = hints_used
            self.current_context.hint_manager._ai_hints_used = ai_hints_used

    def restore_command_history(self, history: List[Dict[str, Any]]) -> None:
        """Restore command history for AI context when resuming.

        Args:
            history: List of command dicts with command, success, output.
        """
        if not self.current_context or not self.current_context.command_history:
            return

        for entry in history:
            # Create minimal ValidationResult for history
            result = ValidationResult(
                success=entry.get("success", False),
                message="",
                output=entry.get("output", ""),
            )
            self.current_context.command_history.add(
                entry.get("command", ""), result, duration_ms=0
            )


def create_scenario_engine(
    enable_ai: bool = True,
) -> ScenarioEngine:
    """Create a configured ScenarioEngine.

    Args:
        enable_ai: Whether to enable Gemini AI hints.

    Returns:
        Configured ScenarioEngine instance.
    """
    gemini = get_gemini_client() if enable_ai else None
    return ScenarioEngine(gemini_client=gemini)
