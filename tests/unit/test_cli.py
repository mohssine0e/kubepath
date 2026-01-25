"""Unit tests for kubepath CLI."""

import pytest
from unittest.mock import patch, MagicMock
from typer.testing import CliRunner

from kubepath.cli import app, get_user_input, interactive_concepts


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
        result = runner.invoke(app, ["list"])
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
