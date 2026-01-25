"""CLI application for kubepath."""

import typer

from kubepath.console import get_console, print_banner
from kubepath.content import (
    load_chapter,
    ChapterNotFoundError,
    ChapterValidationError,
    render_concept,
    render_chapter_header,
    render_navigation_help,
    render_progress_bar,
)
from kubepath.utils import get_current_concept, save_progress, clear_progress

app = typer.Typer(
    name="kubepath",
    help="Interactive CLI application for learning Kubernetes",
    add_completion=False,
    no_args_is_help=True,
)


def get_user_input() -> str:
    """Get single character input from user."""
    try:
        user_input = input("> ").strip().lower()
        return user_input[0] if user_input else ""
    except (EOFError, KeyboardInterrupt):
        return "q"


def interactive_concepts(
    chapter_num: int,
    concepts: list[dict],
    chapter_meta: dict,
) -> None:
    """Run interactive concept navigation.

    Args:
        chapter_num: The chapter number.
        concepts: List of concept dictionaries.
        chapter_meta: Chapter metadata dictionary.
    """
    console = get_console()
    total = len(concepts)

    # Load saved progress
    current_index = get_current_concept(chapter_num)

    # Ensure index is valid
    if current_index >= total:
        current_index = 0

    while True:
        # Clear screen for clean display
        console.clear()
        print_banner()
        render_chapter_header(chapter_meta, console)

        # Render current concept (1-based for display)
        render_concept(concepts[current_index], current_index + 1, total, console)

        # Render progress bar
        render_progress_bar(current_index + 1, total, console)

        # Render navigation help
        render_navigation_help(current_index + 1, total, console)

        # Get user input
        user_input = get_user_input()

        if user_input == "n":
            # Next concept
            if current_index < total - 1:
                current_index += 1
                save_progress(chapter_num, current_index)
            else:
                # At the end - show completion message
                console.clear()
                print_banner()
                render_chapter_header(chapter_meta, console)
                console.print("\n[success]🎉 Congratulations![/success]")
                console.print("[success]You've completed all concepts in this chapter![/success]")
                console.print("\n[hint]More features coming soon: command practice, scenarios, and quiz![/hint]")
                # Clear progress for this chapter since they finished
                clear_progress(chapter_num)
                break

        elif user_input == "p":
            # Previous concept
            if current_index > 0:
                current_index -= 1
                save_progress(chapter_num, current_index)

        elif user_input == "q":
            # Quit - save progress
            save_progress(chapter_num, current_index)
            console.print("\n[info]Progress saved. Run 'kubepath start {0}' to continue.[/info]".format(chapter_num))
            break

        elif user_input == "r":
            # Reset progress (hidden command)
            current_index = 0
            save_progress(chapter_num, current_index)

        # For any other input, just redraw


@app.command()
def start(
    chapter: int = typer.Argument(..., help="Chapter number to start"),
    reset: bool = typer.Option(False, "--reset", "-r", help="Reset progress and start from beginning"),
):
    """Start learning a chapter interactively."""
    console = get_console()

    try:
        chapter_data = load_chapter(chapter)
    except ChapterNotFoundError as e:
        print_banner()
        console.print(f"[error]Error: {e}[/error]")
        console.print("\n[hint]Use 'kubepath list' to see available chapters.[/hint]")
        raise typer.Exit(1)
    except ChapterValidationError as e:
        print_banner()
        console.print(f"[error]Invalid chapter file: {e}[/error]")
        raise typer.Exit(1)

    # Reset progress if requested
    if reset:
        clear_progress(chapter)

    # Run interactive navigation
    interactive_concepts(
        chapter_num=chapter,
        concepts=chapter_data["concepts"],
        chapter_meta=chapter_data["chapter"],
    )


@app.command(name="list")
def list_chapters():
    """List all available chapters."""
    console = get_console()
    print_banner()

    console.print("[info]Available chapters:[/info]\n")

    # For now, hardcode chapter 1. Later we'll scan the content directory.
    try:
        chapter_data = load_chapter(1)
        title = chapter_data["chapter"]["title"]
        desc = chapter_data["chapter"].get("description", "")
        console.print(f"  [chapter]1.[/chapter] {title}")
        if desc:
            console.print(f"     [hint]{desc}[/hint]")
    except (ChapterNotFoundError, ChapterValidationError):
        console.print("  [warning]No chapters found.[/warning]")

    console.print("\n[hint]Use 'kubepath start <chapter>' to begin learning.[/hint]")


@app.command()
def reset(chapter: int = typer.Argument(..., help="Chapter number to reset")):
    """Reset progress for a chapter."""
    console = get_console()
    clear_progress(chapter)
    console.print(f"[success]Progress reset for chapter {chapter}.[/success]")


if __name__ == "__main__":
    app()
