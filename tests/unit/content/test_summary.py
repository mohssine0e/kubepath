"""Chapter summaries can be reviewed without learner state."""

from io import StringIO

from rich.console import Console

from kubepath.content.loader import load_chapter
from kubepath.content.summary import get_chapter_takeaways, render_chapter_summary


def test_chapter_20_uses_authored_takeaways():
    chapter = load_chapter(20)
    points = get_chapter_takeaways(chapter)
    assert len(points) == 3
    assert any("subPath" in point for point in points)


def test_other_chapters_fall_back_to_concept_key_points():
    chapter = load_chapter(1)
    points = get_chapter_takeaways(chapter)
    assert len(points) == len(chapter["concepts"])
    assert points[0] == chapter["concepts"][0]["key_points"][0]


def test_summary_renders_chapter_number_and_points():
    chapter = load_chapter(20)
    output = StringIO()
    render_chapter_summary(chapter, Console(file=output, width=100, force_terminal=False))
    rendered = output.getvalue()
    assert "Chapter 20: Key Takeaways" in rendered
    assert "subPath" in rendered
