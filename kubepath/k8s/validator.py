"""Command and resource validation for Kubernetes."""

import subprocess
import shlex
from dataclasses import dataclass
from kubepath.k8s.namespace import get_default_namespace


@dataclass
class ValidationResult:
    """Result of a validation check."""

    success: bool
    message: str
    output: str = ""


def has_shell_operator(command: str) -> bool:
    """Detect shell control syntax outside quoted command arguments."""
    if "\n" in command or "$(" in command:
        return True
    try:
        lexer = shlex.shlex(command, posix=True, punctuation_chars=";&|<>`")
        lexer.whitespace_split = True
        return any(token in {"&&", "||", ";", "|", "`", "<", ">", "<<", ">>"}
                   for token in lexer)
    except ValueError:
        return True


def validate_command_output(
    command: str,
    expected_contains: str | None = None,
    expected_not_contains: str | None = None,
    timeout: int = 30,
    expected_equals: str | None = None,
    expected_nonempty: bool = False,
    expected_not_equals: str | None = None,
    expected_min_int: int | None = None,
) -> ValidationResult:
    """Run a command and validate its output.

    Args:
        command: The command to run (as a string).
        expected_contains: Text that must be present in output.
        expected_not_contains: Text that must NOT be present in output.
        timeout: Command timeout in seconds.

    Returns:
        ValidationResult with success status and message.
    """
    try:
        result = subprocess.run(
            shlex.split(command),
            capture_output=True,
            text=True,
            timeout=timeout,
        )

        output = result.stdout + result.stderr

        # Check for command failure
        if result.returncode != 0:
            return ValidationResult(
                success=False,
                message=f"Command failed with exit code {result.returncode}",
                output=output,
            )

        # Check expected_contains
        if expected_nonempty and not result.stdout.strip():
            return ValidationResult(False, "Expected non-empty command output", output)

        if expected_not_equals is not None and (
            not result.stdout.strip() or result.stdout.strip() == expected_not_equals
        ):
            return ValidationResult(False, f"Expected a changed value, got '{result.stdout.strip()}'", output)

        if expected_min_int is not None:
            try:
                numeric_value = int(result.stdout.strip())
            except ValueError:
                return ValidationResult(False, "Expected an integer command result", output)
            if numeric_value < expected_min_int:
                return ValidationResult(False, f"Expected at least {expected_min_int}, got {numeric_value}", output)

        if expected_equals is not None and output.strip() != expected_equals:
            return ValidationResult(
                success=False,
                message=f"Expected exact output '{expected_equals}', got '{output.strip()}'",
                output=output,
            )

        if expected_contains and expected_contains not in output:
            return ValidationResult(
                success=False,
                message=f"Expected '{expected_contains}' not found in output",
                output=output,
            )

        # Check expected_not_contains
        if expected_not_contains and expected_not_contains in output:
            return ValidationResult(
                success=False,
                message=f"Unexpected '{expected_not_contains}' found in output",
                output=output,
            )

        return ValidationResult(
            success=True,
            message="Command output matches expected criteria",
            output=output,
        )

    except ValueError as e:
        return ValidationResult(success=False, message=f"Invalid validation command: {e}", output="")
    except subprocess.TimeoutExpired:
        return ValidationResult(
            success=False,
            message=f"Command timed out after {timeout} seconds",
            output="",
        )
    except FileNotFoundError:
        return ValidationResult(
            success=False,
            message="Command not found",
            output="",
        )
    except OSError as e:
        return ValidationResult(
            success=False,
            message=f"OS error: {e}",
            output="",
        )


def execute_command(command: str, timeout: int = 30) -> ValidationResult:
    """Execute a user-provided command and return the result.

    Args:
        command: The full command string to execute.
        timeout: Timeout in seconds.

    Returns:
        ValidationResult with success=True if command ran successfully,
        success=False if command failed to execute or returned non-zero.
    """
    try:
        result = subprocess.run(
            command,
            shell=True,  # Allow shell interpretation for pipes, etc.
            capture_output=True,
            text=True,
            timeout=timeout,
        )
        output = result.stdout + result.stderr

        if result.returncode != 0:
            return ValidationResult(
                success=False,
                message=f"Command exited with code {result.returncode}",
                output=output,
            )

        return ValidationResult(
            success=True,
            message="Command executed successfully",
            output=output,
        )
    except subprocess.TimeoutExpired:
        return ValidationResult(
            success=False,
            message=f"Command timed out after {timeout} seconds",
            output="",
        )
    except Exception as e:
        return ValidationResult(
            success=False,
            message=f"Error executing command: {e}",
            output="",
        )


def validate_output(output: str, expected_contains: str | None = None) -> bool:
    """Check if output contains expected text (case-insensitive).

    Args:
        output: The command output to check.
        expected_contains: Text that must be present in output.

    Returns:
        True if output contains expected text (or if expected_contains is None).
    """
    if expected_contains and expected_contains.lower() not in output.lower():
        return False
    return True


def validate_resource_exists(
    resource: str,
    namespace: str | None = None,
    timeout: int = 30,
) -> ValidationResult:
    """Check if a Kubernetes resource exists.

    Args:
        resource: Resource in format "type/name" (e.g., "pod/nginx", "deployment/web").
        namespace: Namespace to check in.
        timeout: Command timeout in seconds.

    Returns:
        ValidationResult with success status.
    """
    namespace = namespace or get_default_namespace()
    command = f"kubectl get {resource} -n {namespace} --no-headers"
    try:
        result = subprocess.run(
            command.split(),
            capture_output=True,
            text=True,
            timeout=timeout,
        )
        output = result.stdout + result.stderr

        if result.returncode == 0:
            return ValidationResult(
                success=True,
                message=f"Resource {resource} exists in namespace {namespace}",
                output=output,
            )
        else:
            return ValidationResult(
                success=False,
                message=f"Resource {resource} not found in namespace {namespace}",
                output=output,
            )

    except subprocess.TimeoutExpired:
        return ValidationResult(
            success=False,
            message=f"Command timed out after {timeout} seconds",
            output="",
        )
    except Exception as e:
        return ValidationResult(
            success=False,
            message=f"Error checking resource: {e}",
            output="",
        )


def validate_resource_absent(resource: str, namespace: str | None = None, timeout: int = 30) -> ValidationResult:
    """Confirm a resource is gone while distinguishing NotFound from API errors."""
    namespace = namespace or get_default_namespace()
    try:
        result = subprocess.run(
            ["kubectl", "get", resource, "-n", namespace],
            capture_output=True, text=True, timeout=timeout,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return ValidationResult(False, f"Could not check resource absence: {exc}")
    if result.returncode == 0:
        return ValidationResult(False, f"{resource} still exists", result.stdout)
    if "notfound" in result.stderr.replace(" ", "").lower():
        return ValidationResult(True, f"{resource} is absent", result.stderr)
    return ValidationResult(False, f"Could not confirm absence of {resource}", result.stderr)


def validate_resource_state(
    resource: str,
    state: str,
    namespace: str | None = None,
    timeout: int = 30,
) -> ValidationResult:
    """Check if a Kubernetes resource is in a specific state.

    Args:
        resource: Resource in format "type/name" (e.g., "pod/nginx").
        state: Expected state (e.g., "Running", "Ready", "Succeeded").
        namespace: Namespace to check in.
        timeout: Command timeout in seconds.

    Returns:
        ValidationResult with success status.
    """
    namespace = namespace or get_default_namespace()
    # First check if resource exists
    exists_result = validate_resource_exists(resource, namespace, timeout)
    if not exists_result.success:
        return exists_result

    # Parse resource type and name
    parts = resource.split("/")
    if len(parts) != 2:
        return ValidationResult(
            success=False,
            message=f"Invalid resource format: {resource}. Expected 'type/name'",
            output="",
        )

    resource_type, resource_name = parts

    # Get resource status based on type
    if resource_type.lower() in ["pod", "pods", "po"]:
        command = f"kubectl get pod {resource_name} -n {namespace} -o jsonpath={{.status.phase}}"
    elif resource_type.lower() in ["deployment", "deployments", "deploy"]:
        # For deployments, check if available replicas match desired
        command = f"kubectl get deployment {resource_name} -n {namespace} -o jsonpath={{.status.readyReplicas}}/{{.spec.replicas}}"
    elif resource_type.lower() in ["service", "services", "svc"]:
        # Services are considered "Ready" if they exist
        return ValidationResult(
            success=True,
            message=f"Service {resource_name} exists",
            output="",
        )
    else:
        # Generic check - just verify the resource exists
        return ValidationResult(
            success=True,
            message=f"Resource {resource} exists",
            output="",
        )

    try:
        result = subprocess.run(
            command.split(),
            capture_output=True,
            text=True,
            timeout=timeout,
        )
        output = result.stdout.strip()

        # Check state
        if resource_type.lower() in ["pod", "pods", "po"]:
            if output.lower() == state.lower():
                return ValidationResult(
                    success=True,
                    message=f"Pod {resource_name} is in state {state}",
                    output=output,
                )
            else:
                return ValidationResult(
                    success=False,
                    message=f"Pod {resource_name} is in state '{output}', expected '{state}'",
                    output=output,
                )
        elif resource_type.lower() in ["deployment", "deployments", "deploy"]:
            # For deployments, "Running" or "Ready" means all replicas are ready
            if "/" in output:
                ready, total = output.split("/")
                if ready == total and int(ready) > 0:
                    return ValidationResult(
                        success=True,
                        message=f"Deployment {resource_name} has {ready}/{total} replicas ready",
                        output=output,
                    )
                else:
                    return ValidationResult(
                        success=False,
                        message=f"Deployment {resource_name} has {ready}/{total} replicas ready",
                        output=output,
                    )

        return ValidationResult(
            success=False,
            message=f"Resource {resource} state check failed",
            output=output,
        )

    except subprocess.TimeoutExpired:
        return ValidationResult(
            success=False,
            message=f"Command timed out after {timeout} seconds",
            output="",
        )
    except Exception as e:
        return ValidationResult(
            success=False,
            message=f"Error checking resource state: {e}",
            output="",
        )


def validate_resource_state_stable(
    resource: str,
    state: str,
    namespace: str | None = None,
    duration: int = 10,
    timeout: int = 60,
) -> ValidationResult:
    """Check if a resource maintains a state for a specified duration.

    Args:
        resource: Resource in format "type/name".
        state: Expected state to maintain.
        namespace: Namespace to check in.
        duration: How long the state must be stable (seconds).
        timeout: Overall timeout for the check.

    Returns:
        ValidationResult with success status.
    """
    import time

    start_time = time.time()
    stable_start = None

    while time.time() - start_time < timeout:
        result = validate_resource_state(resource, state, namespace, timeout=10)

        if result.success:
            if stable_start is None:
                stable_start = time.time()
            elif time.time() - stable_start >= duration:
                return ValidationResult(
                    success=True,
                    message=f"Resource {resource} has been in state {state} for {duration} seconds",
                    output=result.output,
                )
        else:
            # State changed, reset stable timer
            stable_start = None

        time.sleep(1)

    return ValidationResult(
        success=False,
        message=f"Resource {resource} did not maintain state {state} for {duration} seconds",
        output="",
    )


def validate_from_spec(validation_spec: dict) -> ValidationResult:
    """Validate based on a specification dictionary.

    Args:
        validation_spec: Dictionary with validation configuration:
            - type: "command_output", "resource_exists", "resource_state", or "resource_state_stable"
            - For command_output:
                - command: The command to run (required)
                - expected_contains: Text to find in output (optional)
                - expected_not_contains: Text that should not be in output (optional)
            - For resource_exists/resource_state:
                - resource: Resource in "type/name" format (required)
                - namespace: Namespace (optional, default "default")
                - state: Expected state (required for resource_state)
            - For resource_state_stable:
                - duration: Seconds state must be stable (optional, default 10)
            - timeout: Command timeout in seconds (optional, default 30)

    Returns:
        ValidationResult with success status and message.
    """
    validation_type = validation_spec.get("type", "command_output")
    timeout = validation_spec.get("timeout", 30)
    namespace = validation_spec.get("namespace") or get_default_namespace()
    if namespace == "default":
        namespace = get_default_namespace()

    if validation_type == "all_of":
        checks = validation_spec.get("checks", [])
        if not checks:
            return ValidationResult(False, "No checks configured for validation")
        for index, check in enumerate(checks, 1):
            result = validate_from_spec(check)
            if not result.success:
                return ValidationResult(False, f"Check {index} failed: {result.message}", result.output)
        return ValidationResult(True, "All solution checks passed")

    if validation_type == "any_of":
        checks = validation_spec.get("checks", [])
        if not checks:
            return ValidationResult(False, "No checks configured for validation")
        results = [validate_from_spec(check) for check in checks]
        if any(result.success for result in results):
            return ValidationResult(True, "A valid solution check passed")
        return ValidationResult(False, "No solution check passed: " + "; ".join(result.message for result in results))

    if validation_type == "command_output":
        command = validation_spec.get("command")
        if not command:
            return ValidationResult(
                success=False,
                message="Validation spec missing 'command' field",
                output="",
            )
        return validate_command_output(
            command=command,
            expected_contains=validation_spec.get("expected_contains"),
            expected_not_contains=validation_spec.get("expected_not_contains"),
            expected_equals=validation_spec.get("expected_equals"),
            expected_nonempty=validation_spec.get("expected_nonempty", False),
            expected_not_equals=validation_spec.get("expected_not_equals"),
            expected_min_int=validation_spec.get("expected_min_int"),
            timeout=timeout,
        )

    elif validation_type == "resource_exists":
        resource = validation_spec.get("resource")
        if not resource:
            return ValidationResult(
                success=False,
                message="Validation spec missing 'resource' field",
                output="",
            )
        return validate_resource_exists(
            resource=resource,
            namespace=namespace,
            timeout=timeout,
        )

    elif validation_type == "resource_absent":
        resource = validation_spec.get("resource")
        if not resource:
            return ValidationResult(False, "Validation spec missing 'resource' field")
        return validate_resource_absent(resource, namespace, timeout)

    elif validation_type == "resource_state":
        resource = validation_spec.get("resource")
        state = validation_spec.get("state")
        if not resource:
            return ValidationResult(
                success=False,
                message="Validation spec missing 'resource' field",
                output="",
            )
        if not state:
            return ValidationResult(
                success=False,
                message="Validation spec missing 'state' field",
                output="",
            )
        return validate_resource_state(
            resource=resource,
            state=state,
            namespace=namespace,
            timeout=timeout,
        )

    elif validation_type == "resource_state_stable":
        resource = validation_spec.get("resource")
        state = validation_spec.get("state")
        duration = validation_spec.get("duration", 10)
        if not resource:
            return ValidationResult(
                success=False,
                message="Validation spec missing 'resource' field",
                output="",
            )
        if not state:
            return ValidationResult(
                success=False,
                message="Validation spec missing 'state' field",
                output="",
            )
        return validate_resource_state_stable(
            resource=resource,
            state=state,
            namespace=namespace,
            duration=duration,
            timeout=timeout,
        )

    else:
        return ValidationResult(
            success=False,
            message=f"Unknown validation type: {validation_type}",
            output="",
        )
