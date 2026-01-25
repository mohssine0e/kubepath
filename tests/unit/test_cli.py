"""Unit tests for kubepath CLI."""

import pytest
from unittest.mock import patch, MagicMock
from typer.testing import CliRunner

from kubepath.cli import app, get_user_input, interactive_concepts, get_next_chapter, get_previous_chapter


runner = CliRunner()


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
        assert "Available chapters" in result.stdout


class TestResetCommand:
    """Tests for the reset command."""

    def test_reset_command_exists(self):
        """Test that reset command is registered."""
        result = runner.invoke(app, ["--help"])
        assert "reset" in result.stdout

    def test_reset_runs_successfully(self):
        """Test that reset command runs without error."""
        result = runner.invoke(app, ["reset", "1"])
        assert result.exit_code == 0
        assert "Progress reset" in result.stdout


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

    def test_returns_none_on_quit(self):
        """Test that quitting returns None."""
        concepts = [{"title": "Test", "content": "Content"}]
        chapter_meta = {"number": 1, "title": "Test Chapter"}

        with patch("kubepath.cli.get_user_input", return_value="q"):
            with patch("kubepath.cli.get_console") as mock_console:
                mock_console.return_value = MagicMock()
                result = interactive_concepts(1, concepts, chapter_meta)
                assert result is None

    def test_returns_next_chapter_on_completion(self):
        """Test that completing chapter returns next chapter number."""
        concepts = [{"title": "Test", "content": "Content"}]
        chapter_meta = {"number": 1, "title": "Test Chapter"}

        # Press 'n' at the last (and only) concept
        with patch("kubepath.cli.get_user_input", return_value="n"):
            with patch("kubepath.cli.get_console") as mock_console:
                with patch("kubepath.cli.get_next_chapter", return_value=2):
                    with patch("kubepath.cli.clear_progress"):
                        mock_console.return_value = MagicMock()
                        result = interactive_concepts(1, concepts, chapter_meta)
                        assert result == 2

    def test_returns_none_when_no_next_chapter(self):
        """Test that completing last chapter returns None."""
        concepts = [{"title": "Test", "content": "Content"}]
        chapter_meta = {"number": 1, "title": "Test Chapter"}

        with patch("kubepath.cli.get_user_input", return_value="n"):
            with patch("kubepath.cli.get_console") as mock_console:
                with patch("kubepath.cli.get_next_chapter", return_value=None):
                    with patch("kubepath.cli.clear_progress"):
                        mock_console.return_value = MagicMock()
                        result = interactive_concepts(1, concepts, chapter_meta)
                        assert result is None

    def test_returns_negative_previous_chapter_on_p_at_start(self):
        """Test that pressing 'p' at first concept returns negative previous chapter."""
        concepts = [{"title": "Test", "content": "Content"}]
        chapter_meta = {"number": 2, "title": "Test Chapter"}

        with patch("kubepath.cli.get_user_input", return_value="p"):
            with patch("kubepath.cli.get_console") as mock_console:
                with patch("kubepath.cli.get_previous_chapter", return_value=1):
                    mock_console.return_value = MagicMock()
                    result = interactive_concepts(2, concepts, chapter_meta)
                    assert result == -1  # Negative indicates go to last concept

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
        assert "Available chapters" in result.stdout

    def test_list_allows_quit(self):
        """Test list allows quitting with 'q'."""
        result = runner.invoke(app, ["list"], input="q\n")
        assert result.exit_code == 0

    def test_list_allows_empty_input_to_quit(self):
        """Test list allows empty input to quit."""
        result = runner.invoke(app, ["list"], input="\n")
        assert result.exit_code == 0
