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
    render_command_practice,
    render_practice_navigation_help,
    render_validation_result,
    render_main_menu,
    render_continue_prompt,
    render_env_check,
    render_section_transition,
    render_chapter_complete,
    render_next_chapter_prompt,
    render_command_output,
    render_hint,
    render_command_prompt,
)
from kubepath.utils import (
    get_current_concept,
    save_progress,
    clear_progress,
    get_active_session,
    set_active_session,
    clear_active_session,
    get_chapter_section,
    mark_section_completed,
)
from kubepath.k8s import (
    detect_os,
    check_kubectl_installed,
    detect_k8s_environment,
    show_setup_guide,
    show_kubectl_install,
    show_minikube_required_warning,
    validate_from_spec,
    execute_command,
    validate_output,
)


def get_next_chapter(current: int) -> int | None:
    """Get the next chapter number after current."""
    chapters = get_available_chapters()
    try:
        idx = chapters.index(current)
        if idx < len(chapters) - 1:
            return chapters[idx + 1]
    except ValueError:
        pass
    return None


def get_previous_chapter(current: int) -> int | None:
    """Get the previous chapter number before current."""
    chapters = get_available_chapters()
    try:
        idx = chapters.index(current)
        if idx > 0:
            return chapters[idx - 1]
    except ValueError:
        pass
    return None


def get_chapter_titles() -> dict[int, str]:
    """Get a map of chapter numbers to titles."""
    titles = {}
    for num in get_available_chapters():
        try:
            chapter_data = load_chapter(num)
            titles[num] = chapter_data["chapter"]["title"]
        except (ChapterNotFoundError, ChapterValidationError):
            titles[num] = f"Chapter {num}"
    return titles


app = typer.Typer(
    name="kubepath",
    help="Interactive CLI application for learning Kubernetes",
    add_completion=False,
    invoke_without_command=True,
)


def get_user_input() -> str:
    """Get single character input from user."""
    try:
        user_input = input("> ").strip().lower()
        return user_input[0] if user_input else ""
    except (EOFError, KeyboardInterrupt):
        return "q"


def get_command_input() -> str:
    """Get command input from user with $ prompt."""
    try:
        return input("$ ").strip()
    except (EOFError, KeyboardInterrupt):
        return "q"


def show_main_menu() -> tuple[str, int | None]:
    """Display main menu and get user selection.

    Returns:
        Tuple of (action, chapter_num):
        - ("start", chapter) - Start a chapter
        - ("continue", chapter) - Continue active session
        - ("browse", None) - Browse chapters
        - ("doctor", None) - Check environment
        - ("quit", None) - Exit
    """
    console = get_console()

    while True:
        console.clear()
        print_banner()

        chapters = get_available_chapters()
        session = get_active_session()
        chapter_titles = get_chapter_titles()

        render_main_menu(chapters, session, chapter_titles, console)
        console.print()

        user_input = get_user_input()

        if user_input == "c" and session:
            return ("continue", session["chapter"])
        elif user_input == "s" and chapters:
            return ("start", chapters[0])
        elif user_input == "b":
            return ("browse", None)
        elif user_input == "e":
            return ("doctor", None)
        elif user_input == "q":
            return ("quit", None)
        # Invalid input - redraw menu


def prompt_continue_session(session: dict) -> bool:
    """Prompt user to continue active session.

    Returns:
        True if user wants to continue, False for menu.
    """
    console = get_console()
    console.clear()
    print_banner()

    chapter_titles = get_chapter_titles()
    title = chapter_titles.get(session["chapter"], f"Chapter {session['chapter']}")

    render_continue_prompt(session["chapter"], session["section"], title, console)
    console.print()

    user_input = get_user_input()
    return user_input == "y"


def check_k8s_environment_interactive() -> bool:
    """Check K8s environment with inline retry option.

    Returns:
        True if environment is ready, False if user chose to skip.
    """
    console = get_console()

    while True:
        console.clear()
        print_banner()

        os_info = detect_os()
        kubectl_installed = check_kubectl_installed()
        cluster_env = detect_k8s_environment() if kubectl_installed else None

        render_env_check(os_info, kubectl_installed, cluster_env, console)

        # Check if all good
        if kubectl_installed and cluster_env and cluster_env.is_running:
            # Check if it's minikube
            if cluster_env.provider == "minikube":
                console.print()
                console.print("[success]Environment ready![/success]")
                console.print()
                console.print("[hint]Press Enter to continue...[/hint]")
                input()
                return True
            else:
                # Non-minikube provider detected - warn the user
                show_minikube_required_warning(cluster_env.provider)
                console.print()
                console.print("[hint]\\[Enter] Continue anyway  \\[m] Setup minikube  \\[s] Skip[/hint]")

                try:
                    choice = input("> ").strip().lower()
                except (EOFError, KeyboardInterrupt):
                    return False

                if choice == "s":
                    return False
                elif choice == "m":
                    # Show minikube setup instructions
                    console.clear()
                    print_banner()
                    show_setup_guide(os_info)
                    console.print("[hint]Press Enter to retry after starting minikube...[/hint]")
                    input()
                    continue
                else:
                    # Continue with non-minikube cluster
                    console.print()
                    console.print("[warning]Proceeding with non-minikube cluster.[/warning]")
                    input("\nPress Enter to continue...")
                    return True

        # Show install instructions
        console.print()
        if not kubectl_installed:
            show_kubectl_install(os_info)
        elif not cluster_env or not cluster_env.is_running:
            if cluster_env:
                # Cluster configured but not running
                if cluster_env.provider == "minikube":
                    console.print("[hint]Start your minikube cluster:[/hint]")
                    console.print("  [success]$ minikube start[/success]")
                else:
                    # Non-minikube cluster not running - show minikube setup guide
                    console.print(f"[hint]Your {cluster_env.provider} cluster is not running.[/hint]")
                    console.print()
                    show_setup_guide(os_info)
            else:
                show_setup_guide(os_info)

        console.print()
        console.print("[hint]\\[Enter] Retry  \\[s] Skip practice[/hint]")

        try:
            choice = input("> ").strip().lower()
        except (EOFError, KeyboardInterrupt):
            return False

        if choice == "s":
            return False
        # Otherwise retry


def interactive_concepts(
    chapter_num: int,
    concepts: list[dict],
    chapter_meta: dict,
    start_from_last: bool = False,
) -> str:
    """Run interactive concept navigation.

    Args:
        chapter_num: The chapter number.
        concepts: List of concept dictionaries.
        chapter_meta: Chapter metadata dictionary.
        start_from_last: If True, start from the last concept.

    Returns:
        - "completed": User completed all concepts
        - "quit": User quit
        - "previous": User wants to go to previous chapter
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

    # Set active session
    set_active_session(chapter_num, "concepts")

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
            if current_index < total - 1:
                current_index += 1
                save_progress(chapter_num, current_index)
            else:
                # Completed all concepts
                return "completed"

        elif user_input == "c":
            # Continue to practice (from last concept)
            if current_index == total - 1:
                return "completed"

        elif user_input == "p":
            if current_index > 0:
                current_index -= 1
                save_progress(chapter_num, current_index)
            else:
                # At first concept - offer to go to previous chapter
                prev_chapter = get_previous_chapter(chapter_num)
                if prev_chapter:
                    return "previous"

        elif user_input == "q":
            save_progress(chapter_num, current_index)
            return "quit"

        elif user_input == "r":
            # Reset progress (hidden command)
            current_index = 0
            save_progress(chapter_num, current_index)


def get_practice_hint(practice: dict, result) -> str:
    """Get a hint for failed practice validation.

    Args:
        practice: The practice dictionary.
        result: The validation result.

    Returns:
        A hint string to help the user.
    """
    # Check for explicit hint in practice definition
    if "hint" in practice:
        return practice["hint"]

    # Generate basic hints based on validation result
    validation = practice.get("validation", {})
    expected = validation.get("expected_contains", "")
    output = result.output.lower() if result.output else ""

    if "connection refused" in output:
        return "Your Kubernetes cluster may not be running. Try starting it first."

    if "not found" in output and "command" in output:
        return "The command was not found. Make sure kubectl is installed correctly."

    if "unable to connect" in output:
        return "Cannot connect to the cluster. Make sure your cluster is running."

    if expected:
        return f"The output should contain '{expected}'. Check that you ran the correct command."

    # Placeholder for future LLM-based hints
    # TODO: Integrate Gemini API for intelligent hints
    return "Check the command and try again."


def interactive_practice(
    chapter_num: int,
    practices: list[dict],
    chapter_meta: dict,
) -> str:
    """Run interactive command practice.

    Users type actual kubectl commands, which are executed against the cluster.

    Args:
        chapter_num: The chapter number.
        practices: List of practice dictionaries.
        chapter_meta: Chapter metadata dictionary.

    Returns:
        - "completed": User completed all practices
        - "quit": User quit
    """
    console = get_console()
    total = len(practices)
    current_index = 0
    completed = set()
    total_points = 0

    # Set active session
    set_active_session(chapter_num, "practice")

    while True:
        console.clear()
        print_banner()
        render_chapter_header(chapter_meta, console)
        console.print("[info]Command Practice[/info]\n")

        practice = practices[current_index]
        render_command_practice(practice, current_index + 1, total, console)

        # Show completion status
        console.print()
        status_parts = []
        if current_index in completed:
            status_parts.append("[success]✓ Completed[/success]")
        status_parts.append(f"[hint]{len(completed)}/{total} done[/hint]")
        if total_points > 0:
            status_parts.append(f"[points]{total_points} pts[/points]")
        console.print("  ".join(status_parts))

        # Show command prompt instead of navigation help
        hint = practice.get("command_hint", "")
        render_command_prompt(hint, console)

        # Get command input from user
        user_command = get_command_input()

        # Handle special inputs
        if user_command.lower() in ("q", "quit", "exit"):
            console.print(f"\n[info]Progress: {len(completed)}/{total} practices completed.[/info]")
            return "quit"

        if user_command.lower() in ("s", "skip", "n", "next"):
            if current_index < total - 1:
                current_index += 1
            else:
                if len(completed) == total:
                    return "completed"
                console.print(f"\n[hint]Skipped. {total - len(completed)} practice(s) remaining.[/hint]")
                input("\nPress Enter...")
            continue

        if user_command.lower() in ("p", "prev", "previous"):
            if current_index > 0:
                current_index -= 1
            continue

        if not user_command:
            continue  # Empty input, redraw

        # Already completed - just show message
        if current_index in completed:
            console.print("\n[hint]Already completed! Type 's' or 'n' to continue.[/hint]")
            input("Press Enter...")
            continue

        # Execute the user's command
        result = execute_command(user_command)

        # Display command output
        console.print()
        render_command_output(result.output, console)

        # Validate the output
        validation_spec = practice.get("validation", {})
        expected_contains = validation_spec.get("expected_contains", "")

        if result.success and validate_output(result.output, expected_contains):
            # Success!
            points = practice.get("points", 0)
            console.print()
            console.print("[success]✓ Correct! Output matches expected criteria.[/success]")
            if points > 0:
                console.print(f"[points]+{points} points earned![/points]")

            completed.add(current_index)
            total_points += points

            if current_index < total - 1:
                console.print("\n[hint]Press Enter to continue...[/hint]")
                input()
                current_index += 1
            elif len(completed) == total:
                console.print("\n[success]All practices completed![/success]")
                console.print(f"[points]Total: {total_points} points[/points]")
                input("\nPress Enter to continue...")
                return "completed"
            else:
                input("\nPress Enter...")
        else:
            # Failed - show error and hint
            console.print()
            if not result.success:
                console.print(f"[error]✗ {result.message}[/error]")
            elif expected_contains:
                console.print(f"[error]✗ Output doesn't contain '{expected_contains}'[/error]")
            else:
                console.print("[error]✗ Command output doesn't match expected criteria.[/error]")

            # Show hint
            hint_text = get_practice_hint(practice, result)
            render_hint(hint_text, console)

            # TODO: Add LLM-based hints here
            console.print()
            console.print("[hint][TODO: LLM will explain what went wrong][/hint]")

            console.print()
            # Don't require Enter - let them try again immediately


def run_chapter(chapter_num: int, start_section: str | None = None):
    """Run full chapter flow: concepts → practice.

    Args:
        chapter_num: Chapter number to run.
        start_section: Where to start ("concepts" or "practice").
    """
    console = get_console()

    try:
        chapter_data = load_chapter(chapter_num)
    except ChapterNotFoundError as e:
        console.clear()
        print_banner()
        console.print(f"[error]Error: {e}[/error]")
        input("\nPress Enter...")
        return
    except ChapterValidationError as e:
        console.clear()
        print_banner()
        console.print(f"[error]Invalid chapter: {e}[/error]")
        input("\nPress Enter...")
        return

    section = start_section or get_chapter_section(chapter_num)
    start_from_last = False
    chapter_meta = chapter_data["chapter"]

    while True:
        if section == "concepts":
            result = interactive_concepts(
                chapter_num=chapter_num,
                concepts=chapter_data["concepts"],
                chapter_meta=chapter_meta,
                start_from_last=start_from_last,
            )

            if result == "quit":
                return
            elif result == "previous":
                prev_chapter = get_previous_chapter(chapter_num)
                if prev_chapter:
                    chapter_num = prev_chapter
                    chapter_data = load_chapter(chapter_num)
                    chapter_meta = chapter_data["chapter"]
                    start_from_last = True
                    section = "concepts"
                    continue
            elif result == "completed":
                mark_section_completed(chapter_num, "concepts")

                # Transition to practice - first check environment
                console.clear()
                print_banner()
                render_section_transition("concepts", "practice", chapter_meta, console)
                console.print()

                # Check K8s environment before proceeding to practice
                practices = chapter_data.get("command_practice", [])
                if practices:
                    # Only check environment if there are practices
                    if not check_k8s_environment_interactive():
                        # User chose to skip - go to completed
                        section = "completed"
                        continue

                section = "practice"

        elif section == "practice":
            practices = chapter_data.get("command_practice", [])

            if not practices:
                # No practice, go to completed
                section = "completed"
                continue

            # Check K8s environment (for direct `practice` command)
            if not check_k8s_environment_interactive():
                # User skipped practice
                section = "completed"
                continue

            result = interactive_practice(
                chapter_num=chapter_num,
                practices=practices,
                chapter_meta=chapter_meta,
            )

            if result == "quit":
                return
            elif result == "completed":
                mark_section_completed(chapter_num, "practice")
                section = "completed"

        elif section == "completed":
            # Show chapter completion
            console.clear()
            print_banner()
            render_chapter_complete(chapter_meta, console=console)

            # Check for next chapter
            next_chapter = get_next_chapter(chapter_num)
            if next_chapter:
                try:
                    next_data = load_chapter(next_chapter)
                    next_title = next_data["chapter"]["title"]
                except (ChapterNotFoundError, ChapterValidationError):
                    next_title = f"Chapter {next_chapter}"

                render_next_chapter_prompt(next_chapter, next_title, console)
                console.print()

                user_input = get_user_input()

                if user_input == "n":
                    chapter_num = next_chapter
                    chapter_data = load_chapter(chapter_num)
                    chapter_meta = chapter_data["chapter"]
                    section = "concepts"
                    start_from_last = False
                    clear_active_session()
                    continue
                elif user_input == "m":
                    clear_active_session()
                    return  # Return to menu
                else:
                    clear_active_session()
                    return  # Quit
            else:
                # All chapters complete
                console.print()
                console.print("[success]🎉 Congratulations![/success]")
                console.print("[success]You've completed all available chapters![/success]")
                console.print()
                console.print("[hint]Press Enter to return to menu...[/hint]")
                input()
                clear_active_session()
                return


def browse_chapters():
    """Browse and select chapters."""
    console = get_console()

    while True:
        console.clear()
        print_banner()

        chapters = get_available_chapters()

        if not chapters:
            console.print("[warning]No chapters found.[/warning]")
            input("\nPress Enter...")
            return

        console.print("[info]Available Chapters[/info]\n")

        for num in chapters:
            try:
                chapter_data = load_chapter(num)
                title = chapter_data["chapter"]["title"]
                desc = chapter_data["chapter"].get("description", "")
                section = get_chapter_section(num)

                # Progress indicator
                if section == "completed":
                    progress = "[success]✓ Completed[/success]"
                elif section == "practice":
                    progress = "[hint]▶ Practice[/hint]"
                elif get_current_concept(num) > 0:
                    total = len(chapter_data["concepts"])
                    current = get_current_concept(num)
                    progress = f"[hint]({current + 1}/{total})[/hint]"
                else:
                    progress = ""

                console.print(f"  [chapter]{num}.[/chapter] {title} {progress}")
                if desc:
                    console.print(f"     [hint]{desc}[/hint]")
            except (ChapterNotFoundError, ChapterValidationError):
                console.print(f"  [warning]{num}. (Error loading)[/warning]")

        console.print()
        console.print("[hint]Enter chapter number (or 'q' to go back):[/hint]")

        try:
            user_input = input("> ").strip().lower()
        except (EOFError, KeyboardInterrupt):
            return

        if user_input == "q" or user_input == "":
            return

        try:
            selected = int(user_input)
            if selected in chapters:
                run_chapter(selected)
                return
            console.print(f"[warning]Chapter {selected} not found.[/warning]")
            input("Press Enter...")
        except ValueError:
            console.print("[warning]Enter a valid chapter number.[/warning]")
            input("Press Enter...")


def run_doctor():
    """Run environment check."""
    console = get_console()
    console.clear()
    print_banner()

    console.print("[info]Environment Check[/info]\n")

    os_info = detect_os()
    os_display = os_info.name.capitalize()
    if os_info.is_wsl:
        os_display = "Linux (WSL)"
    console.print(f"  [success]OS:[/success] {os_info.system} ({os_display})")

    if check_kubectl_installed():
        console.print("  [success]kubectl:[/success] Installed")
    else:
        console.print("  [warning]kubectl:[/warning] Not found")
        show_kubectl_install(os_info)
        input("\nPress Enter...")
        return

    env = detect_k8s_environment()
    if env:
        console.print(f"  [success]Context:[/success] {env.context}")
        console.print(f"  [success]Provider:[/success] {env.provider}")

        # Check if it's minikube
        if env.provider != "minikube":
            console.print(f"  [warning]Recommended:[/warning] minikube")

        if env.is_running:
            console.print("  [success]Cluster:[/success] Running")
            if env.provider == "minikube":
                console.print("\n[success]Your environment is ready for kubepath![/success]")
            else:
                console.print("\n[warning]kubepath is designed for minikube.[/warning]")
                console.print("[hint]Consider switching to minikube for the best experience.[/hint]")
        else:
            console.print("  [warning]Cluster:[/warning] Not responding")
            if env.provider == "minikube":
                console.print("\n[hint]Try: minikube start[/hint]")
            else:
                console.print("\n[hint]Consider using minikube instead.[/hint]")
                console.print("[hint]Install: https://minikube.sigs.k8s.io/docs/start/[/hint]")
    else:
        console.print("  [warning]Context:[/warning] Not configured")
        show_setup_guide(os_info)

    input("\nPress Enter...")


@app.callback(invoke_without_command=True)
def main(ctx: typer.Context):
    """Interactive CLI for learning Kubernetes.

    Run without arguments to see the main menu.
    """
    if ctx.invoked_subcommand is not None:
        return  # Subcommand specified, let it run

    # Check for active session
    session = get_active_session()
    if session:
        if prompt_continue_session(session):
            run_chapter(session["chapter"], session["section"])
            # After returning, show menu
            while True:
                action, chapter = show_main_menu()
                if action == "quit":
                    return
                elif action in ("start", "continue"):
                    run_chapter(chapter)
                elif action == "browse":
                    browse_chapters()
                elif action == "doctor":
                    run_doctor()
            return

    # No active session - show main menu
    while True:
        action, chapter = show_main_menu()
        if action == "quit":
            return
        elif action in ("start", "continue"):
            run_chapter(chapter)
        elif action == "browse":
            browse_chapters()
        elif action == "doctor":
            run_doctor()


# Keep existing commands for power users
@app.command()
def start(
    chapter: int = typer.Argument(..., help="Chapter number to start"),
    reset: bool = typer.Option(False, "--reset", "-r", help="Reset progress"),
):
    """Start learning a specific chapter (power user command)."""
    if reset:
        clear_progress(chapter)
    run_chapter(chapter, "concepts")


@app.command()
def practice(
    chapter: int = typer.Argument(..., help="Chapter number for practice"),
):
    """Jump directly to command practice (power user command)."""
    run_chapter(chapter, "practice")


@app.command(name="list")
def list_chapters():
    """Browse available chapters (alias for browse)."""
    browse_chapters()


@app.command()
def reset(chapter: int = typer.Argument(..., help="Chapter number to reset")):
    """Reset progress for a chapter."""
    console = get_console()
    clear_progress(chapter)
    console.print(f"[success]Progress reset for chapter {chapter}.[/success]")


@app.command()
def doctor():
    """Check environment and diagnose K8s setup issues."""
    run_doctor()


if __name__ == "__main__":
    app()
