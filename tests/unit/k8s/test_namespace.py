"""Dedicated Kubepath namespace switching."""

from unittest.mock import MagicMock, patch

from kubepath.k8s import namespace
from kubepath.k8s.namespace import get_default_namespace, kubepath_namespace_session


def test_default_namespace_is_default_without_session(monkeypatch):
    monkeypatch.delenv("KUBEPATH_NO_NAMESPACE_SWITCH", raising=False)
    assert get_default_namespace() == "default"


def test_namespace_session_switches_and_restores(monkeypatch):
    monkeypatch.delenv("KUBEPATH_NO_NAMESPACE_SWITCH", raising=False)
    monkeypatch.setattr(namespace, "_active_namespace", None)
    calls = []

    def run(args, **kwargs):
        calls.append(args)
        if args[1:3] == ["config", "current-context"]:
            return MagicMock(returncode=0, stdout="kind-test\n")
        if args[1:3] == ["config", "view"]:
            return MagicMock(returncode=0, stdout="dev\n")
        if args[1:3] == ["get", "namespace"]:
            return MagicMock(returncode=0, stdout="")
        return MagicMock(returncode=0, stdout="")

    with patch("kubepath.k8s.namespace.subprocess.run", side_effect=run):
        with kubepath_namespace_session():
            assert get_default_namespace() == "kubepath"
            assert ["kubectl", "config", "set-context", "--current", "--namespace=kubepath"] in calls
        assert get_default_namespace() == "default"
    assert ["kubectl", "config", "set-context", "--current", "--namespace=dev"] in calls


def test_namespace_session_skips_when_disabled(monkeypatch):
    monkeypatch.setenv("KUBEPATH_NO_NAMESPACE_SWITCH", "1")
    with patch("kubepath.k8s.namespace.subprocess.run") as run:
        with kubepath_namespace_session():
            assert get_default_namespace() == "default"
    run.assert_not_called()
