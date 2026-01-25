"""CLI application for kubepath."""

import typer

from kubepath.console import get_console, print_banner
from kubepath.content import (
    load_chapter,
    get_available_chapters,
    ChapterNotFoundError,
    ChapterValidationError,
    render_concept,
    render_chapter_header,
    render_navigation_help,
    render_progress_bar,
)
from kubepath.utils import get_current_concept, save_progress, clear_progress


def get_next_chapter(current: int) -> int | None:
    """Get the next chapter number after current.

    Args:
        current: The current chapter number.

    Returns:
        Next chapter number, or None if at the last chapter.
    """
    chapters = get_available_chapters()
    try:
        idx = chapters.index(current)
        if idx < len(chapters) - 1:
            return chapters[idx + 1]
    except ValueError:
        pass
    return None


def get_previous_chapter(current: int) -> int | None:
    """Get the previous chapter number before current.

    Args:
        current: The current chapter number.

    Returns:
        Previous chapter number, or None if at the first chapter.
    """
    chapters = get_available_chapters()
    try:
        idx = chapters.index(current)
        if idx > 0:
            return chapters[idx - 1]
    except ValueError:
        pass
    return None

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
    start_from_last: bool = False,
) -> int | None:
    """Run interactive concept navigation.

    Args:
        chapter_num: The chapter number.
        concepts: List of concept dictionaries.
        chapter_meta: Chapter metadata dictionary.
        start_from_last: If True, start from the last concept (for going back).

    Returns:
        - Positive int: Next chapter number to advance to.
        - Negative int: Previous chapter number to go back to (absolute value),
          indicating we should start from the last concept.
        - None: User quit or completed all chapters.
    """
    console = get_console()
    total = len(concepts)

    # Load saved progress or start from last if requested
    if start_from_last:
        current_index = total - 1
    else:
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
                # At the end - try to advance to next chapter
                next_chapter = get_next_chapter(chapter_num)
                if next_chapter:
                    # Clear progress for completed chapter
                    clear_progress(chapter_num)
                    return next_chapter
                else:
                    # No more chapters - show completion message
                    console.clear()
                    print_banner()
                    console.print("\n[success]🎉 Congratulations![/success]")
                    console.print("[success]You've completed all available chapters![/success]")
                    console.print("\n[hint]More features coming soon: command practice, scenarios, and quiz![/hint]")
                    clear_progress(chapter_num)
                    return None

        elif user_input == "p":
            # Previous concept
            if current_index > 0:
                current_index -= 1
                save_progress(chapter_num, current_index)
            else:
                # At the start - try to go back to previous chapter
                prev_chapter = get_previous_chapter(chapter_num)
                if prev_chapter:
                    # Return negative to indicate going to last concept of previous chapter
                    return -prev_chapter

        elif user_input == "q":
            # Quit - save progress
            save_progress(chapter_num, current_index)
            console.print("\n[info]Progress saved. Run 'kubepath start {0}' to continue.[/info]".format(chapter_num))
            return None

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
    current_chapter = chapter
    start_from_last = False

    # Reset progress if requested (only for initial chapter)
    if reset:
        clear_progress(chapter)

    while current_chapter is not None:
        try:
            chapter_data = load_chapter(current_chapter)
        except ChapterNotFoundError as e:
            print_banner()
            console.print(f"[error]Error: {e}[/error]")
            console.print("\n[hint]Use 'kubepath list' to see available chapters.[/hint]")
            raise typer.Exit(1)
        except ChapterValidationError as e:
            print_banner()
            console.print(f"[error]Invalid chapter file: {e}[/error]")
            raise typer.Exit(1)

        # Run interactive navigation
        next_action = interactive_concepts(
            chapter_num=current_chapter,
            concepts=chapter_data["concepts"],
            chapter_meta=chapter_data["chapter"],
            start_from_last=start_from_last,
        )

        if next_action is None:
            # User quit or completed all chapters
            break
        elif next_action < 0:
            # Go to previous chapter's last concept
            current_chapter = abs(next_action)
            start_from_last = True
        else:
            # Go to next chapter
            current_chapter = next_action
            start_from_last = False


@app.command(name="list")
def list_chapters():
    """List all available chapters and select one to start."""
    console = get_console()
    print_banner()

    chapters = get_available_chapters()

    if not chapters:
        console.print("[warning]No chapters found.[/warning]")
        return

    console.print("[info]Available chapters:[/info]\n")

    for num in chapters:
        try:
            chapter_data = load_chapter(num)
            title = chapter_data["chapter"]["title"]
            desc = chapter_data["chapter"].get("description", "")
            total_concepts = len(chapter_data["concepts"])
            current = get_current_concept(num)

            # Progress indicator
            if current > 0 and current >= total_concepts - 1:
                progress = "[success]✓ Completed[/success]"
            elif current > 0:
                progress = f"[hint]({current + 1}/{total_concepts})[/hint]"
            else:
                progress = ""

            console.print(f"  [chapter]{num}.[/chapter] {title} {progress}")
            if desc:
                console.print(f"     [hint]{desc}[/hint]")
        except (ChapterNotFoundError, ChapterValidationError):
            console.print(f"  [warning]{num}. (Error loading)[/warning]")

    console.print()
    console.print("[hint]Enter chapter number to start (or 'q' to quit):[/hint]")

    while True:
        user_input = input("> ").strip().lower()
        if user_input == "q" or user_input == "":
            return
        try:
            selected = int(user_input)
            if selected in chapters:
                start(chapter=selected)
                return
            console.print(f"[warning]Chapter {selected} not found.[/warning]")
        except ValueError:
            console.print("[warning]Enter a valid chapter number.[/warning]")


@app.command()
def reset(chapter: int = typer.Argument(..., help="Chapter number to reset")):
    """Reset progress for a chapter."""
    console = get_console()
    clear_progress(chapter)
    console.print(f"[success]Progress reset for chapter {chapter}.[/success]")


if __name__ == "__main__":
    app()
