"""Skipped scenario retries are separate from lesson progression."""

from copy import deepcopy
from unittest.mock import MagicMock, patch

from kubepath.cli import browse_chapters, interactive_scenarios, retry_skipped_scenarios
from kubepath.content import load_chapter
from kubepath.utils.progress import (
    get_active_session, get_skipped_scenario_ids, load_progress,
    mark_reviewed_scenarios_passed, mark_section_completed, save_scenario_state,
    set_active_session, set_scenario_skipped,
)


def test_old_checkpoint_reveals_skipped_scenario():
    chapter = load_chapter(2)
    ids = [item["id"] for item in chapter["scenarios"]]
    save_scenario_state(2, 1, set(), 0, scenario_ids=ids)
    assert get_skipped_scenario_ids(2, ids) == [ids[0]]


def test_retry_quit_preserves_lesson_position():
    chapter = load_chapter(2)
    scenario = chapter["scenarios"][0]
    set_scenario_skipped(2, scenario["id"], True)
    save_scenario_state(2, 1, set(), 0, scenario_ids=[item["id"] for item in chapter["scenarios"]])
    set_active_session(2, "quiz")
    before = deepcopy(load_progress()["chapters"]["2"]["scenario_state"])

    engine = MagicMock()
    engine.start_scenario.return_value.success = True
    engine.current_context.hint_manager.hints_used = 0
    engine.current_context.hint_manager.ai_hints_used = 0
    with patch("kubepath.cli.create_scenario_engine", return_value=engine), \
         patch("kubepath.cli.get_command_input", return_value="q"), \
         patch("kubepath.cli.clear_screen"):
        assert interactive_scenarios(2, [scenario], chapter["chapter"], review_only=True) == "quit"

    assert load_progress()["chapters"]["2"]["scenario_state"] == before
    assert get_active_session() == {"chapter": 2, "section": "quiz"}


def test_retry_success_clears_skip_without_xp_or_advancing():
    chapter = load_chapter(2)
    scenario = chapter["scenarios"][0]
    ids = [item["id"] for item in chapter["scenarios"]]
    set_scenario_skipped(2, scenario["id"], True)
    save_scenario_state(2, 1, set(), 0, scenario_ids=ids)
    set_active_session(2, "quiz")
    before = deepcopy(load_progress()["chapters"]["2"]["scenario_state"])

    engine = MagicMock()
    engine.start_scenario.return_value.success = True
    engine.validate_solution.return_value.success = True
    engine.calculate_score.return_value = 20
    engine.current_context.hint_manager.hints_used = 0
    engine.current_context.hint_manager.ai_hints_used = 0
    with patch("kubepath.cli.create_scenario_engine", return_value=engine), \
         patch("kubepath.cli.get_command_input", return_value="v"), \
         patch("kubepath.cli.update_gamification_data") as award, \
         patch("kubepath.cli.read_prompt", return_value=""), \
         patch("kubepath.cli.clear_screen"):
        assert interactive_scenarios(2, [scenario], chapter["chapter"], review_only=True) == "passed"

    assert load_progress()["chapters"]["2"]["scenario_state"] == before
    assert get_skipped_scenario_ids(2, ids) == []
    assert get_active_session() == {"chapter": 2, "section": "quiz"}
    award.assert_not_called()


def test_browse_retry_returns_to_browser():
    with patch("kubepath.cli.retry_skipped_scenarios") as retry, \
         patch("kubepath.cli.run_chapter") as advance, \
         patch("kubepath.cli.read_prompt", side_effect=["r 2", "q"]), \
         patch("kubepath.cli.clear_screen"):
        browse_chapters()
    retry.assert_called_once_with(2)
    advance.assert_not_called()


def test_untracked_chapter_can_replay_any_scenario():
    mark_section_completed(2, "scenarios")
    with patch("kubepath.cli.interactive_scenarios", return_value="quit") as replay, \
         patch("kubepath.cli.read_prompt", side_effect=["1", "q"]), \
         patch("kubepath.cli.clear_screen"):
        retry_skipped_scenarios(2)
    assert replay.call_args.kwargs["review_only"] is True
    assert replay.call_args.args[1][0]["id"] == load_chapter(2)["scenarios"][0]["id"]


def test_reviewed_mastery_does_not_move_chapter_cursor():
    set_active_session(2, "quiz")
    set_scenario_skipped(2, "scenario-01", False)
    assert mark_reviewed_scenarios_passed(2, ["scenario-01"])
    assert load_progress()["chapters"]["2"]["section_outcomes"]["scenarios"] == "passed"
    assert get_active_session() == {"chapter": 2, "section": "quiz"}


def test_reviewed_mastery_counts_older_completed_checkpoint_items():
    save_scenario_state(2, 2, {0}, 10, scenario_ids=["old-complete", "old-skip"])
    set_scenario_skipped(2, "old-skip", False)
    assert mark_reviewed_scenarios_passed(2, ["old-complete", "old-skip"])
