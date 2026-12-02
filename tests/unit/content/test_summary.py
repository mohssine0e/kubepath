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


def test_legacy_chapter_without_authored_summary_falls_back_to_key_points():
    chapter = load_chapter(1)
    chapter.pop("chapter_summary")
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


def test_chapter_20_scenario_checks_configmap_and_running_pod():
    chapter = load_chapter(20)
    scenario = next(item for item in chapter["scenarios"] if item["id"] == "scenario-02")
    checks = scenario["solution_validation"]["checks"]
    assert len(checks) == 2
    assert all(check["expected_equals"] == "debug" for check in checks)
    assert "configmap update-config" in checks[0]["command"]
    assert "exec deployment/update-app" in checks[1]["command"]
    assert len(chapter["quiz"]["questions"]) == 10


def test_chapter_21_teaches_current_secret_model():
    chapter = load_chapter(21)
    points = get_chapter_takeaways(chapter)
    assert any("not created automatically" in point for point in points)
    assert len(chapter["quiz"]["questions"]) == 10
