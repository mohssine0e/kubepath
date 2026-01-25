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


def render_command_practice(
    practice: dict[str, Any],
    index: int,
    total: int,
    console: Console | None = None,
) -> None:
    """Render a single command practice item.

    Args:
        practice: Practice dictionary with 'title', 'instructions', 'command_hint'.
        index: The practice number (1-based).
        total: Total number of practices.
        console: Optional Rich console to use.
    """
    if console is None:
        console = get_console()

    title = practice.get("title", "Untitled Practice")
    instructions = practice.get("instructions", "")
    command_hint = practice.get("command_hint", "")
    points = practice.get("points", 0)

    # Create panel title with progress indicator
    panel_title = f"[chapter]{index}/{total}[/chapter] {title}"
    if points > 0:
        panel_title += f"  [points]+{points} pts[/points]"

    # Build content
    content_parts = []

    # Instructions as markdown
    if instructions:
        content_parts.append(Markdown(instructions.strip()))

    # Create panel
    panel = Panel(
        "\n".join(str(p) for p in content_parts) if len(content_parts) > 1 else content_parts[0] if content_parts else "",
        title=panel_title,
        title_align="left",
        border_style="green",
        padding=(1, 2),
    )
    console.print(panel)

    # Show command hint
    if command_hint:
        console.print()
        console.print("[hint]Command to run:[/hint]")
        console.print(f"  [success]{command_hint}[/success]")


def render_practice_navigation_help(
    index: int,
    total: int,
    console: Console | None = None,
) -> None:
    """Render navigation help for practice mode.

    Args:
        index: Current practice index (1-based).
        total: Total number of practices.
        console: Optional Rich console to use.
    """
    if console is None:
        console = get_console()

    console.print()
    console.print("[hint]Run the command above, then:[/hint]")

    # Build navigation options
    nav_parts = []
    if index > 1:
        nav_parts.append("[info]\\[p][/info]rev")
    nav_parts.append("[info]\\[c][/info]heck")
    nav_parts.append("[info]\\[s][/info]kip")
    nav_parts.append("[info]\\[q][/info]uit")

    nav_text = "  ".join(nav_parts)
    console.print(nav_text)


def render_validation_result(
    success: bool,
    message: str,
    points: int = 0,
    console: Console | None = None,
) -> None:
    """Render the result of a command validation.

    Args:
        success: Whether the validation passed.
        message: Message describing the result.
        points: Points earned (only shown if success).
        console: Optional Rich console to use.
    """
    if console is None:
        console = get_console()

    console.print()
    if success:
        console.print(f"[success]✓ {message}[/success]")
        if points > 0:
            console.print(f"[points]+{points} points earned![/points]")
    else:
        console.print(f"[error]✗ {message}[/error]")
        console.print("[hint]Try again or press 's' to skip.[/hint]")


def render_main_menu(
    chapters: list[int],
    active_session: dict | None,
    chapter_titles: dict[int, str],
    console: Console | None = None,
) -> None:
    """Render the main menu.

    Args:
        chapters: List of available chapter numbers.
        active_session: Active session dict or None.
        chapter_titles: Map of chapter number to title.
        console: Optional Rich console to use.
    """
    if console is None:
        console = get_console()

    console.print()

    # Build menu options
    options = []

    if active_session:
        ch = active_session["chapter"]
        section = active_session["section"]
        title = chapter_titles.get(ch, f"Chapter {ch}")
        section_label = "Concepts" if section == "concepts" else "Practice"
        options.append(f"[info]\\[c][/info] Continue {title} → {section_label}")

    if chapters:
        first_chapter = chapters[0]
        first_title = chapter_titles.get(first_chapter, f"Chapter {first_chapter}")
        options.append(f"[info]\\[s][/info] Start Learning ({first_title})")

    options.append("[info]\\[b][/info] Browse Chapters")
    options.append("[info]\\[e][/info] Check Environment")
    options.append("[info]\\[q][/info] Quit")

    # Render in a panel
    menu_content = "\n".join(f"  {opt}" for opt in options)

    panel = Panel(
        menu_content,
        title="[chapter]Main Menu[/chapter]",
        title_align="left",
        border_style="cyan",
        padding=(1, 2),
    )
    console.print(panel)


def render_continue_prompt(
    chapter: int,
    section: str,
    chapter_title: str,
    console: Console | None = None,
) -> None:
    """Render the continue session prompt.

    Args:
        chapter: Chapter number.
        section: Current section.
        chapter_title: Chapter title.
        console: Optional Rich console to use.
    """
    if console is None:
        console = get_console()

    section_label = "Concepts" if section == "concepts" else "Command Practice"

    console.print()
    console.print(f"[info]You have an active session:[/info]")
    console.print(f"  Chapter {chapter}: {chapter_title}")
    console.print(f"  Section: {section_label}")
    console.print()
    console.print("[hint]Continue where you left off?[/hint]")
    console.print("  [info]\\[y][/info] Yes, continue")
    console.print("  [info]\\[n][/info] No, show menu")


def render_env_check(
    os_info: Any,
    kubectl_installed: bool,
    cluster_env: Any | None,
    console: Console | None = None,
) -> None:
    """Render environment check results.

    Args:
        os_info: OSInfo object with system details.
        kubectl_installed: Whether kubectl is installed.
        cluster_env: K8sEnvironment object or None.
        console: Optional Rich console to use.
    """
    if console is None:
        console = get_console()

    console.print()
    console.print("[info]Environment Check[/info]")
    console.print()

    # OS check - always passes
    os_display = os_info.name.capitalize()
    if os_info.is_wsl:
        os_display = "Linux (WSL)"
    console.print(f"  [success]✓[/success] OS: {os_info.system} ({os_display})")

    # kubectl check
    if kubectl_installed:
        console.print("  [success]✓[/success] kubectl: Installed")
    else:
        console.print("  [error]✗[/error] kubectl: Not found")
        return

    # Cluster check
    if cluster_env and cluster_env.is_running:
        console.print(f"  [success]✓[/success] Cluster: {cluster_env.provider} running")
    elif cluster_env:
        console.print(f"  [warning]✗[/warning] Cluster: {cluster_env.provider} not responding")
    else:
        console.print("  [warning]✗[/warning] Cluster: No context configured")


def render_section_transition(
    from_section: str,
    to_section: str,
    chapter_meta: dict,
    console: Console | None = None,
) -> None:
    """Render transition between sections.

    Args:
        from_section: Section just completed.
        to_section: Section about to start.
        chapter_meta: Chapter metadata.
        console: Optional Rich console to use.
    """
    if console is None:
        console = get_console()

    console.print()

    if from_section == "concepts" and to_section == "practice":
        console.print("[success]✓ Concepts Complete![/success]")
        console.print()
        console.print("[info]Ready for Command Practice[/info]")
        console.print("[hint]You'll now practice real kubectl commands.[/hint]")
    elif from_section == "practice":
        console.print("[success]✓ Practice Complete![/success]")


def render_chapter_complete(
    chapter_meta: dict,
    total_points: int = 0,
    console: Console | None = None,
) -> None:
    """Render chapter completion screen.

    Args:
        chapter_meta: Chapter metadata.
        total_points: Total points earned.
        console: Optional Rich console to use.
    """
    if console is None:
        console = get_console()

    number = chapter_meta.get("number", "?")
    title = chapter_meta.get("title", "Untitled")

    console.print()
    console.print("[success]🎉 Chapter Complete![/success]")
    console.print(f"[chapter]Chapter {number}: {title}[/chapter]")

    if total_points > 0:
        console.print(f"[points]+{total_points} points earned![/points]")


def render_next_chapter_prompt(
    next_chapter: int,
    next_title: str,
    console: Console | None = None,
) -> None:
    """Render prompt for starting next chapter.

    Args:
        next_chapter: Next chapter number.
        next_title: Next chapter title.
        console: Optional Rich console to use.
    """
    if console is None:
        console = get_console()

    console.print()
    console.print(f"[info]Next: Chapter {next_chapter} - {next_title}[/info]")
    console.print()
    console.print("  [info]\\[n][/info] Start next chapter")
    console.print("  [info]\\[m][/info] Return to menu")
    console.print("  [info]\\[q][/info] Quit")


def render_command_output(
    output: str,
    console: Console | None = None,
) -> None:
    """Render command output in a styled panel.

    Args:
        output: The command output to display.
        console: Optional Rich console to use.
    """
    if console is None:
        console = get_console()

    # Truncate very long output
    max_lines = 20
    lines = output.strip().split("\n")
    if len(lines) > max_lines:
        display_output = "\n".join(lines[:max_lines])
        display_output += f"\n... ({len(lines) - max_lines} more lines)"
    else:
        display_output = output.strip()

    if not display_output:
        display_output = "(no output)"

    panel = Panel(
        display_output,
        title="[info]Command Output[/info]",
        title_align="left",
        border_style="dim",
        padding=(0, 1),
    )
    console.print(panel)


def render_hint(
    hint_text: str,
    console: Console | None = None,
) -> None:
    """Render a hint for failed validation.

    Args:
        hint_text: The hint message to display.
        console: Optional Rich console to use.
    """
    if console is None:
        console = get_console()

    console.print()
    console.print(f"[hint]💡 Hint: {hint_text}[/hint]")


def render_command_prompt(
    hint: str,
    console: Console | None = None,
) -> None:
    """Render the command input prompt with hint.

    Args:
        hint: The command hint to show.
        console: Optional Rich console to use.
    """
    if console is None:
        console = get_console()

    console.print()
    if hint:
        console.print(f"[hint]Hint: {hint}[/hint]")
        console.print()
    console.print("[info]Enter your command (or 's' to skip, 'q' to quit):[/info]")
