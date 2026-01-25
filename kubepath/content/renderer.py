"""Content renderer for kubepath using Rich."""

from typing import Any

from rich.console import Console
from rich.markdown import Markdown
from rich.panel import Panel
from rich.progress_bar import ProgressBar
from rich.table import Table
from rich.text import Text

from kubepath.console import get_console


def render_concepts(concepts: list[dict[str, Any]], console: Console | None = None) -> None:
    """Render a list of concepts to the console.

    Args:
        concepts: List of concept dictionaries with 'title', 'content', and optional 'key_points'.
        console: Optional Rich console to use. If None, uses the global console.
    """
    if console is None:
        console = get_console()

    for i, concept in enumerate(concepts):
        render_concept(concept, i + 1, len(concepts), console)
        console.print()  # Add spacing between concepts


def render_concept(
    concept: dict[str, Any],
    index: int,
    total: int,
    console: Console | None = None,
) -> None:
    """Render a single concept to the console.

    Args:
        concept: Concept dictionary with 'title', 'content', and optional 'key_points'.
        index: The concept number (1-based).
        total: Total number of concepts.
        console: Optional Rich console to use.
    """
    if console is None:
        console = get_console()

    title = concept.get("title", "Untitled")
    content = concept.get("content", "")
    key_points = concept.get("key_points", [])

    # Create the panel title with progress indicator
    panel_title = f"[chapter]{index}/{total}[/chapter] {title}"

    # Render content as markdown
    md_content = Markdown(content)

    # Create panel with content
    panel = Panel(
        md_content,
        title=panel_title,
        title_align="left",
        border_style="cyan",
        padding=(1, 2),
    )
    console.print(panel)

    # Render key points if present
    if key_points:
        render_key_points(key_points, console)


def render_key_points(key_points: list[str], console: Console | None = None) -> None:
    """Render key points as a bullet list.

    Args:
        key_points: List of key point strings.
        console: Optional Rich console to use.
    """
    if console is None:
        console = get_console()

    console.print("[success]Key Points:[/success]")
    for point in key_points:
        console.print(f"  [success]•[/success] {point}")


def render_chapter_header(
    chapter: dict[str, Any],
    console: Console | None = None,
) -> None:
    """Render the chapter header.

    Args:
        chapter: Chapter metadata dictionary with 'number', 'title', 'description'.
        console: Optional Rich console to use.
    """
    if console is None:
        console = get_console()

    number = chapter.get("number", "?")
    title = chapter.get("title", "Untitled")
    description = chapter.get("description", "")

    console.print()
    console.print(f"[chapter]Chapter {number}: {title}[/chapter]")
    if description:
        console.print(f"[hint]{description}[/hint]")
    console.print()


def render_progress_bar(
    index: int,
    total: int,
    console: Console | None = None,
) -> None:
    """Render a progress bar showing concept completion.

    Args:
        index: Current concept index (1-based).
        total: Total number of concepts.
        console: Optional Rich console to use.
    """
    if console is None:
        console = get_console()

    percentage = int((index / total) * 100)

    # Create progress bar with styling
    progress_bar = ProgressBar(
        total=total,
        completed=index,
        width=16,
        complete_style="cyan",
        finished_style="bold green",
    )

    # Use Table.grid for inline layout
    table = Table.grid(padding=(0, 1))
    table.add_column()  # Label
    table.add_column()  # Progress bar
    table.add_column()  # Status text

    table.add_row(
        Text("Progress:", style="cyan"),
        progress_bar,
        Text(f"{index}/{total} ({percentage}%)", style="dim italic"),
    )

    console.print()
    console.print(table)


def render_navigation_help(
    index: int,
    total: int,
    console: Console | None = None,
) -> None:
    """Render navigation help for interactive mode.

    Args:
        index: Current concept index (1-based).
        total: Total number of concepts.
        console: Optional Rich console to use.
    """
    if console is None:
        console = get_console()

    console.print()

    # Build navigation options
    # Use backslash to escape brackets: \[ becomes literal [
    nav_parts = []
    if index > 1:
        nav_parts.append("[info]\\[p][/info]rev")
    if index < total:
        nav_parts.append("[info]\\[n][/info]ext")
    nav_parts.append("[info]\\[q][/info]uit")

    nav_text = "  ".join(nav_parts)
    console.print(nav_text)
