"""Scenario tool guidance and post-solve explanation."""

from io import StringIO
from unittest.mock import MagicMock, patch

from rich.console import Console

from kubepath.cli import run_scenario_editor
from kubepath.content import load_chapter, render_scenario, render_scenario_debrief, render_scenario_tools


def test_configmap_tools_appear_before_solution_and_debrief_after():
    scenario = load_chapter(20)["scenarios"][0]
    output = StringIO()
    console = Console(file=output, width=80, color_system=None)
    render_scenario(scenario, 1, 2, console)
    task = output.getvalue()
    assert "Suggested tools:" not in task
    assert "Resolution" not in task
    render_scenario_tools(scenario, console)
    assert "kubectl edit configmap app-config" in output.getvalue()

    render_scenario_debrief(scenario, console)
    assert "The Pod requests DATABASE_URL" in output.getvalue()
    assert "Resolution" in output.getvalue()


def test_older_scenario_uses_existing_task_and_hint_for_debrief():
    scenario = load_chapter(14)["scenarios"][0]
    output = StringIO()
    console = Console(file=output, width=80, color_system=None)
    render_scenario_debrief(scenario, console)
    assert "This lab begins with a healthy revision" in output.getvalue()
    assert "kubectl rollout undo" in output.getvalue()


def test_kubectl_edit_runs_with_attached_terminal():
    console = Console(file=StringIO(), width=80)
    with patch("kubepath.cli.subprocess.run") as run, \
         patch("kubepath.cli.sys.stdin.isatty", return_value=True), \
         patch("kubepath.cli.sys.stdout.isatty", return_value=True):
        run.return_value.returncode = 0
        assert run_scenario_editor("kubectl edit configmap app-config", console)
        run.assert_called_once_with(["kubectl", "edit", "configmap", "app-config"], check=False)
    assert not run_scenario_editor("kubectl get configmap app-config", console)


def test_kubectl_edit_uses_controlling_terminal_when_stdio_is_piped():
    console = Console(file=StringIO(), width=80)
    terminal = MagicMock()
    with patch("kubepath.cli.subprocess.run") as run, \
         patch("kubepath.cli.sys.stdin.isatty", return_value=False), \
         patch("builtins.open") as open_file:
        open_file.return_value.__enter__.return_value = terminal
        run.return_value.returncode = 0
        assert run_scenario_editor("edit configmap app-config", console)
    open_file.assert_called_once_with("/dev/tty", "r+", encoding="utf-8")
    run.assert_called_once_with(
        ["kubectl", "edit", "configmap", "app-config"],
        stdin=terminal, stdout=terminal, stderr=terminal, check=False,
    )
