"""Command and resource validation for Kubernetes."""

import subprocess
from dataclasses import dataclass


@dataclass
class ValidationResult:
    """Result of a validation check."""

    success: bool
    message: str
    output: str = ""


def validate_command_output(
    command: str,
    expected_contains: str | None = None,
    expected_not_contains: str | None = None,
    timeout: int = 30,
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
            command.split(),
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


def validate_from_spec(validation_spec: dict) -> ValidationResult:
    """Validate based on a specification dictionary.

    Args:
        validation_spec: Dictionary with validation configuration:
            - type: "command_output" (required)
            - command: The command to run (required)
            - expected_contains: Text to find in output (optional)
            - expected_not_contains: Text that should not be in output (optional)
            - timeout: Command timeout in seconds (optional, default 30)

    Returns:
        ValidationResult with success status and message.
    """
    validation_type = validation_spec.get("type", "command_output")

    if validation_type != "command_output":
        return ValidationResult(
            success=False,
            message=f"Unknown validation type: {validation_type}",
            output="",
        )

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
        timeout=validation_spec.get("timeout", 30),
    )
