"""Concise chapter takeaways for review and theory completion."""

from typing import Any

from rich.console import Console
from rich.panel import Panel
from rich.text import Text

from kubepath.console import get_console


def get_chapter_takeaways(chapter_data: dict[str, Any]) -> list[str]:
    """Prefer an authored recap; otherwise use one key point per concept."""
    authored = chapter_data.get("chapter_summary")
    if authored:
        return authored
    return [
        concept["key_points"][0]
        for concept in chapter_data.get("concepts", [])
        if concept.get("key_points")
    ]


def render_chapter_summary(
    chapter_data: dict[str, Any], console: Console | None = None,
) -> None:
    """Show a short recap without changing learner progress."""
    if console is None:
        console = get_console()
    chapter = chapter_data["chapter"]
    points = get_chapter_takeaways(chapter_data)
    body = Text("\n".join(f"{index}. {point}" for index, point in enumerate(points, 1)))
    from kubepath.content.renderer import priority_label
    priority = chapter.get("priority")
    difficulty = chapter.get("difficulty")
    tags = [priority_label(priority)] if priority else []
    if difficulty:
        tags.append(str(difficulty).capitalize())
    priority_text = f" · {' · '.join(tags)}" if tags else ""
    console.print(Panel(body, title=f"Chapter {chapter['number']}: Key Takeaways{priority_text}", border_style="green"))
