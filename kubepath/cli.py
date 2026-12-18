"""CLI application for kubepath."""

import re
import shlex
import subprocess
import sys
import os
import shutil
import tempfile
from pathlib import Path
import typer
from rich.markup import escape
from rich.text import Text

from prompt_toolkit import PromptSession
from prompt_toolkit.history import InMemoryHistory
from prompt_toolkit.input.defaults import create_input
from prompt_toolkit.output.defaults import create_output

from kubepath import __version__

from kubepath.console import get_console, print_banner, clear_screen
from kubepath.content import (
    load_chapter,
    get_available_chapters,
    load_modules,
    get_chapter_titles,
    get_all_chapter_content_counts,
    ChapterNotFoundError,
    ChapterValidationError,
    render_concept,
    render_chapter_header,
    render_compact_breadcrumb,
    render_navigation_help,
    render_command_practice,
    render_main_menu,
    render_continue_prompt,
    render_env_check,
    render_section_transition,
    render_chapter_complete,
    render_next_chapter_prompt,
    render_command_output,
    render_hint,
    render_command_prompt,
    render_scenario,
    render_scenario_debrief,
    render_scenario_tools,
    render_scenario_hint,
    render_scenario_navigation_help,
    render_scenario_result,
    render_quiz_header,
    render_quiz_question,
    render_quiz_input_prompt,
    render_quiz_result,
    render_quiz_summary,
    render_quiz_takeaways,
    render_quiz_navigation_help,
    render_course_progress,
    priority_label,
    # Gamification
    render_player_status,
    render_level_up_celebration,
    render_streak_milestone,
    # Hands-on mode
    render_hands_on_choice,
    render_hands_on_skip_message,
    render_hands_on_toggle_menu,
)
from kubepath.content.practice import prepare_practice, grade_practice_attempt, diagnose_heredoc_practice
from kubepath.utils import (
    ProgressCorruptionError,
    get_current_concept,
    save_progress,
    clear_progress,
    get_active_session,
    set_active_session,
    clear_active_session,
    get_chapter_section,
    save_practice_state,
    load_practice_state,
    clear_practice_state,
    mark_section_completed,
    record_section_points,
    get_chapter_mastery,
    load_progress,
    list_progress_backups,
    recover_progress,
    load_error_bank,
    get_error_bank_questions,
    get_due_review_count,
    record_review_success,
    save_to_error_bank,
    save_scenario_state,
    load_scenario_state,
    get_skipped_scenario_ids,
    set_scenario_skipped,
    mark_reviewed_scenarios_passed,
    resolve_scenario_state,
    clear_scenario_state,
    save_quiz_state,
    load_quiz_state,
    clear_quiz_state,
    record_quiz_attempt,
    get_course_progress,
    estimate_course_time_remaining,
    # Gamification
    get_gamification_status,
    update_gamification_data,
    record_activity,
    # Auto-update
    check_and_update,
    should_check_for_updates,
)
from kubepath.k8s.namespace import kubepath_namespace_session
from kubepath.k8s import (
    detect_os,
    check_kubectl_installed,
    detect_k8s_environment,
    show_setup_guide,
    show_kubectl_install,
    validate_from_spec,
    execute_command,
    validate_output,
)
from kubepath.scenarios import create_scenario_engine
from kubepath.quiz import QuizEngine
from kubepath.config import (
    get_config_status,
    set_gemini_api_key,
    clear_gemini_api_key,
    is_gemini_configured,
    get_hands_on_mode,
    set_hands_on_mode,
    is_hands_on_configured,
)
from kubepath.ai import GeminiClient, GEMINI_AVAILABLE
from kubepath.content.summary import render_chapter_summary
from kubepath.content.review_links import suggest_review_links


def has_yaml_content(manifest: str) -> bool:
    """Check if manifest has actual YAML content (not just comments).

    Args:
        manifest: YAML manifest string.

    Returns:
        True if manifest has real content to deploy.
    """
    if not manifest:
        return False
    # Filter out empty lines and comments
    lines = [line.strip() for line in manifest.split("\n")]
    content_lines = [line for line in lines if line and not line.startswith("#")]
    return len(content_lines) > 0


def run_scenario_editor(command: str, console) -> bool:
    """Run kubectl edit with the terminal attached; captured output breaks editors."""
    if not re.match(r"^\s*(?:kubectl\s+edit|edit)(?:\s|$)", command):
        return False
    try:
        args = shlex.split(command)
    except ValueError as exc:
        console.print(f"[error]Invalid edit command: {escape(str(exc))}[/error]")
        return True
    if args and args[0] == "edit":
        args.insert(0, "kubectl")
    if args[:2] != ["kubectl", "edit"]:
        return False
    if len(args) < 3:
        console.print("[hint]Use kubectl edit TYPE NAME (for example: kubectl edit configmap app-config).[/hint]")
        return True
    try:
        if sys.stdin.isatty() and sys.stdout.isatty():
            result = subprocess.run(args, check=False)
        else:
            # The prompt itself may be using /dev/tty when a launcher pipes stdio.
            with open("/dev/tty", "r+", encoding="utf-8") as terminal:
                result = subprocess.run(
                    args, stdin=terminal, stdout=terminal, stderr=terminal, check=False,
                )
        if result.returncode:
            console.print(f"[warning]Editor exited with code {result.returncode}. Check the resource and retry.[/warning]")
    except OSError as exc:
        console.print(f"[error]Could not open kubectl edit: {escape(str(exc))}[/error]")
    return True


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


def read_prompt(message: str = "", history: InMemoryHistory | None = None) -> str:
    """Use a terminal editor even when only output owns the terminal."""
    if any(stream is not None and stream.isatty()
           for stream in (sys.stdin, sys.stdout, sys.stderr)):
        return PromptSession(
            history=history,
            input=create_input(always_prefer_tty=True),
            output=create_output(always_prefer_tty=True),
        ).prompt(message)
    # Some launchers pipe all standard streams but leave a controlling terminal.
    # Keep keyboard editing on that terminal instead of reading escape bytes as text.
    try:
        with open("/dev/tty", "r+", encoding="utf-8") as terminal:
            return PromptSession(
                history=history,
                input=create_input(stdin=terminal),
                output=create_output(stdout=terminal),
            ).prompt(message)
    except OSError:
        pass
    return input(message)


def get_user_input() -> str:
    """Get single character input from user."""
    try:
        user_input = read_prompt("> ").strip().lower()
        return user_input[0] if user_input else ""
    except (EOFError, KeyboardInterrupt):
        return "q"


_recent_commands: list[str] = []


def get_command_input(preview_commands: list[str] | None = None) -> str:
    """Read an editable command, with displayed commands available on Up/Down."""
    try:
        history = InMemoryHistory()
        for command in _recent_commands[-20:]:
            history.append_string(command)
        # History is newest first on Up. Match the order shown to learners.
        for command in reversed(preview_commands or []):
            if command and "\n" not in command:
                history.append_string(command)
        first = read_prompt("$ ", history=history).strip()
        if first and first.lower() not in {"q", "quit", "s", "skip", "n", "next", "p", "prev", "previous", "h", "hint", "v", "verify", "a", "ai", "?", "task", "clear", "cls", "t", "tools", "edit", "solution"}:
            _recent_commands.append(first)
            del _recent_commands[:-20]
        marker = re.search(r"<<-?\s*['\"]?([A-Za-z_][A-Za-z_0-9]*)['\"]?\s*$", first)
        if not marker:
            return first
        lines = [first]
        while True:
            line = read_prompt("... ")
            lines.append(line)
            if line == marker.group(1):
                return "\n".join(lines)
    except (EOFError, KeyboardInterrupt):
        return "q"


def edit_practice_manifest(practice: dict, console, draft: str | None = None) -> str | None:
    """Open a YAML file in a real terminal editor and return an apply command."""
    editor = os.environ.get("VISUAL") or os.environ.get("EDITOR") or "nano"
    try:
        editor_args = shlex.split(editor)
    except ValueError:
        editor_args = []
    if not editor_args or not shutil.which(editor_args[0]):
        console.print("[warning]No terminal editor found. Set EDITOR or enter YAML at the ... prompts.[/warning]")
        return None
    hint = practice.get("command_hint", "")
    first_line = hint.splitlines()[0] if hint else ""
    match = re.search(r"<<-?\s*['\"]?([A-Za-z_][A-Za-z_0-9]*)['\"]?\s*$", first_line)
    if not match:
        console.print("[warning]This practice has no YAML input command.[/warning]")
        return None
    marker = match.group(1)
    template = draft if draft is not None else practice.get("editor_template", "# Write your Kubernetes manifest below.\n")
    with tempfile.NamedTemporaryFile(mode="w", suffix=".yaml", prefix="kubepath-practice-", delete=False) as handle:
        path = Path(handle.name)
        handle.write(template)
    try:
        try:
            if sys.stdin.isatty() and sys.stdout.isatty():
                result = subprocess.run([*editor_args, str(path)], check=False)
            else:
                with open("/dev/tty", "r+", encoding="utf-8") as terminal:
                    result = subprocess.run([*editor_args, str(path)], stdin=terminal, stdout=terminal, stderr=terminal, check=False)
        except OSError as exc:
            console.print(f"[warning]Could not open the editor: {escape(str(exc))}[/warning]")
            return None
        if result.returncode:
            console.print("[warning]Editor closed without a usable manifest.[/warning]")
            return None
        body = path.read_text(encoding="utf-8").rstrip("\n")
        if not body.strip() or all(not line.strip() or line.lstrip().startswith("#") for line in body.splitlines()):
            console.print("[warning]The manifest is empty. Add YAML and save the file before closing the editor.[/warning]")
            return None
        return f"{first_line}\n{body}\n{marker}"
    finally:
        path.unlink(missing_ok=True)


def _handle_share_prompt(level: int, level_name: str, console) -> None:
    """Handle social sharing prompt after level-up celebration.

    Args:
        level: Level number reached.
        level_name: Name of the level.
        console: Rich console instance.
    """
    from kubepath.gamification.sharing import (
        open_twitter_share,
        open_linkedin_share,
        open_instagram_share,
    )

    while True:
        user_input = get_user_input()
        if user_input == "x":
            if open_twitter_share(level_name, level):
                console.print("[success]Opening X (Twitter)...[/success]")
            else:
                console.print("[error]Could not open browser[/error]")
            break
        elif user_input == "l":
            if open_linkedin_share(level_name, level):
                console.print("[success]Opening LinkedIn...[/success]")
            else:
                console.print("[error]Could not open browser[/error]")
            break
        elif user_input == "i":
            if open_instagram_share(level_name, level):
                console.print("[success]Message copied! Opening Instagram...[/success]")
            else:
                console.print("[warning]Opening Instagram (clipboard may not have copied)[/warning]")
            break
        elif user_input == "" or user_input == "\n":
            # Enter pressed, continue without sharing
            break


def _handle_streak_share_prompt(streak_days: int, console) -> None:
    """Handle social sharing prompt after streak milestone celebration.

    Args:
        streak_days: Number of days in the streak.
        console: Rich console instance.
    """
    from kubepath.gamification.sharing import (
        open_twitter_streak_share,
        open_linkedin_streak_share,
        open_instagram_streak_share,
    )

    while True:
        user_input = get_user_input()
        if user_input == "x":
            if open_twitter_streak_share(streak_days):
                console.print("[success]Opening X (Twitter)...[/success]")
            else:
                console.print("[error]Could not open browser[/error]")
            break
        elif user_input == "l":
            if open_linkedin_streak_share(streak_days):
                console.print("[success]Opening LinkedIn...[/success]")
            else:
                console.print("[error]Could not open browser[/error]")
            break
        elif user_input == "i":
            if open_instagram_streak_share(streak_days):
                console.print("[success]Message copied! Opening Instagram...[/success]")
            else:
                console.print("[warning]Opening Instagram (clipboard may not have copied)[/warning]")
            break
        elif user_input == "" or user_input == "\n":
            # Enter pressed, continue without sharing
            break


def _perform_silent_update() -> None:
    """Perform silent update check and display brief message if updated."""
    console = get_console()

    try:
        result = check_and_update()

        if result.updated:
            console.print(
                f"[success]Updated to v{result.remote_version}[/success]",
                highlight=False,
            )
        elif result.update_available and not result.updated:
            # Update available but failed
            console.print(
                f"[warning]Update available (v{result.remote_version}) "
                f"but failed: {result.error}[/warning]",
                highlight=False,
            )
        # If no update or check failed, remain silent

    except Exception:
        # Silently ignore any unexpected errors during update
        # The app should still work even if update check fails
        pass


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
        clear_screen()
        print_banner()

        chapters = get_available_chapters()
        session = get_active_session()
        chapter_titles = get_chapter_titles()

        # Show course progress bar
        total_chapters = len(chapters)
        if total_chapters > 0:
            course_progress = get_course_progress(total_chapters)
            all_content = get_all_chapter_content_counts()
            time_remaining = estimate_course_time_remaining(all_content)
            render_course_progress(
                course_progress["completed_chapters"],
                course_progress["total_chapters"],
                time_remaining,
                console,
            )
            console.print()

        # Show player gamification status
        gamification = get_gamification_status()
        render_player_status(
            total_score=gamification["total_score"],
            level=gamification["current_level"],
            level_name=gamification["level_name"],
            progress_to_next=gamification["progress_to_next"],
            streak_current=gamification["streak"].get("current", 0),
            streak_longest=gamification["streak"].get("longest", 0),
            console=console,
        )
        console.print()

        # Get hands-on mode status
        hands_on_mode = get_hands_on_mode()

        records = load_progress().get("chapters", {})
        start_chapter = next(
            (ch for ch in chapters if records.get(str(ch), {}).get("section") != "completed"),
            chapters[0] if chapters else None,
        )
        try:
            from kubepath.content.recall import due_items
            due_recall = len(due_items())
        except Exception:
            due_recall = 0

        course_chapters = [ch for ch in chapters if ch > 0]
        completed_course = [
            ch for ch in course_chapters
            if records.get(str(ch), {}).get("section") == "completed"
        ]
        continue_chapter = None
        if not session and any(records.get(str(ch), {}) for ch in course_chapters):
            next_after = max(completed_course, default=0) + 1
            candidate = next_after if next_after in chapters else start_chapter
            if candidate in chapters and records.get(str(candidate), {}).get("section") != "completed":
                continue_chapter = candidate
        continue_section = records.get(str(continue_chapter), {}).get("section", "concepts") if continue_chapter else "concepts"

        render_main_menu(
            chapters, session, chapter_titles, hands_on_mode, console,
            due_recall=due_recall, start_chapter=start_chapter,
            continue_chapter=continue_chapter, continue_section=continue_section,
        )
        console.print()

        while True:
            user_input = get_user_input()
            if user_input == "":
                break
            if user_input == "c" and (session or continue_chapter):
                return ("continue", session["chapter"] if session else continue_chapter)
            elif user_input == "s" and chapters:
                return ("start", start_chapter)
            elif user_input == "b":
                return ("browse", None)
            elif user_input == "k":
                return ("recall", None)
            elif user_input == "h":
                return ("configure_hands_on", None)
            elif user_input == "e":
                return ("doctor", None)
            elif user_input == "a":
                return ("configure_ai", None)
            elif user_input == "r":
                return ("reset", None)
            elif user_input == "q":
                return ("quit", None)
            elif user_input:
                console.print("[hint]Choose a menu key shown above.[/hint]")


def prompt_continue_session(session: dict) -> bool:
    """Prompt user to continue active session.

    Returns:
        True if user wants to continue, False for menu.
    """
    console = get_console()
    clear_screen()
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
        clear_screen()
        print_banner()

        os_info = detect_os()
        kubectl_installed = check_kubectl_installed()
        cluster_env = detect_k8s_environment() if kubectl_installed else None

        render_env_check(os_info, kubectl_installed, cluster_env, console)

        # Any reachable Kubernetes context can run the core hands-on labs.
        if kubectl_installed and cluster_env and cluster_env.is_running:
            console.print()
            console.print(f"[success]Environment ready ({cluster_env.provider}).[/success]")
            console.print("[hint]Some optional labs need cluster add-ons, such as metrics or policy enforcement.[/hint]")
            console.print("[hint]Press Enter to continue...[/hint]")
            try:
                read_prompt()
            except (EOFError, KeyboardInterrupt):
                return False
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
                    # The selected context is not responding.
                    console.print(f"[hint]Your {cluster_env.provider} cluster is not running.[/hint]")
                    console.print("[hint]Start that cluster or select a reachable context, then retry.[/hint]")
            else:
                show_setup_guide(os_info)

        console.print()
        console.print("[hint]\\[Enter] Retry  \\[s] Skip practice[/hint]")

        try:
            choice = read_prompt("> ").strip().lower()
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
        clear_screen()
        render_compact_breadcrumb(
            chapter_num, chapter_meta.get("title", ""), "Concepts",
            current_index + 1, total, console,
        )

        # Render current concept (1-based for display)
        render_concept(concepts[current_index], current_index + 1, total, console)

        # Render navigation help
        render_navigation_help(current_index + 1, total, console)

        # Empty Enter redraws the screen; unknown keys re-prompt in place.
        while True:
            user_input = get_user_input()
            if user_input == "" or user_input in {"n", "c", "p", "q", "r", "?"}:
                break
            if user_input:
                console.print("[hint]Use the keys shown above.[/hint]")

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

        elif user_input == "?":
            # Ask AI a question about the current concept
            if not GEMINI_AVAILABLE:
                console.print()
                console.print("[warning]AI requires google-genai package.[/warning]")
                console.print("[hint]Install with: pip install google-genai[/hint]")
                console.print()
                console.print("[hint]Press Enter to continue...[/hint]")
                read_prompt()
                continue

            if not is_gemini_configured():
                if not prompt_gemini_setup():
                    continue

            console.print()
            console.print("[info]Ask your question about this concept:[/info]")
            question = read_prompt("> ").strip()
            if not question:
                continue

            console.print()
            console.print("[hint]Thinking...[/hint]")

            client = GeminiClient()
            concept = concepts[current_index]
            answer = client.answer_question(
                context_title=concept.get("title", ""),
                context_content=concept.get("content", ""),
                learner_question=question,
                section_type="concept",
            )

            console.print()
            if answer:
                console.print("[info]AI Answer:[/info]")
                console.print()
                console.print(f"   {escape(str(answer))}")
            else:
                console.print("[warning]Could not get an answer. Please try again.[/warning]")

            console.print()
            console.print("[hint]Press Enter to continue...[/hint]")
            read_prompt()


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

    if result.message.startswith("Run the requested command"):
        return "Run the requested command; printing its expected output is not enough. Type 'solution' for an example."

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
    earned_points = {}
    manifest_drafts: dict[str, str] = {}

    practice_ids = [str(practice.get("id") or f"index:{index}")
                    for index, practice in enumerate(practices)]
    saved_state = load_practice_state(chapter_num)
    if saved_state:
        saved_completed = saved_state.get("completed_ids", [])
        if isinstance(saved_completed, list):
            completed = {index for index, item_id in enumerate(practice_ids)
                         if item_id in saved_completed}
        current_id = saved_state.get("current_id")
        if current_id in practice_ids:
            current_index = practice_ids.index(current_id)
        saved_points = saved_state.get("earned_points", {})
        if not isinstance(saved_points, dict):
            saved_points = {}
        earned_points = {practice_ids[index]: saved_points.get(practice_ids[index], practices[index].get("points", 0))
                         for index in completed}
        total_points = sum(earned_points.values())

    def save_checkpoint() -> None:
        save_practice_state(chapter_num, practice_ids[current_index],
                            [practice_ids[index] for index in sorted(completed)], earned_points)

    def finish_passed() -> str:
        new_points = record_section_points(chapter_num, "practice", total_points)
        clear_practice_state(chapter_num)
        if new_points > 0:
            gamification_result = update_gamification_data(new_points)
            if gamification_result.get("level_up"):
                read_prompt("\nPress Enter to continue...")
                clear_screen()
                print_banner()
                level_up = gamification_result["level_up"]
                render_level_up_celebration(
                    level_up["level"], level_up["name"],
                    level_up["total_score"], console,
                )
                _handle_share_prompt(level_up["level"], level_up["name"], console)
        return "passed"

    # Set active session
    set_active_session(chapter_num, "practice")

    while True:
        clear_screen()
        render_compact_breadcrumb(
            chapter_num, chapter_meta.get("title", ""), "Practice",
            current_index + 1, total, console,
        )

        practice = prepare_practice(practices[current_index])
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
        render_command_prompt("", console, multiline=practice.get("validation", {}).get("allow_heredoc", False))

        # Empty Enter redraws the current screen.
        user_command = get_command_input([hint] if hint else None)
        if not user_command:
            continue

        # Handle special inputs
        if user_command.lower() in ("q", "quit", "exit"):
            save_checkpoint()
            console.print(f"\n[info]Progress: {len(completed)}/{total} practices completed.[/info]")
            return "quit"

        if user_command.lower() in ("s", "skip", "n", "next"):
            if current_index < total - 1:
                current_index += 1
                save_checkpoint()
            else:
                # Last practice - allow completing section even with skips
                if len(completed) < total:
                    console.print(f"\n[hint]Skipping remaining practice(s). No points awarded for skipped items.[/hint]")
                    read_prompt("\nPress Enter...")
                if len(completed) == total:
                    return finish_passed()
                save_checkpoint()
                return "skipped"
            continue

        if user_command.lower() in ("p", "prev", "previous"):
            if current_index > 0:
                current_index -= 1
                save_checkpoint()
            continue

        if user_command.lower() == "hint":
            clue = practice.get("hint")
            if not clue:
                command = practice.get("command_hint", "")
                family = " ".join(command.split()[:2])
                clue = f"Start with the {family} command family." if family else "Review the task and its key points."
            console.print(f"\n[hint]{escape(str(clue))}[/hint]")
            read_prompt("\nPress Enter to continue...")
            continue

        if user_command.lower() == "solution":
            example = practice.get("command_hint", "")
            console.print(f"\n[hint]Example command: {escape(str(example))}[/hint]" if example else
                          "\n[hint]No example command is available for this task.[/hint]")
            read_prompt("\nPress Enter to continue...")
            continue

        if user_command.lower() == "edit" and practice.get("validation", {}).get("allow_heredoc"):
            user_command = edit_practice_manifest(practice, console, manifest_drafts.get(practice_ids[current_index]))
            if user_command is None:
                read_prompt("\nPress Enter to try again...")
                continue

        if user_command == "?":
            # Ask AI a question about the current practice
            if not GEMINI_AVAILABLE:
                console.print()
                console.print("[warning]AI requires google-genai package.[/warning]")
                console.print("[hint]Install with: pip install google-genai[/hint]")
                console.print()
                console.print("[hint]Press Enter to continue...[/hint]")
                read_prompt()
                continue

            if not is_gemini_configured():
                if not prompt_gemini_setup():
                    continue

            console.print()
            console.print("[info]Ask your question about this practice:[/info]")
            question = read_prompt("> ").strip()
            if not question:
                continue

            console.print()
            console.print("[hint]Thinking...[/hint]")

            # Send authored lesson context only; learner commands can include secrets.
            context = practice.get("instructions", "")

            # Include the command hint so AI knows what command is being taught
            cmd_hint = practice.get("command_hint", "")
            if cmd_hint:
                context += f"\n\nCommand being taught: {cmd_hint}"

            client = GeminiClient()
            answer = client.answer_question(
                context_title=practice.get("title", ""),
                context_content=context,
                learner_question=question,
                section_type="practice",
            )

            console.print()
            if answer:
                console.print("[info]AI Answer:[/info]")
                console.print()
                console.print(f"   {escape(str(answer))}")
            else:
                console.print("[warning]Could not get an answer. Please try again.[/warning]")

            console.print()
            console.print("[hint]Press Enter to continue...[/hint]")
            read_prompt()
            continue

        # Already completed - just show message
        if current_index in completed:
            console.print("\n[hint]Already completed! Type 's' or 'n' to continue.[/hint]")
            read_prompt("Press Enter...")
            continue

        # Catch malformed YAML and misplaced fields before touching the cluster.
        if practice.get("validation", {}).get("allow_heredoc") and "<<" in user_command:
            lines = user_command.splitlines()
            if len(lines) >= 3:
                manifest_drafts[practice_ids[current_index]] = "\n".join(lines[1:-1]) + "\n"
        manifest_issues = diagnose_heredoc_practice(practice, user_command)
        if manifest_issues:
            console.print("\n[warning]Check your YAML before applying it:[/warning]")
            for issue in manifest_issues:
                console.print(f"[warning]• {escape(str(issue))}[/warning]")
            console.print("[dim]Type edit to correct your saved draft, or solution to see a complete example.[/dim]")
            read_prompt("\nPress Enter to try again...")
            continue

        # Execute the user's command
        result = execute_command(user_command, timeout=practice.get("validation", {}).get("timeout", 30))
        # Display command output
        console.print()
        render_command_output(result.output, console)

        # Validate both the command intent and its output when authored.
        verdict = grade_practice_attempt(practice, user_command, result)

        if verdict.success:
            # Success!
            points = practice.get("points", 0)
            console.print()
            console.print("[success]✓ Practice check passed.[/success]")
            if points > 0:
                console.print(f"[points]+{points} points earned![/points]")

            completed.add(current_index)
            earned_points[practice_ids[current_index]] = points
            total_points += points
            save_checkpoint()

            if current_index < total - 1:
                console.print("\n[hint]Press Enter to continue...[/hint]")
                read_prompt()
                current_index += 1
                save_checkpoint()
            elif len(completed) == total:
                console.print("\n[success]All practices completed![/success]")
                console.print(f"[points]Total: {total_points} points[/points]")

                finish_passed()
                read_prompt("\nPress Enter to continue...")
                return "passed"
            else:
                read_prompt("\nPress Enter...")
        else:
            # Failed - show error and hint
            console.print()
            console.print(f"[error]✗ {escape(str(verdict.message))}[/error]")

            # Show hint
            hint_text = get_practice_hint(practice, verdict)
            render_hint(hint_text, console)

            console.print()
            console.print("[hint]Press Enter to try again...[/hint]")
            read_prompt()


def prompt_gemini_setup() -> bool:
    """Prompt user to set up Gemini API key.

    Returns:
        True if key was configured successfully.
    """
    console = get_console()

    console.print()
    console.print("[info]AI Assistant Setup[/info]")
    console.print()
    console.print("[hint]AI help is optional. Check Google's current availability and limits before creating a key.[/hint]")
    console.print()
    console.print("[info]How to get your free API key (takes ~1 minute):[/info]")
    console.print()
    console.print("  1. Go to: [link]https://aistudio.google.com/app/apikey[/link]")
    console.print("  2. Sign in with your Google account")
    console.print("  3. Click 'Create API Key' → Select any project")
    console.print("  4. Copy the generated key")
    console.print()
    console.print("[hint]Questions and exercise context are sent to the AI provider when you ask for help.[/hint]")
    console.print()
    console.print("[hint]Paste your API key here (or 'q' to skip):[/hint]")

    try:
        api_key = read_prompt("> ").strip()
    except (EOFError, KeyboardInterrupt):
        return False

    if api_key.lower() == "q" or not api_key:
        console.print("[hint]Skipped. You can set up later with 'kubepath config --set-key'[/hint]")
        return False

    # Validate the key
    console.print()
    console.print("[hint]Validating API key...[/hint]")

    client = GeminiClient(api_key=api_key)
    success, message = client.validate_api_key()

    if success:
        set_gemini_api_key(api_key)
        console.print("[success]✓ API key saved successfully![/success]")
        console.print("[hint]AI hints are now available during scenarios.[/hint]")
        read_prompt("\nPress Enter to continue...")
        return True
    else:
        console.print(f"[error]✗ {escape(str(message))}[/error]")
        console.print("[hint]Please check your API key and try again.[/hint]")
        read_prompt("\nPress Enter to continue...")
        return False


def interactive_scenarios(
    chapter_num: int,
    scenarios: list[dict],
    chapter_meta: dict,
    review_only: bool = False,
) -> str:
    """Run interactive debugging scenarios.

    Users investigate and fix broken K8s deployments.

    Args:
        chapter_num: The chapter number.
        scenarios: List of scenario dictionaries.
        chapter_meta: Chapter metadata dictionary.

    Returns:
        - "completed": All scenarios completed or skipped
        - "quit": User quit
    """
    console = get_console()
    total = len(scenarios)
    current_index = 0
    completed = set()
    total_points = 0

    scenario_ids = [str(scenario.get("id") or f"index:{index}")
                    for index, scenario in enumerate(scenarios)]
    # Load saved state if resuming
    saved_state = None if review_only else load_scenario_state(chapter_num)
    current_index, completed, total_points, _ = resolve_scenario_state(
        saved_state, scenario_ids,
    )
    if not review_only:
        solved_ids = set(load_progress().get("chapters", {}).get(str(chapter_num), {}).get("solved_scenario_ids", []))
        completed |= {index for index, item_id in enumerate(scenario_ids) if item_id in solved_ids}

    def persist_scenario(*args, **kwargs) -> None:
        if not review_only:
            save_scenario_state(*args, **kwargs)

    # Create scenario engine
    engine = create_scenario_engine(enable_ai=True)

    # Set active session
    if not review_only:
        set_active_session(chapter_num, "scenarios")

    def cleanup_scenario() -> None:
        if not engine.cleanup():
            console.print("[warning]Kubepath could not remove every scenario resource; a later attempt may be blocked.[/warning]")

    def handle_start_failure(message: str) -> str:
        console.print(f"[error]Scenario could not start: {escape(str(message))}[/error]")
        console.print("[hint]Press Enter to retry, 's' to skip, or 'q' to quit and keep your place.[/hint]")
        try:
            choice = read_prompt("> ").strip().lower()
        except (EOFError, KeyboardInterrupt):
            choice = "q"
        cleanup_scenario()
        if choice in {"q", "quit"}:
            return "quit"
        if choice in {"s", "skip"}:
            set_scenario_skipped(chapter_num, scenario_ids[current_index], True)
            persist_scenario(chapter_num, current_index + 1, completed, total_points,
                                scenario_ids=scenario_ids)
            return "skip"
        return "retry"

    while current_index < total:
        clear_screen()
        render_compact_breadcrumb(
            chapter_num, chapter_meta.get("title", ""), "Scenarios",
            current_index + 1, total, console,
        )
        if review_only:
            console.print("[hint]Retry mode · return to the skipped list when you leave · no XP[/hint]")

        scenario = scenarios[current_index]
        if review_only:
            scenario = {**scenario, "points": 0}

        # Check if already completed
        if current_index in completed:
            render_scenario(scenario, current_index + 1, total, console)
            console.print("\n[success]✓ Already completed[/success]")
            console.print()
            console.print("[hint]\\[n]ext  \\[q]uit[/hint]")
            nav = get_user_input()
            if nav == "n":
                current_index += 1
            elif nav == "q":
                cleanup_scenario()
                return "quit"
            continue

        # Prepare the scenario before rendering its task screen.
        manifest = scenario.get("manifest", "")
        clear_screen()
        render_compact_breadcrumb(
            chapter_num, chapter_meta.get("title", ""), "Scenarios",
            current_index + 1, total, console,
        )
        console.print("[info]Preparing scenario...[/info]")

        # Unfinished scenarios always start fresh; no partial state resumes.
        if has_yaml_content(manifest):
            console.print()
            if scenario.get("preload_kind_images"):
                console.print("[info]Preparing the scenario image for kind (this may take a moment)...[/info]")
            console.print("[warning]Deploying broken resources to your cluster...[/warning]")

            deploy_result = engine.start_scenario(scenario, fresh=True, preload_images=True)

            if not deploy_result.success:
                action = handle_start_failure(deploy_result.message)
                if action == "quit":
                    return "quit"
                if action == "skip":
                    current_index += 1
                continue
        else:
            # No manifest - start without deployment
            start_result = engine.start_scenario(scenario, fresh=True, preload_images=True)
            if not start_result.success:
                action = handle_start_failure(start_result.message)
                if action == "quit":
                    return "quit"
                if action == "skip":
                    current_index += 1
                continue
            if scenario.get("helm_setup"):
                console.print(f"[info]{escape(str(start_result.message))}[/info]")

        preview_commands: list[str] = []
        total_hints = len(scenario.get("hints", []))
        has_lab = has_yaml_content(manifest) or bool(scenario.get("helm_setup"))

        def current_hints_used() -> int:
            return engine.current_context.hint_manager.hints_used if engine.current_context else 0

        clear_screen()
        render_compact_breadcrumb(
            chapter_num, chapter_meta.get("title", ""), "Scenarios",
            current_index + 1, total, console,
        )
        render_scenario(scenario, current_index + 1, total, console)
        if has_lab:
            console.print("[success]Lab deployed. Investigate and fix the issue.[/success]")
        else:
            console.print("[info]Investigation task. Run the checks, then type v to verify.[/info]")
        render_scenario_navigation_help(
            current_index + 1, total, current_hints_used(), total_hints, console,
            show_ai=bool(GEMINI_AVAILABLE and is_gemini_configured()),
        )

        def show_task() -> None:
            clear_screen()
            render_compact_breadcrumb(
                chapter_num, chapter_meta.get("title", ""), "Scenarios",
                current_index + 1, total, console,
            )
            render_scenario(scenario, current_index + 1, total, console)
            render_scenario_navigation_help(
                current_index + 1, total, current_hints_used(), total_hints, console,
                show_ai=bool(GEMINI_AVAILABLE and is_gemini_configured()),
            )

        # Main scenario loop
        while True:
            # Empty Enter redraws the scenario task screen.
            user_input = get_command_input(preview_commands)
            if not user_input:
                show_task()
                continue

            if user_input.lower() == "task":
                show_task()
                continue
            if user_input.lower() in {"clear", "cls"}:
                show_task()
                continue
            if user_input.lower() in {"t", "tools"}:
                render_scenario_tools(scenario, console)
                continue

            # Handle navigation keys
            if user_input.lower() in ("q", "quit"):
                # Leaving an unfinished scenario does not save partial state;
                # it will restart fresh from the starter next time.
                cleanup_scenario()
                return "quit"

            if user_input.lower() in ("s", "skip"):
                console.print("[warning]Skip this scenario and move on? [y/N][/warning]")
                try:
                    confirmed = read_prompt("> ").strip().lower() in {"y", "yes"}
                except (EOFError, KeyboardInterrupt):
                    confirmed = False
                if not confirmed:
                    continue
                if not engine.skip_scenario():
                    console.print("[warning]Kubepath could not remove every scenario resource; a later attempt may be blocked.[/warning]")
                set_scenario_skipped(chapter_num, scenario_ids[current_index], True)
                # Save state after skipping (no current_scenario)
                persist_scenario(
                    chapter=chapter_num,
                    current_index=current_index + 1,  # Move to next
                    completed=completed,
                    total_points=total_points,
                    scenario_ids=scenario_ids,
                )
                current_index += 1
                break

            if user_input.lower() in ("v", "verify"):
                result = engine.validate_solution()
                if result.success:
                    # Success!
                    points = engine.calculate_score()
                    hints_used = current_hints_used()
                    render_scenario_result(
                        success=True,
                        message="You fixed it!",
                        points=scenario.get("points", 0),
                        hints_used=hints_used,
                        hint_penalty=scenario.get("hint_penalty", 5),
                        console=console,
                    )
                    render_scenario_debrief(scenario, console)
                    completed.add(current_index)
                    set_scenario_skipped(chapter_num, scenario_ids[current_index], False)
                    total_points += points
                    cleanup_scenario()

                    # Save state after completing scenario (no current_scenario)
                    persist_scenario(
                        chapter=chapter_num,
                        current_index=current_index + 1,  # Move to next
                        completed=completed,
                        total_points=total_points,
                        scenario_ids=scenario_ids,
                    )

                    console.print("\n[hint]Press Enter to continue...[/hint]")
                    read_prompt()
                    current_index += 1
                    break
                else:
                    render_scenario_result(
                        success=False,
                        message=result.message or "Not fixed yet. Keep investigating!",
                        console=console,
                    )
                continue

            if user_input.lower() in ("h", "hint"):
                hint = engine.get_hint()
                if hint:
                    render_scenario_hint(
                        hint["text"],
                        hint["number"],
                        hint["total"],
                        hint["penalty"],
                        console,
                    )
                else:
                    console.print("[warning]No more hints available![/warning]")
                continue

            if user_input.lower() in ("a", "ai", "?"):
                # AI hint
                if not GEMINI_AVAILABLE:
                    console.print("[warning]AI hints require google-genai package.[/warning]")
                    console.print("[hint]Install: pip install google-genai[/hint]")
                    continue

                if not is_gemini_configured():
                    # Prompt for API key setup
                    prompt_gemini_setup()
                    continue

                console.print("[hint]Getting AI hint...[/hint]")
                ai_hint = engine.get_ai_hint()
                if ai_hint:
                    console.print()
                    console.print(f"[info]AI Hint:[/info] {escape(str(ai_hint.hint_text))}")
                    if ai_hint.suggested_commands:
                        preview_commands = ai_hint.suggested_commands[:3]
                        console.print()
                        console.print("[hint]Try these commands:[/hint]")
                        for cmd in ai_hint.suggested_commands[:3]:
                            console.print(f"  [success]$ {escape(str(cmd))}[/success]")
                else:
                    console.print("[warning]Could not get AI hint. Try again later.[/warning]")
                continue

            # Execute as kubectl command
            if user_input:
                if run_scenario_editor(user_input, console):
                    continue
                result = engine.execute_learner_command(user_input)
                render_command_output(result.output, console)
                if not result.success:
                    console.print(f"[error]{escape(str(result.message))}[/error]")

                # Unfinished scenario progress is intentionally not saved.

    # The route can finish with skipped items; keep that separate from mastery.
    outcome = "passed" if len(completed) == total else "skipped"

    console.print()
    console.print(f"[info]Scenarios solved: {len(completed)}/{total}[/info]")
    if total_points > 0 and not review_only:
        console.print(f"[points]Total: {total_points} points[/points]")

        # Update gamification
        new_points = record_section_points(chapter_num, "scenarios", total_points)
        if new_points > 0:
            gamification_result = update_gamification_data(new_points)
        else:
            gamification_result = {}
        if gamification_result.get("level_up"):
            read_prompt("\nPress Enter to continue...")
            clear_screen()
            print_banner()
            level_up = gamification_result["level_up"]
            render_level_up_celebration(
                level_up["level"],
                level_up["name"],
                level_up["total_score"],
                console,
            )
            _handle_share_prompt(level_up["level"], level_up["name"], console)

    if not review_only:
        read_prompt("\nPress Enter to continue...")

    if not review_only:
        clear_scenario_state(chapter_num)

    return outcome


def _saved_quiz_matches_content(saved_state: dict, quiz_data: dict) -> bool:
    """Return False when a saved attempt was created from older quiz content."""
    saved_questions = saved_state.get("questions")
    current_questions = quiz_data.get("questions", [])
    if not isinstance(saved_questions, list) or not saved_questions:
        return True
    if len(saved_questions) != len(current_questions):
        return False
    for index, saved in enumerate(saved_questions):
        if not isinstance(saved, dict):
            return False
        if saved.get("_from_error_bank"):
            continue
        current = current_questions[index]
        if saved.get("question") != current.get("question"):
            return False
    return True


def interactive_quiz(
    chapter_num: int,
    quiz_data: dict,
    chapter_meta: dict,
) -> str:
    """Run interactive quiz with unlimited retries and AI help.

    Args:
        chapter_num: The chapter number.
        quiz_data: Quiz dictionary from chapter YAML.
        chapter_meta: Chapter metadata dictionary.

    Returns:
        - "passed": User met the passing score
        - "failed": User completed the attempt below the passing score
        - "quit": User quit
    """
    console = get_console()

    # Create quiz engine
    gemini = GeminiClient() if GEMINI_AVAILABLE and is_gemini_configured() else None
    engine = QuizEngine(chapter_num, quiz_data, gemini_client=gemini)
    engine.prepare_questions(error_bank_percent=20)

    def checkpoint() -> None:
        save_quiz_state(chapter_num, **engine.get_state_for_persistence())

    def pause(message: str = "\nPress Enter to continue...") -> bool:
        try:
            read_prompt(message)
            return True
        except (EOFError, KeyboardInterrupt):
            return False

    # Load saved state if resuming
    saved_state = load_quiz_state(chapter_num)
    if saved_state:
        if _saved_quiz_matches_content(saved_state, quiz_data):
            engine.restore_state(saved_state)
            console.print("[info]Resuming quiz from where you left off.[/info]")
            if not pause():
                return "quit"
        else:
            clear_quiz_state(chapter_num)
            console.print("[warning]Saved quiz used older course questions; starting this quiz fresh.[/warning]")
            if not pause():
                return "quit"

    # Set active session
    set_active_session(chapter_num, "quiz")

    # Quiz header
    total_questions = len(engine.questions)
    passing_score = engine.passing_score
    question_note = ""
    note_index = -1

    while not engine.is_complete():
        clear_screen()
        render_compact_breadcrumb(
            chapter_num, chapter_meta.get("title", ""), "Quiz",
            engine.current_index + 1, total_questions, console,
        )

        # Show quiz header
        render_quiz_header(passing_score, total_questions, console)

        # Get current question
        question = engine.get_current_question()
        if not question:
            break

        # Render question
        render_quiz_question(
            question,
            engine.current_index + 1,
            total_questions,
            console,
        )
        if question_note and note_index == engine.current_index:
            console.print()
            console.print(f"[hint]{escape(str(question_note))}[/hint]")

        # Show status
        console.print()
        status_parts = [
            f"[hint]Score: {engine.total_points} pts[/hint]",
        ]
        if engine.hints_used > 0:
            status_parts.append(f"[warning]AI Hints: {engine.hints_used} (up to {engine.hints_used * engine.ai_hint_penalty} pts)[/warning]")
        console.print("  ".join(status_parts))

        # Navigation help and type-aware input prompt
        q_type = question.get("type", "multiple_choice")
        option_count = len(question.get("options", [])) if q_type == "multiple_choice" else 2
        render_quiz_navigation_help(console, q_type, option_count)
        render_quiz_input_prompt(q_type, console, option_count)

        # Stay on this screen for empty or malformed input; only an actual
        # action clears/redraws.
        while True:
            try:
                answer = read_prompt("> ").strip()
            except (EOFError, KeyboardInterrupt):
                answer = "q"

            lowered = answer.lower()

            # Handle special inputs
            if lowered in ("q", "quit", "exit"):
                checkpoint()
                console.print("\n[info]Quiz progress saved. Resume anytime.[/info]")
                return "quit"

            if not answer:
                # Empty Enter: cleanly redraw the current question only.
                break

            if lowered in ("s", "skip"):
                engine.skip_question()
                console.print("\n[hint]Question skipped (0 points). Added to review list.[/hint]")
                if question.get("explanation"):
                    console.print(Text(f"Worked explanation: {question['explanation']}", style="hint"))
                checkpoint()
                if not pause():
                    return "quit"
                question_note = ""
                note_index = -1
                break

            if answer == "?":
                if not GEMINI_AVAILABLE:
                    console.print()
                    console.print("[warning]AI hints require google-genai package.[/warning]")
                    console.print("[hint]Install: pip install google-genai[/hint]")
                    if not pause():
                        return "quit"
                    continue

                if not is_gemini_configured():
                    if not prompt_gemini_setup():
                        if not pause():
                            return "quit"
                        continue
                    engine.gemini = GeminiClient()

                console.print()
                console.print("[hint]Getting AI hint...[/hint]")
                hint = engine.get_ai_hint(question)
                if hint:
                    console.print()
                    console.print(f"[info]AI Hint (up to -{engine.ai_hint_penalty} pts on this question):[/info]")
                    console.print()
                    console.print(f"   {escape(str(hint))}")
                    question_note = f"AI hint: {hint}"
                    note_index = engine.current_index
                else:
                    console.print("[warning]Could not get AI hint. Try again later.[/warning]")
                checkpoint()
                if not pause():
                    return "quit"
                break

            issue = engine.validate_answer_format(question, answer)
            if issue:
                console.print(f"[warning]{escape(str(issue))}[/warning]")
                continue

            # Check answer
            result = engine.check_answer(answer)
            console.print()
            render_quiz_result(
                result.correct,
                result.explanation,
                result.points_earned,
                console,
            )

            if not result.correct:
                # Wrong answer - can retry unlimited times
                if engine.current_index not in engine.answers:
                    engine.record_wrong_answer(answer)

                console.print()
                if not question.get("retry_hint"):
                    try:
                        lesson = load_chapter(chapter_num)
                        concept_index, _ = suggest_review_links(lesson, question)
                    except (ChapterNotFoundError, ChapterValidationError):
                        concept_index = 0
                    if concept_index:
                        title = lesson["concepts"][concept_index - 1]["title"]
                        console.print(f"[info]Related concept: {escape(str(title))} — kubepath concept {chapter_num} {concept_index}[/info]")
                console.print("[hint]Try again, press \\[?] for AI hint, or \\[s] to skip[/hint]")
                question_note = result.explanation
                note_index = engine.current_index
                checkpoint()
                if not pause("\nPress Enter to try again..."):
                    return "quit"
                break
            else:
                # Correct - move to next question
                engine.advance()
                question_note = ""
                note_index = -1
                checkpoint()
                if not pause("\nPress Enter to continue..."):
                    return "quit"
                break

    # Quiz complete
    clear_screen()
    print_banner()
    render_chapter_header(chapter_meta, console)

    summary = engine.get_summary()
    render_quiz_summary(
        score=summary["score"],
        max_score=summary["max_score"],
        correct_count=summary["correct"],
        total_questions=summary["total"],
        passed=summary["passed"],
        passing_score=passing_score,
        console=console,
        first_try_correct=summary["first_try_correct"],
    )
    render_quiz_takeaways(engine.questions, console)

    # Show additional stats
    console.print()
    if summary["hints_used"] > 0:
        console.print(f"[hint]AI Hints used: {summary['hints_used']} (-{summary['hint_penalty_total']} pts)[/hint]")
    if summary["error_bank_questions"] > 0:
        console.print(f"[hint]Review questions included: {summary['error_bank_questions']}[/hint]")

    # Failed attempts remain in the review bank and do not grant XP.
    new_points = record_quiz_attempt(chapter_num, summary["score"], summary["passed"])
    if new_points > 0:
        gamification_result = update_gamification_data(new_points)
        if gamification_result.get("level_up"):
            if pause():
                clear_screen()
                print_banner()
                level_up = gamification_result["level_up"]
                render_level_up_celebration(
                    level_up["level"],
                    level_up["name"],
                    level_up["total_score"],
                    console,
                )
                _handle_share_prompt(level_up["level"], level_up["name"], console)
                clear_screen()
                print_banner()
                render_chapter_header(chapter_meta, console)
                render_quiz_summary(
                    score=summary["score"], max_score=summary["max_score"],
                    correct_count=summary["correct"], total_questions=summary["total"],
                    passed=summary["passed"], passing_score=passing_score,
                    console=console, first_try_correct=summary["first_try_correct"],
                )
                render_quiz_takeaways(engine.questions, console)

    # Clear quiz state
    clear_quiz_state(chapter_num)

    if summary["passed"]:
        pause("\nPress Enter to continue to chapter completion...")
    return "passed" if summary["passed"] else "failed"


def run_chapter(chapter_num: int, start_section: str | None = None):
    """Run a chapter inside the isolated Kubepath namespace session."""
    with kubepath_namespace_session():
        return _run_chapter(chapter_num, start_section)


def _run_chapter(chapter_num: int, start_section: str | None = None):
    """Run full chapter flow: concepts → practice → scenarios → quiz.

    Args:
        chapter_num: Chapter number to run.
        start_section: Where to start ("concepts" or "practice").
    """
    console = get_console()

    try:
        chapter_data = load_chapter(chapter_num)
    except ChapterNotFoundError as e:
        clear_screen()
        print_banner()
        console.print(f"[error]Error: {escape(str(e))}[/error]")
        read_prompt("\nPress Enter...")
        return
    except ChapterValidationError as e:
        clear_screen()
        print_banner()
        console.print(f"[error]Invalid chapter: {escape(str(e))}[/error]")
        read_prompt("\nPress Enter...")
        return

    # Determine starting section - check active session first
    if not start_section:
        # Check active session (tracks where user actually is, e.g., mid-quiz)
        session = get_active_session()
        if session and session.get("chapter") == chapter_num:
            start_section = session.get("section")
        else:
            start_section = get_chapter_section(chapter_num)
    section = start_section
    start_from_last = False
    chapter_meta = chapter_data["chapter"]
    env_check_passed = False  # Track if environment check has already passed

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
                # Transition to practice - first check environment
                clear_screen()
                print_banner()
                render_section_transition("concepts", "practice", chapter_meta, console)
                render_chapter_summary(chapter_data, console)
                console.print()
                console.print("[hint]Press Enter to continue...[/hint]")
                try:
                    read_prompt()
                except (EOFError, KeyboardInterrupt):
                    return
                mark_section_completed(chapter_num, "concepts")

                # Check K8s environment before proceeding to practice
                practices = chapter_data.get("command_practice", [])
                if practices and get_hands_on_mode():
                    # Theory mode skips hands-on sections without a cluster check.
                    if not check_k8s_environment_interactive():
                        # User chose to skip practice - go to scenarios (which will route to quiz if skipped)
                        mark_section_completed(chapter_num, "practice", outcome="skipped")
                        section = "scenarios"
                        continue
                    env_check_passed = True  # Mark that env check passed

                section = "practice"

        elif section == "practice":
            practices = chapter_data.get("command_practice", [])

            if not practices:
                # No practice, go to scenarios
                mark_section_completed(chapter_num, "practice", outcome="skipped")
                section = "scenarios"
                continue

            # Check if hands-on mode is disabled
            if not get_hands_on_mode():
                render_hands_on_skip_message("practice", console)
                console.print("[hint]Press Enter to continue...[/hint]")
                read_prompt()
                mark_section_completed(chapter_num, "practice", outcome="skipped")
                section = "scenarios"
                continue

            # Check K8s environment (for direct `practice` command, skip if already checked)
            if not env_check_passed:
                if not check_k8s_environment_interactive():
                    # User skipped practice - go to scenarios
                    mark_section_completed(chapter_num, "practice", outcome="skipped")
                    section = "scenarios"
                    continue
                env_check_passed = True

            result = interactive_practice(
                chapter_num=chapter_num,
                practices=practices,
                chapter_meta=chapter_meta,
            )

            if result == "quit":
                return
            elif result in ("passed", "skipped"):
                mark_section_completed(chapter_num, "practice", outcome=result)
                section = "scenarios"

        elif section == "scenarios":
            scenarios = chapter_data.get("scenarios", [])

            if not scenarios:
                # No scenarios, go to quiz
                mark_section_completed(chapter_num, "scenarios", outcome="skipped")
                section = "quiz"
                continue

            # Check if hands-on mode is disabled
            if not get_hands_on_mode():
                clear_screen()
                print_banner()
                render_hands_on_skip_message("scenarios", console)
                console.print("[hint]Press Enter to continue...[/hint]")
                read_prompt()
                mark_section_completed(chapter_num, "scenarios", outcome="skipped")
                section = "quiz"
                continue

            # Transition to scenarios
            clear_screen()
            print_banner()
            render_section_transition("practice", "scenarios", chapter_meta, console)
            console.print()
            console.print("[hint]Press Enter to continue...[/hint]")
            try:
                read_prompt()
            except (EOFError, KeyboardInterrupt):
                return

            # Check K8s environment before scenarios
            if not check_k8s_environment_interactive():
                # User skipped scenarios - go to quiz
                mark_section_completed(chapter_num, "scenarios", outcome="skipped")
                section = "quiz"
                continue

            result = interactive_scenarios(
                chapter_num=chapter_num,
                scenarios=scenarios,
                chapter_meta=chapter_meta,
            )

            if result == "quit":
                return
            elif result in ("passed", "skipped"):
                mark_section_completed(chapter_num, "scenarios", outcome=result)
                section = "quiz"

        elif section == "quiz":
            quiz_data = chapter_data.get("quiz", {})

            if not quiz_data or not quiz_data.get("questions"):
                # No quiz, go directly to completed
                mark_section_completed(chapter_num, "quiz", outcome="skipped")
                section = "completed"
                continue

            # Transition to quiz
            clear_screen()
            print_banner()
            render_section_transition("scenarios", "quiz", chapter_meta, console)
            console.print()
            console.print("[hint]Press Enter to start the quiz...[/hint]")
            read_prompt()

            result = interactive_quiz(
                chapter_num=chapter_num,
                quiz_data=quiz_data,
                chapter_meta=chapter_meta,
            )

            if result == "quit":
                return
            elif result == "passed":
                mark_section_completed(chapter_num, "quiz")
                section = "completed"
            elif result == "failed":
                while True:
                    console.print("\n[hint][r] retry quiz  [s] restart chapter from scratch  [q] menu[/hint]")
                    choice = get_user_input()
                    if choice == "r":
                        break
                    if choice == "s":
                        clear_progress(chapter_num)
                        section = "concepts"
                        start_from_last = False
                        env_check_passed = False
                        break
                    if choice in {"q", ""}:
                        return
                continue

        elif section == "completed":
            # Show chapter completion
            clear_screen()
            print_banner()
            render_chapter_complete(chapter_meta, mastered=get_chapter_mastery(chapter_num), console=console)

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

                if user_input in ("", "n", "c"):
                    chapter_num = next_chapter
                    chapter_data = load_chapter(chapter_num)
                    chapter_meta = chapter_data["chapter"]
                    section = "concepts"
                    start_from_last = False
                    clear_active_session()
                    continue
                elif user_input == "m":
                    set_active_session(next_chapter, "concepts")
                    return  # Return to menu
                else:
                    set_active_session(next_chapter, "concepts")
                    return  # Quit
            else:
                # All chapters complete
                console.print()
                console.print("[success]Congratulations![/success]")
                console.print("[success]You've completed all available chapters![/success]")
                console.print()
                console.print("[hint]Press Enter to return to menu...[/hint]")
                read_prompt()
                clear_active_session()
                return


def interactive_reset():
    """Interactive reset progress flow."""
    console = get_console()

    clear_screen()
    print_banner()

    chapters = get_available_chapters()
    chapter_titles = get_chapter_titles()

    console.print()
    console.print("[chapter]Reset Progress[/chapter]")
    console.print()

    # Build options
    console.print("  [info]\\[a][/info] Reset ALL progress (start fresh)")
    for ch in chapters:
        title = chapter_titles.get(ch, f"Chapter {ch}")
        console.print(f"  [info]\\[{ch}][/info] Reset Chapter {ch}: {escape(str(title))}")
    console.print("  [info]\\[q][/info] Cancel")
    console.print()

    user_input = get_user_input()

    if user_input == "q":
        return

    if user_input == "a":
        # Confirm reset all
        console.print()
        console.print("[warning]This will reset ALL course progress.[/warning]")
        console.print("[hint]Type 'yes' to confirm, or press Enter to cancel:[/hint]")
        confirm = read_prompt("> ").strip().lower()
        if confirm == "yes":
            clear_progress(None)
            console.print()
            console.print("[success]All course progress has been reset.[/success]")
            console.print()
            console.print("[hint]Press Enter to continue...[/hint]")
            read_prompt()
        else:
            console.print("[info]Reset cancelled.[/info]")
            console.print()
            console.print("[hint]Press Enter to continue...[/hint]")
            read_prompt()
        return

    # Try to parse as chapter number
    try:
        chapter_num = int(user_input)
        if chapter_num in chapters:
            title = chapter_titles.get(chapter_num, f"Chapter {chapter_num}")
            console.print()
            console.print(f"[warning]This will reset progress for Chapter {chapter_num}: {escape(str(title))}[/warning]")
            console.print("[hint]Type 'yes' to confirm, or press Enter to cancel:[/hint]")
            confirm = read_prompt("> ").strip().lower()
            if confirm == "yes":
                clear_progress(chapter_num)
                console.print()
                console.print(f"[success]Progress reset for Chapter {chapter_num}.[/success]")
                console.print()
                console.print("[hint]Press Enter to continue...[/hint]")
                read_prompt()
            else:
                console.print("[info]Reset cancelled.[/info]")
                console.print()
                console.print("[hint]Press Enter to continue...[/hint]")
                read_prompt()
    except ValueError:
        pass  # Invalid input, just return to menu


def interactive_configure_ai():
    """Interactive AI configuration flow."""
    console = get_console()

    clear_screen()
    print_banner()

    console.print()
    console.print("[chapter]Configure AI Assistant[/chapter]")
    console.print()

    # Show current status
    if is_gemini_configured():
        console.print("[success]Status: AI is configured ✓[/success]")
        console.print()
        console.print("  [info]\\[c][/info] Change API key")
        console.print("  [info]\\[r][/info] Remove API key")
        console.print("  [info]\\[q][/info] Back to menu")
    else:
        console.print("[warning]Status: AI is not configured[/warning]")
        console.print()
        console.print("  [info]\\[s][/info] Set up API key")
        console.print("  [info]\\[q][/info] Back to menu")

    console.print()
    user_input = get_user_input()

    if user_input == "q":
        return

    if is_gemini_configured():
        if user_input == "c":
            # Change API key
            console.print()
            prompt_gemini_setup()
        elif user_input == "r":
            # Remove API key
            console.print()
            console.print("[warning]This will remove your saved API key.[/warning]")
            console.print("[hint]Type 'yes' to confirm, or press Enter to cancel:[/hint]")
            confirm = read_prompt("> ").strip().lower()
            if confirm == "yes":
                clear_gemini_api_key()
                console.print()
                console.print("[success]API key removed.[/success]")
                console.print()
                console.print("[hint]Press Enter to continue...[/hint]")
                read_prompt()
            else:
                console.print("[info]Cancelled.[/info]")
                console.print()
                console.print("[hint]Press Enter to continue...[/hint]")
                read_prompt()
    else:
        if user_input == "s":
            # Set up API key
            console.print()
            prompt_gemini_setup()


def interactive_configure_hands_on():
    """Interactive hands-on mode configuration flow."""
    console = get_console()

    clear_screen()
    print_banner()

    console.print()
    console.print("[chapter]Configure Hands-On Mode[/chapter]")
    console.print()

    current_mode = get_hands_on_mode()
    render_hands_on_toggle_menu(current_mode, console)

    console.print()
    user_input = get_user_input()

    if user_input == "t":
        # Toggle hands-on mode
        new_mode = not current_mode
        set_hands_on_mode(new_mode)

        console.print()
        if new_mode:
            console.print("[success]Hands-On Mode ENABLED![/success]")
            console.print("[dim]You'll now be able to practice kubectl commands.[/dim]")
            console.print("[dim]Use Docker for image exercises and a reachable Kubernetes cluster for kubectl labs.[/dim]")
        else:
            console.print("[warning]Hands-On Mode DISABLED[/warning]")
            console.print("[dim]You'll learn theory and take quizzes only.[/dim]")
            console.print("[dim]Practice and Scenario sections will be skipped.[/dim]")

        console.print()
        console.print("[hint]Press Enter to continue...[/hint]")
        read_prompt()
    # 'b' or any other key returns to menu


def prompt_hands_on_mode_choice():
    """First-run prompt for hands-on mode selection.

    Shows welcome screen asking user to choose between Full Experience
    (requires K8s setup) or Theory Only mode.
    """
    console = get_console()

    clear_screen()
    print_banner()

    render_hands_on_choice(console)

    console.print()
    console.print("[hint]Enter your choice [1/2]:[/hint]")

    while True:
        try:
            user_input = read_prompt("> ").strip()
        except (EOFError, KeyboardInterrupt):
            # Default to theory mode if interrupted
            set_hands_on_mode(False)
            return

        if user_input == "1":
            set_hands_on_mode(True)
            console.print()
            console.print("[success]Full Experience mode enabled![/success]")
            console.print("[dim]Use Docker for image exercises and a reachable Kubernetes cluster for kubectl labs.[/dim]")
            console.print("[dim]You can check your setup from the main menu [e].[/dim]")
            break
        elif user_input == "2":
            set_hands_on_mode(False)
            console.print()
            console.print("[info]Theory Only mode enabled.[/info]")
            console.print("[dim]You can enable hands-on mode later from the main menu [h].[/dim]")
            break
        else:
            console.print("[warning]Please enter 1 or 2[/warning]")

    console.print()
    console.print("[hint]Press Enter to continue...[/hint]")
    read_prompt()


def browse_chapters():
    """Browse and select chapters grouped by CKAD modules."""
    console = get_console()

    while True:
        clear_screen()
        print_banner()

        chapters = get_available_chapters()
        modules = load_modules()
        chapter_titles = get_chapter_titles()
        progress = load_progress()
        records = progress.get("chapters", {})

        if not chapters:
            console.print("[warning]No chapters found.[/warning]")
            read_prompt("\nPress Enter...")
            return

        console.print("[info]Browse Chapters by CKAD Module[/info]")
        console.print(f"[hint]Weak questions due today: {get_due_review_count()} · run 'kubepath review'[/hint]\n")

        # Group chapters by module
        for module in modules:
            module_name = module.get("name", "Unknown")
            ckad_weight = module.get("ckad_weight", 0)
            module_chapters = module.get("chapters", [])

            # Calculate module completion
            completed_count = 0
            for ch_num in module_chapters:
                if ch_num in chapters:
                    section = records.get(str(ch_num), {}).get("section", "concepts")
                    if section == "completed":
                        completed_count += 1

            total_in_module = len([c for c in module_chapters if c in chapters])

            # Module header with CKAD percentage
            if ckad_weight > 0:
                console.print(f"[chapter]{module_name}[/chapter] [hint]({ckad_weight}% of CKAD)[/hint]")
            else:
                console.print(f"[chapter]{module_name}[/chapter] [hint](Foundation)[/hint]")

            if total_in_module > 0:
                console.print(f"  [hint]{completed_count}/{total_in_module} completed[/hint]")
            if module.get("review_scenarios"):
                console.print(f"  [hint]Optional review: kubepath module-challenge {module['id']}[/hint]")

            # List chapters in this module
            for ch_num in module_chapters:
                if ch_num not in chapters:
                    continue

                title = chapter_titles.get(ch_num, f"Chapter {ch_num}")
                record = records.get(str(ch_num), {})
                section = record.get("section", "concepts")

                # Progress indicator
                if section == "completed":
                    status = "[success]✓[/success]"
                elif section in ("practice", "scenarios"):
                    status = "[hint]→[/hint]"
                elif record.get("current_concept", 0) > 0:
                    status = "[hint]○[/hint]"
                else:
                    status = " "

                retry = " [warning]quiz retry due[/warning]" if (
                    section == "quiz" and record.get("quiz_attempts", 0) > 0
                    and not record.get("quiz_completed")
                ) else ""
                skipped_count = 0
                if record.get("skipped_scenario_ids") or record.get("scenario_state"):
                    chapter_scenarios = load_chapter(ch_num).get("scenarios", [])
                    scenario_ids = [str(item.get("id") or f"index:{index}")
                                    for index, item in enumerate(chapter_scenarios)]
                    skipped_count = len(get_skipped_scenario_ids(ch_num, scenario_ids))
                retry_scenarios = f" [warning]({skipped_count} skipped · r {ch_num})[/warning]" if skipped_count else ""
                chapter_meta_item = load_chapter(ch_num)["chapter"]
                priority = chapter_meta_item.get("priority")
                difficulty = chapter_meta_item.get("difficulty")
                tags = [priority_label(priority)] if priority else []
                if difficulty:
                    tags.append(str(difficulty).capitalize())
                priority_tag = f" [hint]({', '.join(tags)})[/hint]" if tags else ""
                console.print(f"    {status} [info]\\[{ch_num}][/info] {title}{priority_tag}{retry}{retry_scenarios}")

            console.print()

        console.print("[hint]chapter number: open · 'r N': retry skipped scenarios · 'card N': recap · 'k N': practice recall · q: quit[/hint]")

        try:
            user_input = read_prompt("> ").strip().lower()
        except (EOFError, KeyboardInterrupt):
            return

        if user_input == "q":
            return
        if user_input == "":
            continue

        if user_input.startswith(("card ", "k ")):
            command, chapter_text = user_input.split(" ", 1)
            if chapter_text.isdigit() and int(chapter_text) in chapters:
                from kubepath.content.recall import run_recall
                run_recall(int(chapter_text), card=command == "card")
            else:
                console.print("[warning]Choose a listed chapter number.[/warning]")
            read_prompt("Press Enter to return to chapters...")
            continue

        if user_input.startswith("r "):
            chapter_text = user_input[2:].strip()
            if chapter_text.isdigit() and int(chapter_text) in chapters:
                retry_skipped_scenarios(int(chapter_text))
                continue
            console.print("[warning]Choose a listed chapter number.[/warning]")
            read_prompt("Press Enter...")
            continue

        try:
            selected = int(user_input)
            if selected in chapters:
                record = records.get(str(selected), {})
                if record.get("section") == "completed":
                    title = chapter_titles.get(selected, f"Chapter {selected}")
                    console.print()
                    console.print(f"[info]Chapter {selected} completed: {escape(str(title))}[/info]")
                    console.print("[hint]\\[c] Recall card  \\[k] Practice recall  \\[r] Retry skipped scenarios  \\[v] Revisit a section  \\[b] Back[/hint]")
                    action = get_user_input()
                    if action == "c":
                        from kubepath.content.recall import run_recall
                        run_recall(selected, card=True)
                        read_prompt("Press Enter to return to chapters...")
                    elif action == "k":
                        from kubepath.content.recall import run_recall
                        run_recall(selected)
                        read_prompt("Press Enter to return to chapters...")
                    elif action == "r":
                        retry_skipped_scenarios(selected)
                    elif action == "v":
                        console.print("[hint]Section: \\[c]oncepts \\[p]ractice \\[s]cenarios \\[q]uiz[/hint]")
                        choice = get_user_input()
                        section_map = {"c": "concepts", "p": "practice", "s": "scenarios", "q": "quiz"}
                        if choice in section_map:
                            run_chapter(selected, section_map[choice])
                            return
                    continue
                run_chapter(selected)
                return
            console.print(f"[warning]Chapter {selected} not found.[/warning]")
            read_prompt("Press Enter...")
        except ValueError:
            console.print("[warning]Enter a valid chapter number.[/warning]")
            read_prompt("Press Enter...")


def retry_skipped_scenarios(chapter_num: int) -> None:
    """Retry a skipped scenario and return to the chapter browser."""
    console = get_console()
    chapter = load_chapter(chapter_num)
    scenarios = chapter.get("scenarios", [])
    scenario_ids = [str(item.get("id") or f"index:{index}")
                    for index, item in enumerate(scenarios)]
    record = load_progress().get("chapters", {}).get(str(chapter_num), {})
    untracked_replay = bool(record.get("scenarios_completed")) and not get_skipped_scenario_ids(chapter_num, scenario_ids)
    while True:
        skipped_ids = set(get_skipped_scenario_ids(chapter_num, scenario_ids))
        skipped = (scenarios if untracked_replay else
                   [scenario for index, scenario in enumerate(scenarios)
                    if scenario_ids[index] in skipped_ids])
        clear_screen()
        console.print(f"[info]Chapter {chapter_num}: {'revisit scenarios' if untracked_replay else 'skipped scenarios'}[/info]")
        if not skipped:
            console.print("[success]No skipped scenarios left.[/success]")
            read_prompt("\nPress Enter to return to chapters...")
            return
        if untracked_replay:
            console.print("[hint]No tracked skips. Older completed sections may have lost skip details; choose any scenario to revisit.[/hint]")
        for index, scenario in enumerate(skipped, 1):
            console.print(f"  [info]\\[{index}][/info] {escape(str(scenario.get('title', scenario.get('id', 'Scenario'))))}")
        console.print("[hint]Choose a scenario, or q to return to chapters. Retries do not advance the lesson or award XP.[/hint]")
        try:
            choice = read_prompt("> ").strip().lower()
        except (EOFError, KeyboardInterrupt):
            return
        if choice in {"q", ""}:
            return
        if choice.isdigit() and 1 <= int(choice) <= len(skipped):
            result = interactive_scenarios(chapter_num, [skipped[int(choice) - 1]], chapter["chapter"], review_only=True)
            if result == "passed":
                mark_reviewed_scenarios_passed(chapter_num, scenario_ids)
        else:
            console.print("[warning]Choose a listed number.[/warning]")
            read_prompt("Press Enter...")


def run_doctor():
    """Run environment check."""
    console = get_console()
    clear_screen()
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
        read_prompt("\nPress Enter...")
        return

    env = detect_k8s_environment()
    if env:
        console.print(f"  [success]Context:[/success] {env.context}")
        console.print(f"  [success]Provider:[/success] {env.provider}")

        if env.is_running:
            console.print("  [success]Cluster:[/success] Running")
            console.print("\n[success]Your environment is ready for kubepath![/success]")
        else:
            console.print("  [warning]Cluster:[/warning] Not responding")
            if env.provider == "minikube":
                console.print("\n[hint]Try: minikube start[/hint]")
            else:
                console.print("\n[hint]Start the selected cluster or choose a reachable context.[/hint]")
    else:
        console.print("  [warning]Context:[/warning] Not configured")
        show_setup_guide(os_info)

    read_prompt("\nPress Enter...")


@app.callback(invoke_without_command=True)
def main(
    ctx: typer.Context,
    version: bool = typer.Option(False, "--version", help="Show the installed Kubepath version"),
):
    """Interactive CLI for learning Kubernetes.

    Run without arguments to see the main menu.
    """
    if version:
        typer.echo(f"Kubepath {__version__}")
        raise typer.Exit()

    if ctx.invoked_subcommand is not None:
        return  # Subcommand specified, let it run

    with kubepath_namespace_session():
        _run_interactive_session()


def _run_interactive_session():
    # Auto-update check (silent, non-blocking)
    if should_check_for_updates():
        _perform_silent_update()

    # First-run: prompt for hands-on mode choice
    if not is_hands_on_configured():
        prompt_hands_on_mode_choice()

    # Opening the menu is not a learning action. Offer a catch-up before resuming.
    from kubepath.content.recall import offer_comeback
    offer_comeback()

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
                elif action == "recall":
                    from kubepath.content.recall import run_recall
                    run_recall()
                    read_prompt("\nPress Enter to return to the menu...")
                elif action == "configure_hands_on":
                    interactive_configure_hands_on()
                elif action == "doctor":
                    run_doctor()
                elif action == "configure_ai":
                    interactive_configure_ai()
                elif action == "reset":
                    interactive_reset()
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
        elif action == "recall":
            from kubepath.content.recall import run_recall
            run_recall()
            read_prompt("\nPress Enter to return to the menu...")
        elif action == "configure_hands_on":
            interactive_configure_hands_on()
        elif action == "doctor":
            run_doctor()
        elif action == "configure_ai":
            interactive_configure_ai()
        elif action == "reset":
            interactive_reset()


# Keep existing commands for power users
@app.command()
def backups():
    """List local snapshots of earlier progress saves."""
    snapshots = list_progress_backups()
    if not snapshots:
        get_console().print("[info]No progress snapshots yet.[/info]")
        return
    get_console().print("[info]Progress snapshots (newest first):[/info]")
    for snapshot in snapshots:
        get_console().print(f"  {snapshot.name}")


@app.command()
def recover(backup: str = typer.Argument(..., help="Snapshot filename from 'kubepath backups'")):
    """Restore a snapshot when the current save is missing or damaged."""
    try:
        damaged = recover_progress(backup)
    except (ValueError, FileNotFoundError, ProgressCorruptionError) as exc:
        get_console().print(f"[error]{exc}[/error]")
        raise typer.Exit(code=1) from exc
    get_console().print("[success]Progress restored from the selected snapshot.[/success]")
    if damaged:
        get_console().print(f"[hint]Damaged original kept at {damaged}[/hint]")


@app.command(name="next")
def next_step():
    """Recommend the highest-value next action."""
    console = get_console()
    from kubepath.content.recall import due_items
    due_recall = due_items()
    due_review = get_due_review_count()
    progress = load_progress()
    records = progress.get("chapters", {})
    chapters = get_available_chapters()
    active = progress.get("active_chapter")
    active_section = progress.get("active_section", "concepts")
    next_chapter = next((ch for ch in chapters if records.get(str(ch), {}).get("section") != "completed"), None)
    if due_recall:
        console.print(f"[info]Recommended: review {len(due_recall)} due recall question(s).[/info]")
        console.print("[hint]Run: kubepath recall[/hint]")
    elif due_review:
        console.print(f"[info]Recommended: clear {due_review} weak review question(s).[/info]")
        console.print("[hint]Run: kubepath review[/hint]")
    elif active and active in chapters:
        title = ""
        try:
            title = load_chapter(active)["chapter"]["title"]
        except (ChapterNotFoundError, ChapterValidationError):
            pass
        console.print(f"[info]Recommended: continue Chapter {active} ({title}) at {active_section}.[/info]")
        console.print(f"[hint]Run: kubepath start {active}[/hint]")
    elif next_chapter:
        title = ""
        try:
            title = load_chapter(next_chapter)["chapter"]["title"]
        except (ChapterNotFoundError, ChapterValidationError):
            pass
        console.print(f"[info]Recommended: start Chapter {next_chapter}: {title}.[/info]")
        console.print(f"[hint]Run: kubepath start {next_chapter}[/hint]")
    else:
        console.print("[success]All chapters are complete. Try recall or module-challenge to keep skills sharp.[/success]")
    if due_recall or due_review:
        console.print(f"[hint]Also due: {due_review} weak question(s), {len(due_recall)} recall question(s).[/hint]")


@app.command()
def explain(chapter: int = typer.Argument(..., help="Chapter number to explain from memory")):
    """Explain a chapter's key ideas from memory and self-rate the result."""
    from kubepath.content.recall import _run_explain
    _run_explain(chapter)


@app.command()
def search(term: str = typer.Argument(..., help="Text to search across chapter content")):
    """Search chapter titles, summaries, concepts, and questions without changing progress."""
    console = get_console()
    needle = term.lower()
    hits = []
    for number in get_available_chapters():
        try:
            chapter = load_chapter(number)
        except (ChapterNotFoundError, ChapterValidationError):
            continue
        title = chapter["chapter"].get("title", "")
        haystacks = [title, chapter["chapter"].get("description", "")]
        haystacks += chapter.get("chapter_summary", [])
        haystacks += [c.get("title", "") + " " + c.get("content", "") for c in chapter.get("concepts", [])]
        haystacks += [s.get("title", "") for s in chapter.get("scenarios", [])]
        haystacks += [q.get("question", "") + " " + q.get("explanation", "") for q in chapter.get("quiz", {}).get("questions", [])]
        for text in haystacks:
            if needle in str(text).lower():
                hits.append((number, title, " ".join(str(text).split())[:140]))
                break
    if not hits:
        console.print(f"[warning]No matches for {term!r}.[/warning]")
        return
    console.print(f"[info]{len(hits)} chapter(s) matched {term!r}:[/info]")
    for number, title, snippet in hits:
        console.print(f"  [info]\\[{number}][/info] {escape(str(title))} — {escape(snippet)}")


@app.command()
def stats():
    """Show course completion, verified mastery, and review needs."""
    console = get_console()
    progress = load_progress()
    chapter_numbers = get_available_chapters()
    records = progress.get("chapters", {})
    completed = [number for number in chapter_numbers if records.get(str(number), {}).get("section") == "completed"]
    mastered = [number for number in completed if get_chapter_mastery(number)]
    skipped = [number for number in completed if "skipped" in records.get(str(number), {}).get("section_outcomes", {}).values()]
    legacy = [number for number in completed if not records.get(str(number), {}).get("section_outcomes")]
    console.print(f"[info]Chapters completed:[/info] {len(completed)}/{len(chapter_numbers)}")
    console.print(f"[success]Chapters mastered:[/success] {len(mastered)}/{len(chapter_numbers)}")
    console.print(f"[hint]Completed with a skipped stage: {len(skipped)}[/hint]")
    console.print(f"[hint]Legacy completions without mastery evidence: {len(legacy)}[/hint]")
    console.print(f"[hint]Questions in review bank: {len(load_error_bank())} (due: {get_due_review_count()})[/hint]")
    from kubepath.content.recall import due_items
    console.print(f"[hint]Chapter recall questions due: {len(due_items())}[/hint]")
    if progress.get("active_chapter"):
        console.print(f"[chapter]Resume: Chapter {progress['active_chapter']} · {progress.get('active_section', 'concepts')}[/chapter]")


@app.command()
def review():
    """Recall due weak questions without moving chapter progress."""
    console = get_console()
    questions = get_error_bank_questions(count=10)
    if not questions:
        console.print("[info]No weak questions are due today.[/info]")
        return
    engine = QuizEngine(-1, {"questions": questions})
    engine.prepare_questions(error_bank_percent=0)
    for index, question in enumerate(engine.questions, 1):
        source = question.get("_source_chapter")
        chapter_data = None
        if isinstance(source, int) and source > 0:
            try:
                chapter_data = load_chapter(source)
            except (ChapterNotFoundError, ChapterValidationError):
                pass
        console.print(f"[chapter]Review {index}/{len(engine.questions)}[/chapter]")
        render_quiz_question(question, index, len(engine.questions), console)
        if chapter_data is not None:
            console.print(f"[hint]From chapter {source}. Type 'lesson' for its key takeaways.[/hint]")
        while True:
            try:
                answer = read_prompt("> ").strip()
            except (EOFError, KeyboardInterrupt):
                return
            if answer.lower() in {"q", "quit", "exit"}:
                return
            if answer.lower() == "lesson" and chapter_data is not None:
                render_chapter_summary(chapter_data, console)
                continue
            if answer.lower() in {"s", "skip"}:
                console.print(question.get('explanation', 'Review this topic and try again later.'), markup=False)
                break
            if engine._validate_answer(question, answer):
                record_review_success(question.get("question", ""))
                console.print("[success]Correct. This weak item is cleared.[/success]")
                console.print(question.get('explanation', ''), markup=False)
                if chapter_data is not None:
                    concept_index, scenario = suggest_review_links(chapter_data, question)
                    if concept_index:
                        title = chapter_data["concepts"][concept_index - 1]["title"]
                        console.print(f"[info]Revisit: {escape(str(title))} — kubepath concept {source} {concept_index}[/info]")
                    if scenario:
                        console.print(f"[info]Transfer task: {escape(str(scenario['title']))} — kubepath challenge {source} {escape(str(scenario['id']))}[/info]")
                break
            question_data = {key: value for key, value in question.items() if not key.startswith("_")}
            save_to_error_bank(source if isinstance(source, int) else -1, question_data, answer)
            console.print("[warning]Not yet. This question will return in a later review.[/warning]")
            break


@app.command()
def concept(
    chapter: int = typer.Argument(..., help="Chapter number"),
    index: int = typer.Argument(..., help="Concept number shown in the chapter"),
):
    """Read one lesson concept without changing progress."""
    try:
        chapter_data = load_chapter(chapter)
    except (ChapterNotFoundError, ChapterValidationError) as exc:
        get_console().print(f"[error]{exc}[/error]")
        raise typer.Exit(code=1) from exc
    concepts = chapter_data["concepts"]
    if not 1 <= index <= len(concepts):
        get_console().print(f"[error]Chapter {chapter} has concepts 1–{len(concepts)}.[/error]")
        raise typer.Exit(code=1)
    render_concept(concepts[index - 1], index, len(concepts))


def _run_standalone_challenge(chapter: int, scenario_id: str) -> bool:
    """Run one isolated scenario inside the Kubepath namespace session."""
    with kubepath_namespace_session():
        return _run_standalone_challenge_body(chapter, scenario_id)


def _run_standalone_challenge_body(chapter: int, scenario_id: str) -> bool:
    """Run one isolated scenario and report whether the learner solved it."""
    console = get_console()
    try:
        chapter_data = load_chapter(chapter)
    except (ChapterNotFoundError, ChapterValidationError) as exc:
        console.print(f"[error]{escape(str(exc))}[/error]")
        raise typer.Exit(code=1) from exc
    scenarios = chapter_data.get("scenarios", [])
    selected = next((item for item in scenarios if item.get("id") == scenario_id), None)
    if selected is None:
        console.print(f"[error]Scenario {escape(str(scenario_id))} is not in chapter {chapter}.[/error]")
        raise typer.Exit(code=1)
    position = scenarios.index(selected) + 1
    clear_screen()
    render_compact_breadcrumb(chapter, chapter_data["chapter"].get("title", ""), "Challenge", position, len(scenarios), console)
    render_scenario({**selected, "points": 0}, position, len(scenarios), console)
    console.print("[hint]Standalone challenge · course progress and XP stay the same[/hint]")
    engine = create_scenario_engine(enable_ai=False)
    try:
        start_result = engine.start_scenario(selected, preload_images=True)
        if not start_result.success:
            console.print(f"[error]Scenario could not start: {escape(str(start_result.message))}[/error]")
            raise typer.Exit(code=1)
        clear_screen()
        render_compact_breadcrumb(chapter, chapter_data["chapter"].get("title", ""), "Challenge", position, len(scenarios), console)
        render_scenario({**selected, "points": 0}, position, len(scenarios), console)
        console.print("[success]Broken resources are ready. Diagnose and repair them.[/success]")
        render_scenario_navigation_help(position, len(scenarios), 0, len(selected.get("hints", [])), console)
        while True:
            command = get_command_input()
            if command.lower() in {"task", "?", "clear", "cls", ""}:
                clear_screen()
                render_compact_breadcrumb(chapter, chapter_data["chapter"].get("title", ""), "Challenge", position, len(scenarios), console)
                render_scenario({**selected, "points": 0}, position, len(scenarios), console)
                render_scenario_navigation_help(position, len(scenarios), 0, len(selected.get("hints", [])), console)
                continue
            if command.lower() in {"q", "quit"}:
                return False
            if command.lower() in {"t", "tools"}:
                render_scenario_tools(selected, console)
                continue
            if command.lower() in {"h", "hint"}:
                hint = engine.get_hint()
                if hint:
                    render_scenario_hint(hint["text"], hint["number"], hint["total"], hint["penalty"], console)
                else:
                    console.print("[hint]No more hints available.[/hint]")
                continue
            if command.lower() in {"v", "verify"}:
                result = engine.validate_solution()
                render_scenario_result(result.success, result.message, console=console)
                if result.success:
                    render_scenario_debrief(selected, console)
                    return True
                continue
            if command:
                if run_scenario_editor(command, console):
                    continue
                result = engine.execute_learner_command(command)
                render_command_output(result.output, console)
                if not result.success:
                    console.print(f"[error]{escape(str(result.message))}[/error]")
    finally:
        engine.cleanup()


@app.command()
def challenge(
    chapter: int = typer.Argument(..., help="Chapter number"),
    scenario_id: str = typer.Argument(..., help="Scenario ID, such as scenario-02"),
):
    """Retry one scenario without changing chapter progress or earning XP."""
    _run_standalone_challenge(chapter, scenario_id)


@app.command(name="module-challenge")
def module_challenge(
    module_id: int | None = typer.Argument(None, help="Module ID; omit to list modules"),
):
    """Run an optional sequence of reviewed scenarios, with no XP or progress changes."""
    console = get_console()
    modules = load_modules()
    if module_id is None:
        console.print("[info]Optional module practice[/info]")
        for module in modules:
            count = len(module.get("review_scenarios", []))
            if count:
                console.print(f"  {module['id']}: {escape(str(module['name']))} ({count} labs)")
        console.print("[hint]Run kubepath module-challenge <id> to begin.[/hint]")
        return

    selected = next((module for module in modules if module.get("id") == module_id), None)
    if selected is None or not selected.get("review_scenarios"):
        console.print(f"[error]Module {module_id} has no review circuit.[/error]")
        raise typer.Exit(code=1)

    labs = selected["review_scenarios"]
    console.print(f"[info]{escape(str(selected['name']))} review[/info]")
    console.print("[hint]These labs are independent. They do not change chapter progress or award XP.[/hint]")
    for index, (chapter, scenario_id) in enumerate(labs, 1):
        console.print(f"\n[chapter]Lab {index}/{len(labs)}: Chapter {chapter} · {escape(str(scenario_id))}[/chapter]")
        if not _run_standalone_challenge(chapter, scenario_id):
            console.print(f"[hint]Review paused after {index - 1} completed lab(s).[/hint]")
            return
        if index < len(labs):
            console.print("[hint]Press Enter for the next lab, or type q to stop.[/hint]")
            try:
                if read_prompt("> ").strip().lower() in {"q", "quit"}:
                    console.print(f"[hint]Review paused after {index} completed lab(s).[/hint]")
                    return
            except (EOFError, KeyboardInterrupt):
                console.print(f"[hint]Review paused after {index} completed lab(s).[/hint]")
                return
    console.print(f"[success]Module review complete: {len(labs)}/{len(labs)} labs solved.[/success]")


@app.command()
def recall(
    chapter: int | None = typer.Argument(None, help="Chapter number; omit for due questions"),
    card: bool = typer.Option(False, "--card", help="Read the chapter reference without changing progress"),
    exam: bool = typer.Option(False, "--exam", help="Take an optional cumulative check"),
):
    """Revisit chapter ideas and answer scheduled questions."""
    from kubepath.content.recall import run_recall
    run_recall(chapter, card=card, exam=exam)


@app.command()
def summary(
    chapter: int = typer.Argument(..., help="Chapter number to review"),
):
    """Review chapter takeaways without changing progress."""
    try:
        chapter_data = load_chapter(chapter)
    except (ChapterNotFoundError, ChapterValidationError) as exc:
        get_console().print(f"[error]{exc}[/error]")
        raise typer.Exit(code=1) from exc
    render_chapter_summary(chapter_data)


@app.command()
def start(
    chapter: int = typer.Argument(..., help="Chapter number to start"),
    reset: bool = typer.Option(False, "--reset", "-r", help="Reset progress"),
):
    """Start learning a specific chapter (power user command)."""
    if reset:
        clear_progress(chapter)
        run_chapter(chapter, "concepts")  # Explicit fresh start
    else:
        # Resume from saved progress if available
        run_chapter(chapter)  # Let run_chapter determine section from active session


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
def reset(
    chapter: int = typer.Argument(None, help="Chapter number to reset (omit for all)"),
    all_chapters: bool = typer.Option(False, "--all", "-a", help="Reset all chapters"),
    yes: bool = typer.Option(False, "--yes", "-y", help="Skip confirmation prompt"),
):
    """Reset progress for a chapter or the entire course."""
    console = get_console()

    # Determine what to reset
    if all_chapters or chapter is None:
        # Reset everything
        if not yes:
            console.print("[warning]This will reset ALL course progress.[/warning]")
            confirm = read_prompt("Are you sure? (y/N): ").strip().lower()
            if confirm != "y":
                console.print("[info]Reset cancelled.[/info]")
                return

        clear_progress(None)
        console.print("[success]All course progress has been reset.[/success]")
    else:
        # Reset specific chapter
        if not yes:
            console.print(f"[warning]This will reset progress for chapter {chapter}.[/warning]")
            confirm = read_prompt("Are you sure? (y/N): ").strip().lower()
            if confirm != "y":
                console.print("[info]Reset cancelled.[/info]")
                return

        clear_progress(chapter)
        console.print(f"[success]Progress reset for chapter {chapter}.[/success]")


@app.command()
def doctor():
    """Check environment and diagnose K8s setup issues."""
    run_doctor()


@app.command()
def config(
    set_key: bool = typer.Option(False, "--set-key", help="Set Gemini API key"),
    clear_key: bool = typer.Option(False, "--clear-key", help="Clear Gemini API key"),
):
    """Manage kubepath configuration (Gemini API key)."""
    console = get_console()
    clear_screen()
    print_banner()

    if set_key:
        prompt_gemini_setup()
        return

    if clear_key:
        clear_gemini_api_key()
        console.print("[success]Gemini API key cleared.[/success]")
        return

    # Show current config status
    console.print("[info]Configuration Status[/info]\n")

    status = get_config_status()

    console.print(f"  [hint]Config file:[/hint] {escape(str(status['config_file']))}")
    console.print(f"  [hint]Config exists:[/hint] {'Yes' if status['config_exists'] else 'No'}")
    console.print()

    if status["gemini_configured"]:
        source = status["gemini_key_source"]
        if source == "config_file":
            source_display = "config file"
        else:
            source_display = f"environment variable ({source})"
        console.print(f"  [success]Gemini API:[/success] Configured (from {source_display})")
        console.print(f"  [hint]Model:[/hint] {status['gemini_model']}")
    else:
        console.print("  [warning]Gemini API:[/warning] Not configured")
        console.print()
        console.print("[hint]To enable AI debugging hints, run:[/hint]")
        console.print("  [success]kubepath config --set-key[/success]")

    console.print()
    read_prompt("Press Enter to continue...")


@app.command()
def scenarios(
    chapter: int = typer.Argument(..., help="Chapter number for scenarios"),
):
    """Jump directly to debugging scenarios (power user command)."""
    run_chapter(chapter, "scenarios")


if __name__ == "__main__":
    app()
