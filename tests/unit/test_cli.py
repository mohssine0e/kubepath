"""Unit tests for kubepath CLI."""

import pytest
from unittest.mock import patch, MagicMock
from typer.testing import CliRunner

from kubepath.cli import app, get_user_input, get_command_input, interactive_concepts, interactive_quiz, check_k8s_environment_interactive, get_next_chapter, get_previous_chapter, run_chapter


runner = CliRunner()


def test_command_input_collects_heredoc_lines():
    with patch("builtins.input", side_effect=["kubectl apply -f - <<'EOF'", "apiVersion: v1", "EOF"]):
        assert get_command_input() == "kubectl apply -f - <<'EOF'\napiVersion: v1\nEOF"


def test_quiz_pause_interruption_preserves_answer():
    from kubepath.utils.progress import load_quiz_state

    quiz = {"passing_score": 70, "questions": [
        {"type": "true_false", "question": "Can a Pod have two containers?",
         "correct": True, "explanation": "Yes.", "points": 5},
    ]}
    chapter_meta = {"number": 1, "title": "Kubernetes Basics"}
    with patch("builtins.input", side_effect=["true", EOFError()]):
        assert interactive_quiz(1, quiz, chapter_meta) == "quit"
    state = load_quiz_state(1)
    assert state["current_index"] == 1
    assert state["total_points"] == 5


def test_reachable_kind_cluster_is_accepted_without_extra_provider_prompt():
    cluster = MagicMock(provider="kind", is_running=True)
    with patch("kubepath.cli.detect_os"), \
         patch("kubepath.cli.check_kubectl_installed", return_value=True), \
         patch("kubepath.cli.detect_k8s_environment", return_value=cluster), \
         patch("kubepath.cli.render_env_check"), \
         patch("builtins.input", return_value="") as prompt:
        assert check_k8s_environment_interactive()
    prompt.assert_called_once()


class TestCLIApp:
    """Tests for the CLI application."""

    def test_app_exists(self):
        """Test that the CLI app is defined."""
        assert app is not None

    def test_app_has_name(self):
        """Test that the app has the correct name."""
        assert app.info.name == "kubepath"

    def test_help_command(self):
        """Test that --help works."""
        result = runner.invoke(app, ["--help"])
        assert result.exit_code == 0
        assert "Interactive CLI application for learning Kubernetes" in result.stdout

    def test_version_command(self):
        from kubepath import __version__
        result = runner.invoke(app, ["--version"])
        assert result.exit_code == 0
        assert result.stdout.strip() == f"Kubepath {__version__}"

    def test_stats_command_is_read_only(self, tmp_path):
        result = runner.invoke(app, ["stats"])
        assert result.exit_code == 0
        assert "Chapters completed" in result.stdout
        assert "Chapters mastered" in result.stdout
        assert not (tmp_path / ".kubepath" / "progress.json").exists()

    def test_review_does_not_change_active_chapter(self, tmp_path):
        import json
        from kubepath.utils.progress import save_to_error_bank, set_active_session, load_progress

        question = {"type": "true_false", "question": "Do pod env vars update live?", "correct": False,
                    "explanation": "Pod environment variables are fixed at startup.", "points": 5}
        set_active_session(20, "scenarios")
        save_to_error_bank(20, question, "true")
        progress_file = tmp_path / ".kubepath" / "progress.json"
        data = json.loads(progress_file.read_text())
        data["error_bank"][0]["next_review"] = "2000-01-01"
        progress_file.write_text(json.dumps(data))

        result = runner.invoke(app, ["review"], input="false\n")
        assert result.exit_code == 0
        assert "weak item is cleared" in result.stdout
        assert "kubepath concept" in result.stdout
        assert "kubepath challenge" in result.stdout
        assert load_progress()["active_chapter"] == 20
        assert load_progress()["active_section"] == "scenarios"
        assert load_progress()["error_bank"] == []

    def test_concept_is_read_only_and_checks_index(self, tmp_path):
        result = runner.invoke(app, ["concept", "20", "1"])
        assert result.exit_code == 0
        assert "ConfigMaps as Environment Variables" in result.stdout
        assert not (tmp_path / ".kubepath" / "progress.json").exists()
        invalid = runner.invoke(app, ["concept", "20", "99"])
        assert invalid.exit_code == 1

    def test_standalone_challenge_cleans_up_without_progress(self, tmp_path):
        from kubepath.k8s.validator import ValidationResult

        with patch("kubepath.cli.create_scenario_engine") as factory:
            engine = factory.return_value
            engine.start_scenario.return_value = ValidationResult(True, "Started")
            result = runner.invoke(app, ["challenge", "20", "scenario-02"], input="q\n")
            assert result.exit_code == 0
            engine.start_scenario.assert_called_once()
            engine.cleanup.assert_called_once()
            assert not (tmp_path / ".kubepath" / "progress.json").exists()

    def test_module_challenge_catalog_is_read_only(self, tmp_path):
        result = runner.invoke(app, ["module-challenge"])
        assert result.exit_code == 0
        assert "Kubernetes Foundations" in result.stdout
        assert "Services and Networking" in result.stdout
        assert not (tmp_path / ".kubepath" / "progress.json").exists()

    def test_module_challenge_runs_curated_labs_and_stops_on_quit(self, tmp_path):
        with patch("kubepath.cli._run_standalone_challenge", side_effect=[True, False]) as run_lab:
            result = runner.invoke(app, ["module-challenge", "0"], input="\n")
        assert result.exit_code == 0
        assert run_lab.call_count == 2
        run_lab.assert_any_call(3, "scenario-01")
        run_lab.assert_any_call(10, "scenario-01")
        assert "Review paused after" in result.stdout
        assert "completed" in result.stdout
        assert not (tmp_path / ".kubepath" / "progress.json").exists()


class TestStartCommand:
    """Tests for the start command."""

    def test_start_command_exists(self):
        """Test that start command is registered."""
        result = runner.invoke(app, ["--help"])
        assert "start" in result.stdout

    def test_start_with_nonexistent_chapter(self):
        """Test start command with nonexistent chapter shows error."""
        result = runner.invoke(app, ["start", "999"])
        assert result.exit_code != 0
        assert "not found" in result.stdout.lower()

    def test_start_with_invalid_chapter_type(self):
        """Test start command with non-integer chapter."""
        result = runner.invoke(app, ["start", "abc"])
        assert result.exit_code != 0
        assert "Invalid value" in result.output or "not a valid integer" in result.output

    def test_start_requires_chapter_argument(self):
        """Test that start command requires chapter argument."""
        result = runner.invoke(app, ["start"])
        assert result.exit_code != 0
        assert "Missing argument" in result.output

    def test_start_with_valid_chapter_quit_immediately(self):
        """Test start command with valid chapter, quit immediately."""
        # Simulate user pressing 'q' immediately
        result = runner.invoke(app, ["start", "1"], input="q\n")
        assert result.exit_code == 0
        # Should show chapter content before quitting
        assert "Chapter 1" in result.stdout or "Kubernetes" in result.stdout

    def test_start_with_reset_flag(self):
        """Test that --reset flag is accepted."""
        result = runner.invoke(app, ["start", "1", "--reset"], input="q\n")
        assert result.exit_code == 0

    def test_failed_quiz_does_not_complete_chapter(self):
        with patch("kubepath.cli.interactive_quiz", return_value="failed"):
            with patch("kubepath.cli.mark_section_completed") as completed:
                with patch("builtins.input", return_value=""):
                    run_chapter(20, start_section="quiz")
        completed.assert_not_called()

    def test_theory_mode_records_skipped_hands_on_sections(self):
        from kubepath.utils.progress import load_progress

        with patch("kubepath.cli.get_hands_on_mode", return_value=False):
            with patch("kubepath.cli.interactive_quiz", return_value="failed"):
                with patch("builtins.input", return_value=""):
                    run_chapter(20, start_section="practice")
        outcomes = load_progress()["chapters"]["20"]["section_outcomes"]
        assert outcomes["practice"] == "skipped"
        assert outcomes["scenarios"] == "skipped"
        assert "quiz" not in outcomes


class TestListCommand:
    """Tests for the list command."""

    def test_list_command_exists(self):
        """Test that list command is registered."""
        result = runner.invoke(app, ["--help"])
        assert "list" in result.stdout

    def test_list_runs_successfully(self):
        """Test that list command runs without error."""
        result = runner.invoke(app, ["list"], input="q\n")
        assert result.exit_code == 0
        assert "Browse Chapters" in result.stdout


class TestResetCommand:
    """Tests for the reset command."""

    def test_reset_command_exists(self):
        """Test that reset command is registered."""
        result = runner.invoke(app, ["--help"])
        assert "reset" in result.stdout

    def test_reset_runs_successfully(self):
        """Test that reset command runs without error."""
        result = runner.invoke(app, ["reset", "1", "-y"])
        assert result.exit_code == 0
        assert "Progress reset" in result.stdout

    def test_reset_all_chapters(self):
        """Test that reset --all works."""
        result = runner.invoke(app, ["reset", "--all", "-y"])
        assert result.exit_code == 0
        assert "All course progress" in result.stdout

    def test_reset_with_confirmation_cancelled(self):
        """Test that reset can be cancelled."""
        result = runner.invoke(app, ["reset", "1"], input="n\n")
        assert result.exit_code == 0
        assert "Reset cancelled" in result.stdout


class TestGetUserInput:
    """Tests for get_user_input function."""

    def test_returns_first_character(self):
        """Test that first character is returned."""
        with patch("builtins.input", return_value="next"):
            result = get_user_input()
            assert result == "n"

    def test_returns_empty_for_empty_input(self):
        """Test that empty string returns empty."""
        with patch("builtins.input", return_value=""):
            result = get_user_input()
            assert result == ""

    def test_handles_keyboard_interrupt(self):
        """Test that KeyboardInterrupt returns 'q'."""
        with patch("builtins.input", side_effect=KeyboardInterrupt):
            result = get_user_input()
            assert result == "q"

    def test_handles_eof(self):
        """Test that EOFError returns 'q'."""
        with patch("builtins.input", side_effect=EOFError):
            result = get_user_input()
            assert result == "q"

    def test_lowercases_input(self):
        """Test that input is lowercased."""
        with patch("builtins.input", return_value="N"):
            result = get_user_input()
            assert result == "n"


class TestInteractiveConcepts:
    """Tests for interactive_concepts function."""

    def test_quits_on_q(self):
        """Test that 'q' quits the loop."""
        concepts = [{"title": "Test", "content": "Content"}]
        chapter_meta = {"number": 1, "title": "Test Chapter"}

        with patch("kubepath.cli.get_user_input", return_value="q"):
            with patch("kubepath.cli.get_console") as mock_console:
                mock_console.return_value = MagicMock()
                # Should not raise and should exit after one iteration
                interactive_concepts(1, concepts, chapter_meta)

    def test_navigates_forward_on_n(self):
        """Test that 'n' moves to next concept."""
        concepts = [
            {"title": "Concept 1", "content": "Content 1"},
            {"title": "Concept 2", "content": "Content 2"},
        ]
        chapter_meta = {"number": 1, "title": "Test Chapter"}

        # First 'n' moves forward, then 'q' quits
        inputs = iter(["n", "q"])

        with patch("kubepath.cli.get_user_input", side_effect=lambda: next(inputs)):
            with patch("kubepath.cli.get_console") as mock_console:
                with patch("kubepath.cli.save_progress") as mock_save:
                    mock_console.return_value = MagicMock()
                    interactive_concepts(1, concepts, chapter_meta)
                    # Should have saved progress when moving to concept 2
                    mock_save.assert_called()

    def test_navigates_backward_on_p(self):
        """Test that 'p' moves to previous concept."""
        concepts = [
            {"title": "Concept 1", "content": "Content 1"},
            {"title": "Concept 2", "content": "Content 2"},
        ]
        chapter_meta = {"number": 1, "title": "Test Chapter"}

        # 'n' moves forward, 'p' moves back, 'q' quits
        inputs = iter(["n", "p", "q"])

        with patch("kubepath.cli.get_user_input", side_effect=lambda: next(inputs)):
            with patch("kubepath.cli.get_console") as mock_console:
                with patch("kubepath.cli.save_progress") as mock_save:
                    mock_console.return_value = MagicMock()
                    interactive_concepts(1, concepts, chapter_meta)

    def test_returns_quit_on_quit(self):
        """Test that quitting returns 'quit'."""
        concepts = [{"title": "Test", "content": "Content"}]
        chapter_meta = {"number": 1, "title": "Test Chapter"}

        with patch("kubepath.cli.get_user_input", return_value="q"):
            with patch("kubepath.cli.get_console") as mock_console:
                mock_console.return_value = MagicMock()
                result = interactive_concepts(1, concepts, chapter_meta)
                assert result == "quit"

    def test_returns_completed_on_completion(self):
        """Test that completing chapter returns 'completed'."""
        concepts = [{"title": "Test", "content": "Content"}]
        chapter_meta = {"number": 1, "title": "Test Chapter"}

        # Press 'n' at the last (and only) concept
        with patch("kubepath.cli.get_user_input", return_value="n"):
            with patch("kubepath.cli.get_console") as mock_console:
                with patch("kubepath.cli.clear_progress"):
                    mock_console.return_value = MagicMock()
                    result = interactive_concepts(1, concepts, chapter_meta)
                    assert result == "completed"

    def test_returns_completed_when_no_next_chapter(self):
        """Test that completing last chapter returns 'completed'."""
        concepts = [{"title": "Test", "content": "Content"}]
        chapter_meta = {"number": 1, "title": "Test Chapter"}

        with patch("kubepath.cli.get_user_input", return_value="n"):
            with patch("kubepath.cli.get_console") as mock_console:
                with patch("kubepath.cli.clear_progress"):
                    mock_console.return_value = MagicMock()
                    result = interactive_concepts(1, concepts, chapter_meta)
                    assert result == "completed"

    def test_returns_previous_on_p_at_start(self):
        """Test that pressing 'p' at first concept returns 'previous'."""
        concepts = [{"title": "Test", "content": "Content"}]
        chapter_meta = {"number": 2, "title": "Test Chapter"}

        with patch("kubepath.cli.get_user_input", return_value="p"):
            with patch("kubepath.cli.get_console") as mock_console:
                with patch("kubepath.cli.get_previous_chapter", return_value=1):
                    mock_console.return_value = MagicMock()
                    result = interactive_concepts(2, concepts, chapter_meta)
                    assert result == "previous"  # Indicates go to previous chapter

    def test_start_from_last_parameter(self):
        """Test that start_from_last starts from the last concept."""
        concepts = [
            {"title": "Concept 1", "content": "Content 1"},
            {"title": "Concept 2", "content": "Content 2"},
        ]
        chapter_meta = {"number": 1, "title": "Test Chapter"}

        # Should start at concept 2 (index 1), 'p' goes to concept 1, 'q' quits
        inputs = iter(["p", "q"])

        with patch("kubepath.cli.get_user_input", side_effect=lambda: next(inputs)):
            with patch("kubepath.cli.get_console") as mock_console:
                with patch("kubepath.cli.save_progress") as mock_save:
                    mock_console.return_value = MagicMock()
                    interactive_concepts(1, concepts, chapter_meta, start_from_last=True)
                    # Should save progress at index 0 when moving back
                    mock_save.assert_called()


class TestGetNextChapter:
    """Tests for get_next_chapter function."""

    def test_returns_next_chapter(self):
        """Test returns the next chapter number."""
        with patch("kubepath.cli.get_available_chapters", return_value=[1, 2, 3]):
            result = get_next_chapter(1)
            assert result == 2

    def test_returns_none_at_last_chapter(self):
        """Test returns None when at last chapter."""
        with patch("kubepath.cli.get_available_chapters", return_value=[1, 2, 3]):
            result = get_next_chapter(3)
            assert result is None

    def test_returns_none_for_unknown_chapter(self):
        """Test returns None for chapter not in list."""
        with patch("kubepath.cli.get_available_chapters", return_value=[1, 2, 3]):
            result = get_next_chapter(99)
            assert result is None

    def test_handles_non_sequential_chapters(self):
        """Test works with non-sequential chapter numbers."""
        with patch("kubepath.cli.get_available_chapters", return_value=[1, 5, 10]):
            result = get_next_chapter(5)
            assert result == 10


class TestGetPreviousChapter:
    """Tests for get_previous_chapter function."""

    def test_returns_previous_chapter(self):
        """Test returns the previous chapter number."""
        with patch("kubepath.cli.get_available_chapters", return_value=[1, 2, 3]):
            result = get_previous_chapter(2)
            assert result == 1

    def test_returns_none_at_first_chapter(self):
        """Test returns None when at first chapter."""
        with patch("kubepath.cli.get_available_chapters", return_value=[1, 2, 3]):
            result = get_previous_chapter(1)
            assert result is None

    def test_returns_none_for_unknown_chapter(self):
        """Test returns None for chapter not in list."""
        with patch("kubepath.cli.get_available_chapters", return_value=[1, 2, 3]):
            result = get_previous_chapter(99)
            assert result is None

    def test_handles_non_sequential_chapters(self):
        """Test works with non-sequential chapter numbers."""
        with patch("kubepath.cli.get_available_chapters", return_value=[1, 5, 10]):
            result = get_previous_chapter(10)
            assert result == 5


class TestListChaptersCommand:
    """Tests for the enhanced list command."""

    def test_list_shows_available_chapters(self):
        """Test list shows available chapters."""
        result = runner.invoke(app, ["list"], input="q\n")
        assert result.exit_code == 0
        assert "Browse Chapters" in result.stdout

    def test_list_allows_quit(self):
        """Test list allows quitting with 'q'."""
        result = runner.invoke(app, ["list"], input="q\n")
        assert result.exit_code == 0

    def test_list_allows_empty_input_to_quit(self):
        """Test list allows empty input to quit."""
        result = runner.invoke(app, ["list"], input="\n")
        assert result.exit_code == 0


class TestDoctorCommand:
    """Tests for the doctor command."""

    def test_doctor_command_exists(self):
        """Test that doctor command is registered."""
        result = runner.invoke(app, ["--help"])
        assert "doctor" in result.stdout

    def test_doctor_shows_environment_check(self):
        """Test doctor shows environment check header."""
        with patch("kubepath.cli.detect_os") as mock_detect:
            with patch("kubepath.cli.check_kubectl_installed", return_value=False):
                mock_detect.return_value = MagicMock(
                    system="Darwin", name="macos", is_wsl=False
                )
                # Doctor now waits for Enter to return
                result = runner.invoke(app, ["doctor"], input="\n")
                assert result.exit_code == 0
                assert "Environment Check" in result.stdout

    def test_doctor_shows_os_info(self):
        """Test doctor displays OS information."""
        with patch("kubepath.cli.detect_os") as mock_detect:
            with patch("kubepath.cli.check_kubectl_installed", return_value=False):
                with patch("kubepath.cli.show_kubectl_install"):
                    mock_detect.return_value = MagicMock(
                        system="Darwin", name="macos", is_wsl=False
                    )
                    result = runner.invoke(app, ["doctor"])
                    assert "OS" in result.stdout
                    assert "Darwin" in result.stdout

    def test_doctor_shows_kubectl_not_found(self):
        """Test doctor shows kubectl not found."""
        with patch("kubepath.cli.detect_os") as mock_detect:
            with patch("kubepath.cli.check_kubectl_installed", return_value=False):
                with patch("kubepath.cli.show_kubectl_install"):
                    mock_detect.return_value = MagicMock(
                        system="Darwin", name="macos", is_wsl=False
                    )
                    result = runner.invoke(app, ["doctor"])
                    assert "kubectl" in result.stdout.lower()

    def test_doctor_shows_cluster_running(self):
        """Test doctor shows cluster is running."""
        with patch("kubepath.cli.detect_os") as mock_detect:
            with patch("kubepath.cli.check_kubectl_installed", return_value=True):
                with patch("kubepath.cli.detect_k8s_environment") as mock_env:
                    mock_detect.return_value = MagicMock(
                        system="Darwin", name="macos", is_wsl=False
                    )
                    mock_env.return_value = MagicMock(
                        context="minikube",
                        provider="minikube",
                        is_running=True,
                    )
                    result = runner.invoke(app, ["doctor"])
                    assert "ready" in result.stdout.lower()

    def test_doctor_shows_cluster_not_responding(self):
        """Test doctor shows cluster not responding."""
        with patch("kubepath.cli.detect_os") as mock_detect:
            with patch("kubepath.cli.check_kubectl_installed", return_value=True):
                with patch("kubepath.cli.detect_k8s_environment") as mock_env:
                    mock_detect.return_value = MagicMock(
                        system="Darwin", name="macos", is_wsl=False
                    )
                    mock_env.return_value = MagicMock(
                        context="minikube",
                        provider="minikube",
                        is_running=False,
                    )
                    result = runner.invoke(app, ["doctor"])
                    assert "not responding" in result.stdout.lower()

    def test_doctor_shows_no_context(self):
        """Test doctor shows no context configured."""
        with patch("kubepath.cli.detect_os") as mock_detect:
            with patch("kubepath.cli.check_kubectl_installed", return_value=True):
                with patch("kubepath.cli.detect_k8s_environment", return_value=None):
                    with patch("kubepath.cli.show_setup_guide"):
                        mock_detect.return_value = MagicMock(
                            system="Darwin", name="macos", is_wsl=False
                        )
                        result = runner.invoke(app, ["doctor"])
                        assert "Context" in result.stdout


class TestPracticeCommand:
    """Tests for the practice command."""

    def test_practice_command_exists(self):
        """Test that practice command is registered."""
        result = runner.invoke(app, ["--help"])
        assert "practice" in result.stdout

    def test_practice_requires_chapter_argument(self):
        """Test that practice command requires chapter argument."""
        result = runner.invoke(app, ["practice"])
        assert result.exit_code != 0
        assert "Missing argument" in result.output

    def test_practice_shows_kubectl_not_found(self):
        """Test practice shows kubectl not found and allows skip."""
        with patch("kubepath.cli.check_kubectl_installed", return_value=False):
            # User skips (s) - this now goes to scenarios, then quiz, then completed
            # Quit (q) at scenarios section
            result = runner.invoke(app, ["practice", "1"], input="s\nq\n")
            # Should show kubectl check in environment check
            assert "kubectl" in result.stdout.lower()

    def test_practice_shows_theory_mode_skip(self):
        """Test practice shows theory mode skip message when hands-on mode is disabled."""
        with patch("kubepath.cli.check_kubectl_installed", return_value=True):
            with patch("kubepath.cli.detect_k8s_environment", return_value=None):
                with patch("kubepath.cli.get_hands_on_mode", return_value=False):
                    result = runner.invoke(app, ["practice", "1"], input="\n\nq\n")
                # Should show theory mode message
                assert "theory mode" in result.stdout.lower() or "skipping" in result.stdout.lower()

    def test_practice_fails_for_nonexistent_chapter(self):
        """Test practice fails for nonexistent chapter."""
        with patch("kubepath.cli.check_kubectl_installed", return_value=True):
            with patch("kubepath.cli.detect_k8s_environment") as mock_env:
                mock_env.return_value = MagicMock(is_running=True)
                result = runner.invoke(app, ["practice", "999"])
                assert result.exit_code != 0
                assert "not found" in result.stdout.lower()

    def test_practice_skips_to_complete_when_no_practices(self):
        """Test practice skips to chapter complete when no practices defined."""
        with patch("kubepath.cli.load_chapter") as mock_load:
            mock_load.return_value = {
                "chapter": {"number": 1, "title": "Test"},
                "concepts": [{"title": "Test", "content": "Test"}],
                # No command_practice key
            }
            # Should go straight to chapter complete, then quit
            result = runner.invoke(app, ["practice", "1"], input="q\n")
            assert result.exit_code == 0
            # Should show chapter completion screen
            assert "chapter finished" in result.stdout.lower()

    def test_practice_with_valid_chapter_quit_immediately(self):
        """Test practice with valid chapter, quit immediately."""
        with patch("kubepath.cli.check_kubectl_installed", return_value=True):
            with patch("kubepath.cli.detect_k8s_environment") as mock_env:
                with patch("kubepath.cli.load_chapter") as mock_load:
                    mock_env.return_value = MagicMock(is_running=True, provider="minikube")
                    mock_load.return_value = {
                        "chapter": {"number": 1, "title": "Test Chapter"},
                        "concepts": [{"title": "Test", "content": "Test"}],
                        "command_practice": [
                            {
                                "id": "cmd-01",
                                "title": "Test Practice",
                                "instructions": "Run a command",
                                "command_hint": "echo test",
                                "validation": {
                                    "type": "command_output",
                                    "command": "echo test",
                                    "expected_contains": "test",
                                },
                                "points": 10,
                            }
                        ],
                    }
                    result = runner.invoke(app, ["practice", "1"], input="q\n")
                    assert result.exit_code == 0


class TestInteractivePractice:
    """Tests for interactive_practice function."""

    def test_resumes_completed_items_by_id_after_reordering(self):
        from kubepath.cli import interactive_practice
        from kubepath.k8s.validator import ValidationResult
        from kubepath.utils.progress import load_practice_state, load_progress

        first = {"id": "one", "title": "One", "instructions": "One",
                 "command_hint": "echo one",
                 "validation": {"expected_contains": "one"}, "points": 10}
        second = {"id": "two", "title": "Two", "instructions": "Two",
                  "command_hint": "echo two",
                  "validation": {"expected_contains": "two"}, "points": 15}
        chapter_meta = {"number": 1, "title": "Test Chapter"}

        with patch("kubepath.cli.get_console", return_value=MagicMock()), \
             patch("kubepath.cli.execute_command",
                   side_effect=lambda command, timeout=30: ValidationResult(True, "OK", command)), \
             patch("builtins.input", return_value=""):
            with patch("kubepath.cli.get_command_input", side_effect=["echo one", "q"]):
                assert interactive_practice(1, [first, second], chapter_meta) == "quit"
            assert load_practice_state(1) == {
                "current_id": "two", "completed_ids": ["one"],
                "earned_points": {"one": 10},
            }
            with patch("kubepath.cli.get_command_input", side_effect=["echo two", "n"]):
                assert interactive_practice(1, [second, {**first, "points": 100}], chapter_meta) == "passed"

        assert load_practice_state(1) is None
        assert load_progress()["chapters"]["1"]["practice_best_score"] == 25

    def test_quits_on_q(self):
        """Test that 'q' quits the practice loop."""
        from kubepath.cli import interactive_practice

        practices = [{
            "title": "Test",
            "instructions": "Test",
            "command_hint": "echo test",
            "validation": {"type": "command_output", "command": "echo test"},
            "points": 10,
        }]
        chapter_meta = {"number": 1, "title": "Test Chapter"}

        with patch("kubepath.cli.get_command_input", return_value="q"):
            with patch("kubepath.cli.get_console") as mock_console:
                mock_console.return_value = MagicMock()
                result = interactive_practice(1, practices, chapter_meta)
                assert result == "quit"

    def test_skip_advances_to_next(self):
        """Test that 's' advances to next practice."""
        from kubepath.cli import interactive_practice

        practices = [
            {"title": "Practice 1", "instructions": "Test", "command_hint": "echo 1", "points": 10},
            {"title": "Practice 2", "instructions": "Test", "command_hint": "echo 2", "points": 10},
        ]
        chapter_meta = {"number": 1, "title": "Test Chapter"}

        # Skip first, then quit
        inputs = iter(["s", "q"])

        with patch("kubepath.cli.get_command_input", side_effect=lambda *_: next(inputs)):
            with patch("kubepath.cli.get_console") as mock_console:
                mock_console.return_value = MagicMock()
                result = interactive_practice(1, practices, chapter_meta)
                assert result == "quit"

    def test_typing_command_executes_it(self):
        """Test that typing a command executes it and validates output."""
        from kubepath.cli import interactive_practice

        practices = [{
            "title": "Test",
            "instructions": "Test",
            "command_hint": "echo test",
            "validation": {"type": "command_output", "command": "echo test", "expected_contains": "hello"},
            "points": 10,
        }]
        chapter_meta = {"number": 1, "title": "Test Chapter"}

        # Type a command, then quit
        inputs = iter(["echo hello", "q"])
        mock_result = MagicMock()
        mock_result.success = True
        mock_result.output = "hello world"
        mock_result.message = "OK"

        with patch("kubepath.cli.get_command_input", side_effect=lambda *_: next(inputs)):
            with patch("kubepath.cli.execute_command", return_value=mock_result):
                with patch("kubepath.cli.get_console") as mock_console:
                    mock_console.return_value = MagicMock()
                    with patch("builtins.input", return_value=""):
                        result = interactive_practice(1, practices, chapter_meta)
                        # All practice items were solved, so the stage passed.
                        assert result == "passed"

    def test_previous_goes_back(self):
        """Test that 'p' goes to previous practice."""
        from kubepath.cli import interactive_practice

        practices = [
            {"title": "Practice 1", "instructions": "Test", "command_hint": "echo 1", "points": 10},
            {"title": "Practice 2", "instructions": "Test", "command_hint": "echo 2", "points": 10},
        ]
        chapter_meta = {"number": 1, "title": "Test Chapter"}

        # Skip to second, go back, then quit
        inputs = iter(["s", "p", "q"])

        with patch("kubepath.cli.get_command_input", side_effect=lambda *_: next(inputs)):
            with patch("kubepath.cli.get_console") as mock_console:
                mock_console.return_value = MagicMock()
                result = interactive_practice(1, practices, chapter_meta)
                assert result == "quit"


def test_stale_quiz_state_is_rejected_after_content_change():
    from kubepath.cli import _saved_quiz_matches_content
    quiz_data = {"questions": [{"type": "true_false", "question": "Current question", "correct": True}]}
    assert _saved_quiz_matches_content({"questions": [{"type": "true_false", "question": "Current question"}]}, quiz_data)
    assert not _saved_quiz_matches_content({"questions": [{"type": "command_challenge", "question": "Old question"}]}, quiz_data)
    assert _saved_quiz_matches_content({"questions": [{"type": "true_false", "question": "Old error-bank question", "_from_error_bank": True}]}, quiz_data)
