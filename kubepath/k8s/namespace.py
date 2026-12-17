"""Isolate Kubepath lab work in a dedicated Kubernetes namespace."""

from __future__ import annotations

import os
import subprocess
from contextlib import contextmanager

KUBEPATH_NAMESPACE = "kubepath"
_active_namespace: str | None = None


def get_default_namespace() -> str:
    """Return the namespace used when a caller does not specify one."""
    return _active_namespace or "default"


def _kubectl(*args: str, timeout: int = 15) -> subprocess.CompletedProcess[str] | None:
    try:
        return subprocess.run(
            ["kubectl", *args], capture_output=True, text=True, timeout=timeout,
        )
    except (FileNotFoundError, subprocess.TimeoutExpired, OSError):
        return None


def _current_context_namespace() -> str | None:
    if _kubectl("config", "current-context") is None:
        return None
    context = _kubectl("config", "current-context")
    if context is None or context.returncode != 0 or not context.stdout.strip():
        return None
    viewed = _kubectl("config", "view", "--minify", "-o", "jsonpath={.contexts[0].context.namespace}")
    if viewed is None or viewed.returncode != 0:
        return None
    return viewed.stdout.strip()


@contextmanager
def kubepath_namespace_session():
    """Switch the current context to namespace kubepath, restoring it on exit."""
    global _active_namespace
    if _active_namespace or os.environ.get("KUBEPATH_NO_NAMESPACE_SWITCH") == "1":
        yield
        return
    original = _current_context_namespace()
    if original is None:
        yield
        return
    existing = _kubectl("get", "namespace", KUBEPATH_NAMESPACE)
    if existing is None or existing.returncode != 0:
        created = _kubectl("create", "namespace", KUBEPATH_NAMESPACE, timeout=30)
        if created is None or created.returncode != 0:
            yield
            return
    switched = _kubectl("config", "set-context", "--current", f"--namespace={KUBEPATH_NAMESPACE}")
    if switched is None or switched.returncode != 0:
        yield
        return
    _active_namespace = KUBEPATH_NAMESPACE
    try:
        yield
    finally:
        _active_namespace = None
        _kubectl("config", "set-context", "--current", f"--namespace={original or 'default'}")
