"""Deploy and manage Kubernetes manifests."""

import json
import copy
import subprocess
import tempfile
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import List

import yaml

from kubepath.k8s.validator import ValidationResult
from kubepath.k8s.namespace import get_default_namespace


@dataclass
class DeployedResource:
    """Tracks a deployed Kubernetes resource."""

    kind: str  # e.g., "Pod", "Deployment"
    name: str  # e.g., "broken-app"
    namespace: str = "default"  # e.g., "default"


@dataclass
class DeploymentResult:
    """Result of deploying a manifest."""

    success: bool
    message: str
    resources: List[DeployedResource] = field(default_factory=list)
    output: str = ""


def parse_manifest_resources(manifest_yaml: str) -> List[DeployedResource]:
    """Parse YAML manifest to extract resource kinds and names.

    Handles multi-document YAML (---) separators.

    Args:
        manifest_yaml: The YAML content to parse.

    Returns:
        List of DeployedResource objects.
    """
    resources = []

    try:
        # Handle multi-document YAML
        docs = list(yaml.safe_load_all(manifest_yaml))

        for doc in docs:
            if doc is None:
                continue

            kind = doc.get("kind", "")
            metadata = doc.get("metadata", {})
            name = metadata.get("name", "")
            namespace = metadata.get("namespace", "default")

            if kind and name:
                resources.append(
                    DeployedResource(kind=kind, name=name, namespace=namespace)
                )
    except yaml.YAMLError:
        # If parsing fails, return empty list
        pass

    return resources


def deploy_manifest(
    manifest_yaml: str,
    namespace: str | None = None,
    timeout: int = 30,
    resume_existing: bool = False,
    migrate_existing_pods: bool = False,
) -> DeploymentResult:
    """Deploy a YAML manifest to the cluster.

    Args:
        manifest_yaml: The YAML content to deploy.
        namespace: Target namespace (applied via -n flag).
        timeout: kubectl timeout in seconds.

    Returns:
        DeploymentResult with success status and deployed resources.
    """
    namespace = namespace or get_default_namespace()
    # Parse resources first to track what we're deploying
    resources = parse_manifest_resources(manifest_yaml)
    try:
        parsed_documents = [doc for doc in yaml.safe_load_all(manifest_yaml) if isinstance(doc, dict)]
    except yaml.YAMLError:
        parsed_documents = []
    explicit_namespaces = {
        doc.get("metadata", {}).get("namespace")
        for doc in parsed_documents
        if isinstance(doc.get("metadata"), dict) and doc.get("metadata", {}).get("namespace")
    }
    mixed_namespaces = any(ns != namespace for ns in explicit_namespaces)
    apply_with_namespace = namespace != "default" and not mixed_namespaces

    # Update namespace if specified
    if apply_with_namespace:
        for resource in resources:
            if resource.namespace == "default":
                resource.namespace = namespace

    # Check names before applying. kubectl apply's "configured" output is not
    # enough to tell our previous fixture from someone else's resource.
    try:
        documents = ([doc for doc in yaml.safe_load_all(manifest_yaml) if doc]
                     if resume_existing else [])
        existing = []
        missing = []
        for resource, document in zip(resources, documents):
            lookup = subprocess.run(
                ["kubectl", "get", resource.kind, resource.name, "-n",
                 resource.namespace, "-o", "json"],
                capture_output=True, text=True, timeout=timeout,
            )
            if lookup.returncode != 0:
                if "not found" in lookup.stderr.lower():
                    missing.append((resource, document))
                    continue
                return DeploymentResult(False, f"Could not inspect {resource.kind}/{resource.name}: {lookup.stderr.strip()}")
            live = json.loads(lookup.stdout)
            existing.append((resource, document, live))
        if existing:
            names = ", ".join(f"{item.kind}/{item.name} in {item.namespace}"
                              for item, _, _ in existing)
            if not resume_existing:
                return DeploymentResult(False, f"Scenario resource already exists: {names}")
            to_migrate = []
            for resource, expected, live in existing:
                applied = live.get("metadata", {}).get("annotations", {}).get(
                    "kubectl.kubernetes.io/last-applied-configuration"
                )
                if not applied:
                    return DeploymentResult(False, f"Cannot safely resume {resource.kind}/{resource.name}: no original manifest recorded")
                original = json.loads(applied)
                desired = copy.deepcopy(expected)
                previous = copy.deepcopy(original)
                for item in (desired, previous):
                    item.setdefault("metadata", {}).pop("namespace", None)
                    item["metadata"].pop("annotations", None)
                if previous != desired:
                    # Chapter 20 changed its starter Pod from an always-pulled
                    # nginx image to a locally loadable image. Recreate only an
                    # untouched Pod from that precise older starter manifest.
                    old_shape = copy.deepcopy(desired)
                    containers = old_shape.get("spec", {}).get("containers", [])
                    if (not migrate_existing_pods or resource.kind != "Pod"
                            or len(containers) != 1
                            or containers[0].get("image") != "nginx:alpine"
                            or containers[0].get("imagePullPolicy") != "IfNotPresent"):
                        return DeploymentResult(False, f"Cannot safely resume {resource.kind}/{resource.name}: its original manifest differs from this scenario")
                    containers[0]["image"] = "nginx"
                    containers[0].pop("imagePullPolicy")
                    if old_shape != previous or live.get("spec", {}).get("containers", [{}])[0].get("env") != previous["spec"]["containers"][0].get("env") or live["spec"]["containers"][0].get("image") != "nginx":
                        return DeploymentResult(False, f"Cannot safely update {resource.kind}/{resource.name}: it has learner changes or an unexpected original manifest")
                    to_migrate.append((resource, expected))
            for resource, expected in to_migrate:
                removed = subprocess.run(
                    ["kubectl", "delete", resource.kind, resource.name, "-n",
                     resource.namespace, "--wait=true"],
                    capture_output=True, text=True, timeout=timeout,
                )
                if removed.returncode != 0:
                    return DeploymentResult(False, f"Could not replace old {resource.kind}/{resource.name}: {removed.stderr.strip()}")
                recreated = subprocess.run(
                    ["kubectl", "apply", "-n", resource.namespace, "-f", "-"],
                    input=yaml.safe_dump(expected), capture_output=True,
                    text=True, timeout=timeout,
                )
                if recreated.returncode != 0:
                    return DeploymentResult(False, f"Could not recreate {resource.kind}/{resource.name}: {recreated.stderr.strip()}")
            for resource, expected in missing:
                recreated = subprocess.run(
                    ["kubectl", "apply", "-n", resource.namespace, "-f", "-"],
                    input=yaml.safe_dump(expected), capture_output=True,
                    text=True, timeout=timeout,
                )
                if recreated.returncode != 0:
                    return DeploymentResult(False, f"Could not restore missing {resource.kind}/{resource.name}: {recreated.stderr.strip()}")
            return DeploymentResult(True, "Resumed existing scenario resources", resources)
    except (subprocess.TimeoutExpired, FileNotFoundError, ValueError, TypeError, yaml.YAMLError) as exc:
        return DeploymentResult(False, f"Could not inspect scenario resources: {exc}")

    # Write manifest to temp file
    temp_file = None
    try:
        temp_file = tempfile.NamedTemporaryFile(
            mode="w", suffix=".yaml", delete=False
        )
        temp_file.write(manifest_yaml)
        temp_file.close()

        # Validate every document before applying any of them. A multi-document
        # apply can otherwise create the first resource and fail on a later one.
        cmd = ["kubectl", "apply", "-f", temp_file.name]
        if apply_with_namespace:
            cmd.extend(["-n", namespace])

        # Server dry run processes documents independently: a Pod can report
        # a missing Namespace or ServiceAccount even when an earlier document
        # creates it. Use client dry run for those inline prerequisites.
        inline_prerequisites = any(resource.kind in {"Namespace", "ServiceAccount"}
                                   for resource in resources) and len(resources) > 1
        dry_run_mode = "client" if inline_prerequisites else "server"
        dry_run_cmd = ["kubectl", "apply", f"--dry-run={dry_run_mode}", "-f", temp_file.name]
        if apply_with_namespace:
            dry_run_cmd.extend(["-n", namespace])
        dry_run = subprocess.run(
            dry_run_cmd, capture_output=True, text=True, timeout=timeout,
        )
        if dry_run.returncode != 0:
            return DeploymentResult(False, f"Manifest validation failed: {dry_run.stderr}",
                                    [], dry_run.stderr)
        if any(" configured" in line or " unchanged" in line
               for line in dry_run.stdout.splitlines()):
            return DeploymentResult(False,
                                    "A scenario resource already exists and appeared during startup; retry after checking the cluster",
                                    [], dry_run.stdout)

        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=timeout,
        )

        if result.returncode == 0:
            return DeploymentResult(
                success=True,
                message="Manifest deployed successfully",
                resources=resources,
                output=result.stdout,
            )
        else:
            # The API server may still fail after a successful dry run (for
            # example, due to a concurrent change). Remove only resources
            # kubectl explicitly reported as newly created in this apply.
            created_ids = set()
            for line in result.stdout.splitlines():
                parts = line.split()
                if len(parts) >= 2 and parts[1] == "created" and "/" in parts[0]:
                    created_ids.add(parts[0])
            created = [resource for resource in resources
                       if any(identifier.split("/", 1)[0].split(".", 1)[0] == resource.kind.lower()
                              and identifier.split("/", 1)[1] == resource.name
                              for identifier in created_ids)]
            if created:
                delete_resources(created, timeout=timeout)
            return DeploymentResult(
                success=False,
                message=f"Deployment failed: {result.stderr}",
                resources=[],
                output=result.stderr,
            )

    except subprocess.TimeoutExpired:
        return DeploymentResult(
            success=False,
            message=f"Deployment timed out after {timeout} seconds",
            resources=[],
            output="",
        )
    except FileNotFoundError:
        return DeploymentResult(
            success=False,
            message="kubectl not found. Please install kubectl.",
            resources=[],
            output="",
        )
    except Exception as e:
        return DeploymentResult(
            success=False,
            message=f"Deployment error: {str(e)}",
            resources=[],
            output="",
        )
    finally:
        # Clean up temp file
        if temp_file:
            try:
                Path(temp_file.name).unlink()
            except OSError:
                pass


def delete_resource(
    resource: DeployedResource,
    timeout: int = 30,
    force: bool = False,
) -> ValidationResult:
    """Delete a specific resource from the cluster.

    Args:
        resource: The resource to delete.
        timeout: kubectl timeout in seconds.
        force: If True, use --force --grace-period=0.

    Returns:
        ValidationResult indicating success/failure.
    """
    try:
        cmd = [
            "kubectl",
            "delete",
            resource.kind.lower(),
            resource.name,
            "-n",
            resource.namespace,
        ]

        if force:
            cmd.extend(["--force", "--grace-period=0"])

        # Don't fail if resource doesn't exist
        cmd.append("--ignore-not-found")

        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=timeout,
        )

        if result.returncode == 0:
            return ValidationResult(
                success=True,
                message=f"Deleted {resource.kind}/{resource.name}",
                output=result.stdout,
            )
        else:
            return ValidationResult(
                success=False,
                message=f"Failed to delete {resource.kind}/{resource.name}: {result.stderr}",
                output=result.stderr,
            )

    except subprocess.TimeoutExpired:
        return ValidationResult(
            success=False,
            message=f"Delete timed out for {resource.kind}/{resource.name}",
            output="",
        )
    except FileNotFoundError:
        return ValidationResult(
            success=False,
            message="kubectl not found",
            output="",
        )
    except Exception as e:
        return ValidationResult(
            success=False,
            message=f"Delete error: {str(e)}",
            output="",
        )


def delete_resources(
    resources: List[DeployedResource],
    timeout: int = 30,
    force: bool = False,
) -> ValidationResult:
    """Delete multiple resources from the cluster.

    Args:
        resources: List of resources to delete.
        timeout: kubectl timeout per resource.
        force: If True, use --force --grace-period=0.

    Returns:
        ValidationResult indicating overall success/failure.
    """
    if not resources:
        return ValidationResult(
            success=True,
            message="No resources to delete",
            output="",
        )

    all_success = True
    messages = []
    outputs = []

    # Delete claims before their PVs and StorageClasses, regardless of whether
    # the learner created the PV after the starter PVC. Reverse other resources
    # because manifests are normally applied in dependency order.
    def cleanup_priority(resource: DeployedResource) -> int:
        kind = resource.kind.lower()
        if kind in {"persistentvolume", "pv"}:
            return 1
        if kind in {"storageclass", "sc", "customresourcedefinition", "crd"}:
            return 2
        return 0

    ordered = sorted(enumerate(resources), key=lambda pair: (cleanup_priority(pair[1]), -pair[0]))
    for _, resource in ordered:
        result = delete_resource(resource, timeout=timeout, force=force)
        if not result.success:
            all_success = False
        messages.append(result.message)
        if result.output:
            outputs.append(result.output)

    return ValidationResult(
        success=all_success,
        message="; ".join(messages),
        output="\n".join(outputs),
    )
