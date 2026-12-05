"""A stray shortcut must not skip a Kubernetes scenario."""

from unittest.mock import MagicMock, patch

from kubepath.cli import interactive_scenarios
from kubepath.content import load_chapter
from kubepath.utils.progress import load_scenario_state


def test_scenario_skip_requires_confirmation():
    chapter = load_chapter(2)
    engine = MagicMock()
    engine.start_scenario.return_value.success = True
    engine.current_context.hint_manager.hints_used = 0
    engine.current_context.hint_manager.ai_hints_used = 0
    engine.get_command_history_for_persistence.return_value = []
    with patch("kubepath.cli.create_scenario_engine", return_value=engine), \
         patch("kubepath.cli.get_command_input", side_effect=["s", "q"]), \
         patch("kubepath.cli.read_prompt", return_value="n"), \
         patch("kubepath.cli.clear_screen"):
        assert interactive_scenarios(2, chapter["scenarios"], chapter["chapter"]) == "quit"
    engine.skip_scenario.assert_not_called()
    assert load_scenario_state(2)["current_index"] == 0
