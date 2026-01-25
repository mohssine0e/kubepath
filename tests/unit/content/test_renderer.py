"""Unit tests for content renderer."""

import re
import pytest
from io import StringIO
from unittest.mock import patch, MagicMock

from rich.console import Console

from kubepath.content.renderer import (
    render_concepts,
    render_concept,
    render_key_points,
    render_chapter_header,
    render_navigation_help,
    render_progress_bar,
)


def strip_ansi(text: str) -> str:
    """Remove ANSI escape codes from text."""
    ansi_pattern = re.compile(r'\x1b\[[0-9;]*m')
    return ansi_pattern.sub('', text)


def make_test_console() -> tuple[Console, StringIO]:
    """Create a test console that captures output."""
    output = StringIO()
    console = Console(file=output, force_terminal=True, width=80)
    return console, output


class TestRenderConcepts:
    """Tests for render_concepts function."""

    def test_renders_all_concepts(self):
        """Test that all concepts are rendered."""
        console, output = make_test_console()
        concepts = [
            {"title": "Concept 1", "content": "Content 1"},
            {"title": "Concept 2", "content": "Content 2"},
        ]

        render_concepts(concepts, console)

        result = output.getvalue()
        assert "Concept 1" in result
        assert "Concept 2" in result
        assert "Content 1" in result
        assert "Content 2" in result

    def test_renders_with_progress(self):
        """Test that progress indicators are shown."""
        console, output = make_test_console()
        concepts = [
            {"title": "First", "content": "A"},
            {"title": "Second", "content": "B"},
        ]

        render_concepts(concepts, console)

        result = output.getvalue()
        assert "1/2" in result
        assert "2/2" in result

    def test_empty_concepts_list(self):
        """Test that empty list renders nothing."""
        console, output = make_test_console()
        render_concepts([], console)
        # Should not raise, just output nothing
        assert output.getvalue().strip() == ""


class TestRenderConcept:
    """Tests for render_concept function."""

    def test_renders_title(self):
        """Test that concept title is rendered."""
        console, output = make_test_console()
        concept = {"title": "My Title", "content": "My content"}

        render_concept(concept, 1, 1, console)

        assert "My Title" in output.getvalue()

    def test_renders_content(self):
        """Test that concept content is rendered."""
        console, output = make_test_console()
        concept = {"title": "Title", "content": "This is the **content**"}

        render_concept(concept, 1, 1, console)

        # Content should appear (markdown rendered)
        result = output.getvalue()
        assert "content" in result.lower()

    def test_renders_key_points(self):
        """Test that key points are rendered when present."""
        console, output = make_test_console()
        concept = {
            "title": "Title",
            "content": "Content",
            "key_points": ["Point A", "Point B"],
        }

        render_concept(concept, 1, 1, console)

        result = output.getvalue()
        assert "Key Points" in result
        assert "Point A" in result
        assert "Point B" in result

    def test_handles_missing_key_points(self):
        """Test that missing key points are handled gracefully."""
        console, output = make_test_console()
        concept = {"title": "Title", "content": "Content"}

        render_concept(concept, 1, 1, console)

        # Should not contain "Key Points" section
        assert "Key Points" not in output.getvalue()

    def test_handles_empty_key_points(self):
        """Test that empty key points list is handled gracefully."""
        console, output = make_test_console()
        concept = {"title": "Title", "content": "Content", "key_points": []}

        render_concept(concept, 1, 1, console)

        assert "Key Points" not in output.getvalue()


class TestRenderKeyPoints:
    """Tests for render_key_points function."""

    def test_renders_bullet_points(self):
        """Test that key points are rendered as bullets."""
        console, output = make_test_console()
        points = ["First point", "Second point"]

        render_key_points(points, console)

        result = output.getvalue()
        assert "First point" in result
        assert "Second point" in result
        assert "•" in result  # Bullet character

    def test_renders_header(self):
        """Test that Key Points header is shown."""
        console, output = make_test_console()
        render_key_points(["Point"], console)

        assert "Key Points" in output.getvalue()


class TestRenderChapterHeader:
    """Tests for render_chapter_header function."""

    def test_renders_chapter_number_and_title(self):
        """Test that chapter number and title are rendered."""
        console, output = make_test_console()
        chapter = {
            "number": 1,
            "title": "Getting Started",
            "description": "An introduction",
        }

        render_chapter_header(chapter, console)

        result = output.getvalue()
        # Check for "Chapter" and "1" separately due to ANSI codes
        assert "Chapter" in result
        assert "1" in result
        assert "Getting Started" in result

    def test_renders_description(self):
        """Test that description is rendered when present."""
        console, output = make_test_console()
        chapter = {
            "number": 2,
            "title": "Advanced Topics",
            "description": "Deep dive into advanced features",
        }

        render_chapter_header(chapter, console)

        assert "Deep dive" in output.getvalue()

    def test_handles_missing_description(self):
        """Test that missing description is handled gracefully."""
        console, output = make_test_console()
        chapter = {"number": 1, "title": "Basics"}

        # Should not raise
        render_chapter_header(chapter, console)
        assert "Basics" in output.getvalue()


class TestRenderProgressBar:
    """Tests for render_progress_bar function."""

    def test_shows_progress_label(self):
        """Test that Progress: label is shown."""
        console, output = make_test_console()
        render_progress_bar(2, 4, console)
        assert "Progress" in output.getvalue()

    def test_shows_fraction(self):
        """Test that index/total fraction is shown."""
        console, output = make_test_console()
        render_progress_bar(2, 4, console)
        assert "2/4" in output.getvalue()

    def test_shows_percentage(self):
        """Test that percentage is shown."""
        console, output = make_test_console()
        render_progress_bar(2, 4, console)
        assert "50%" in output.getvalue()

    def test_progress_at_start(self):
        """Test progress bar at first concept."""
        console, output = make_test_console()
        render_progress_bar(1, 4, console)
        result = output.getvalue()
        assert "1/4" in result
        assert "25%" in result

    def test_progress_at_end(self):
        """Test progress bar at last concept."""
        console, output = make_test_console()
        render_progress_bar(4, 4, console)
        result = output.getvalue()
        assert "4/4" in result
        assert "100%" in result

    def test_single_concept(self):
        """Test progress bar with single concept."""
        console, output = make_test_console()
        render_progress_bar(1, 1, console)
        result = output.getvalue()
        assert "1/1" in result
        assert "100%" in result


class TestRenderNavigationHelp:
    """Tests for render_navigation_help function."""

    def test_shows_all_options_in_middle(self):
        """Test that all nav options shown when in middle of concepts."""
        console, output = make_test_console()

        render_navigation_help(2, 4, console)

        result = strip_ansi(output.getvalue())
        assert "[p]" in result  # prev
        assert "[n]" in result  # next
        assert "[q]" in result  # quit

    def test_no_prev_on_first_concept(self):
        """Test that prev is not shown on first concept."""
        console, output = make_test_console()

        render_navigation_help(1, 4, console)

        result = strip_ansi(output.getvalue())
        # Should have next and quit, but no prev
        assert "[n]" in result
        assert "[q]" in result
        assert "[p]" not in result

    def test_no_next_on_last_concept(self):
        """Test that next is not shown on last concept."""
        console, output = make_test_console()

        render_navigation_help(4, 4, console)

        result = strip_ansi(output.getvalue())
        assert "[p]" in result  # prev
        assert "[q]" in result  # quit
        assert "[n]" not in result  # no next on last

    def test_single_concept_only_quit(self):
        """Test that only quit shown for single concept."""
        console, output = make_test_console()

        render_navigation_help(1, 1, console)

        result = strip_ansi(output.getvalue())
        assert "[q]" in result
        assert "[p]" not in result  # no prev on single
        assert "[n]" not in result  # no next on single
