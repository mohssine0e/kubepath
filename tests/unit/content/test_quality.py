"""Content audit catches false-pass and un-runnable scenario checks."""

from kubepath.content.quality import _check_starter_manifest, _check_validation, audit_content


def test_quality_audit_is_clean_after_scenario_repair():
    assert audit_content() == []


def test_shell_fallback_cannot_hide_failed_check():
    issues = _check_validation(99, "scenario-01", {
        "type": "command_output",
        "command": "kubectl get pod broken || echo fixed",
        "expected_contains": "fixed",
    })
    assert any("shell syntax" in issue.message for issue in issues)


def test_nested_good_checks_are_accepted():
    issues = _check_validation(20, "scenario-02", {
        "type": "all_of",
        "checks": [
            {"type": "command_output", "command": "kubectl get configmap update-config", "expected_equals": "debug"},
            {"type": "resource_state", "resource": "pod/app", "state": "Running"},
        ],
    })
    assert issues == []


def test_invalid_pod_starter_is_reported_before_cluster_setup():
    issues = _check_starter_manifest(7, "scenario-01", """
apiVersion: apps/v1
kind: Pod
metadata:
  name: wrong-api
spec:
  containers:
  - name: app
""")
    assert {issue.message for issue in issues} == {
        "Pod starter uses an invalid API version",
        "Pod starter has a container without an image",
    }


def test_invalid_deployment_api_is_reported_before_cluster_setup():
    issues = _check_starter_manifest(20, "scenario-02", """
apiVersion: v1
kind: Deployment
metadata:
  name: update-app
""")
    assert [issue.message for issue in issues] == [
        "workload starter uses an invalid API version",
        "workload starter has a container without an image",
    ]


def test_inline_namespace_must_precede_its_resources():
    issues = _check_starter_manifest(17, "scenario-01", """
apiVersion: v1
kind: Service
metadata:
  name: database
  namespace: backend
---
apiVersion: v1
kind: Namespace
metadata:
  name: backend
""")
    assert [issue.message for issue in issues] == [
        "Namespace appears after a dependent resource",
    ]
