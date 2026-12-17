"""Optional chapter recall, independent of chapter completion and XP."""

from __future__ import annotations

import hashlib
from datetime import date, datetime, timedelta, timezone
from typing import Any

from rich.panel import Panel
from rich.table import Table

from kubepath.console import clear_screen, get_console
from kubepath.content.loader import get_available_chapters, load_chapter
from kubepath.content.renderer import (
    render_compact_breadcrumb,
    render_quiz_input_prompt,
    render_quiz_question,
)
from kubepath.quiz.engine import QuizEngine
from kubepath.utils.progress import _write_progress, load_progress, record_activity


INTERVALS = (1, 3, 7, 14, 30)


def offer_comeback() -> None:
    """Offer one optional recall session after a gap in learning activity."""
    progress = load_progress()
    streak = progress.get("gamification", {}).get("streak", {})
    last = streak.get("last_active_date")
    today = date.today()
    if not last or not _studied_chapters(progress) or progress.get("chapter_recall_offer_on") == today.isoformat():
        return
    try:
        gap = (today - date.fromisoformat(last)).days
    except ValueError:
        return
    if gap < 2:
        return
    progress["chapter_recall_offer_on"] = today.isoformat()
    _write_progress(progress)
    console = get_console()
    console.print("\n[info]Welcome back. A short refresher can help reconnect older chapters.[/info]")
    console.print("[hint]1: Three recall questions  2: Cumulative check  Enter: Continue[/hint]")
    try:
        from kubepath.cli import read_prompt
        choice = read_prompt("> ").strip()
    except (EOFError, KeyboardInterrupt):
        return
    if choice == "1":
        run_recall(limit=3)
    elif choice == "2":
        run_recall(exam=True)


def _questions(chapter: dict[str, Any]) -> list[dict[str, Any]]:
    """Only scheduled authored recall cards; quiz questions are not recycled."""
    authored = chapter.get("recall", {}).get("questions", [])
    supported = {"multiple_choice", "true_false", "fill_yaml", "command_challenge"}
    return [q for q in authored if q.get("type", "multiple_choice") in supported]


def _question_id(question: dict[str, Any]) -> str:
    if question.get("id"):
        return str(question["id"])
    identity = f"{question.get('type', 'multiple_choice')}:{question.get('question', '')}"
    return hashlib.sha256(identity.encode("utf-8")).hexdigest()[:16]


def _studied_chapters(progress: dict[str, Any]) -> list[int]:
    available = set(get_available_chapters())
    records = progress.get("chapters", {})
    studied = {int(key) for key, value in records.items()
               if key.isdigit() and isinstance(value, dict) and value and int(key) in available}
    active = progress.get("active_chapter")
    if isinstance(active, int) and active in available:
        studied.add(active)
    return sorted(studied)


def _takeaways(chapter: dict[str, Any]) -> list[str]:
    authored = chapter.get("recall", {}).get("takeaways") or chapter.get("chapter_summary")
    if authored:
        return list(dict.fromkeys(authored))
    return list(dict.fromkeys(
        point for concept in chapter.get("concepts", [])
        for point in concept.get("key_points", [])
    ))


def show_card(number: int) -> None:
    """Read a reference card; this deliberately leaves progress untouched."""
    chapter = load_chapter(number)
    console = get_console()
    title = chapter["chapter"]["title"]
    console.print(Panel(f"Chapter {number}: {title}", title="Recall reference", border_style="cyan", width=min(console.width, 100)))
    console.print("[bold]Essential ideas[/bold]")
    _print_points(console, _takeaways(chapter), "•")
    commands = chapter.get("recall", {}).get("commands", [])
    if not commands:
        commands = [item.get("command_hint", "").strip() for item in chapter.get("command_practice", [])]
        commands = [command for command in commands if command and "\n" not in command]
    if commands:
        console.print("\n[bold]Commands to recognize[/bold]")
        _print_points(console, dict.fromkeys(commands), "$")
    traps = chapter.get("recall", {}).get("traps", [])
    if traps:
        console.print("\n[bold]Common mistakes[/bold]")
        _print_points(console, traps, "•")


def _print_points(console: Any, points: Any, marker: str) -> None:
    grid = Table.grid(padding=(0, 1))
    grid.add_column(no_wrap=True)
    grid.add_column(ratio=1)
    for point in points:
        grid.add_row(marker, str(point))
    console.print(grid)


def due_items(chapter_number: int | None = None) -> list[tuple[int, dict[str, Any]]]:
    """Return answered items when due and unseen items from studied chapters."""
    progress = load_progress()
    numbers = [chapter_number] if chapter_number is not None else _studied_chapters(progress)
    today = date.today().isoformat()
    records = progress.get("chapter_recall", {})
    due = []
    for number in numbers:
        chapter = load_chapter(number)
        chapter_state = records.get(str(number), {})
        for question in _questions(chapter):
            state = chapter_state.get(_question_id(question), {})
            if state.get("next_due_on", "") <= today:
                due.append((number, question))
    due.sort(key=lambda item: (
        {"missed": 0, "assisted": 0, "correct": 1}.get(records.get(str(item[0]), {}).get(_question_id(item[1]), {}).get("last_result"), 2),
        records.get(str(item[0]), {}).get(_question_id(item[1]), {}).get("next_due_on", ""),
        -item[0],
    ))
    return due


def _short_session(items: list[tuple[int, dict[str, Any]]], limit: int) -> list[tuple[int, dict[str, Any]]]:
    """Take one item per chapter before adding a second from any chapter."""
    selected = []
    used_chapters = set()
    for item in items:
        if item[0] not in used_chapters:
            selected.append(item)
            used_chapters.add(item[0])
            if len(selected) >= limit:
                return selected
    for item in items:
        if item not in selected:
            selected.append(item)
            if len(selected) >= limit:
                break
    return selected


def _record(number: int, question: dict[str, Any], correct: bool, *, assisted: bool = False) -> None:
    progress = load_progress()
    state = progress.setdefault("chapter_recall", {}).setdefault(str(number), {}).setdefault(_question_id(question), {})
    previous = int(state.get("success_count", 0))
    successes = min(previous + 1, len(INTERVALS)) if correct and not assisted else 0
    delay = INTERVALS[successes - 1] if correct else 1
    now = datetime.now(timezone.utc)
    state.update({
        "last_attempt_at": now.isoformat(),
        "next_due_on": (date.today() + timedelta(days=delay)).isoformat(),
        "interval_days": delay,
        "success_count": successes,
        "lapse_count": int(state.get("lapse_count", 0)) + (not correct and not assisted),
        "last_result": "assisted" if assisted else "correct" if correct else "missed",
    })
    _write_progress(progress)
    record_activity()


def _run_items(items: list[tuple[int, dict[str, Any]]], *, exam: bool = False) -> None:
    console = get_console()
    if not items:
        console.print("[info]Nothing is due. Choose a chapter to review whenever you like.[/info]")
        return
    from kubepath.cli import read_prompt

    titles: dict[int, str] = {}
    for number, _ in items:
        if number not in titles:
            titles[number] = load_chapter(number)["chapter"].get("title", f"Chapter {number}")

    correct_count = 0
    missed: list[int] = []
    mode_label = "Checkpoint" if exam else "Recall"
    validator = QuizEngine(-1, {"questions": []})

    def render_question(number: int, question: dict[str, Any], index: int, note: str = "") -> None:
        clear_screen()
        render_compact_breadcrumb(
            number, titles.get(number, f"Chapter {number}"), mode_label, index, len(items), console,
        )
        render_quiz_question({**question, "points": 0}, index, len(items), console)
        console.print(
            "[dim]Answer from memory. Type 'q' to leave."
            + ("" if exam else " Type 'card' for the chapter reference.")
            + "[/dim]"
        )
        q_type = question.get("type", "multiple_choice")
        option_count = len(question.get("options", [])) if q_type == "multiple_choice" else 2
        render_quiz_input_prompt(q_type, console, option_count=option_count)
        if note:
            console.print(f"[hint]{note}[/hint]")

    for index, (number, question) in enumerate(items, 1):
        assisted = False
        note = ""
        render_question(number, question, index)
        while True:
            try:
                answer = read_prompt("> ").strip()
            except (EOFError, KeyboardInterrupt):
                return
            lowered = answer.lower()
            if lowered in {"q", "quit"}:
                return
            if not answer:
                # Empty Enter: cleanly redraw the current question only.
                render_question(number, question, index)
                continue
            if lowered == "card":
                if exam:
                    console.print("[hint]Finish or leave the check before opening the reference card.[/hint]")
                    continue
                assisted = True
                clear_screen()
                show_card(number)
                try:
                    read_prompt("\nPress Enter to return to the question...")
                except (EOFError, KeyboardInterrupt):
                    return
                render_question(number, question, index, "Reference card viewed — this item is marked assisted.")
                continue
            issue = validator.validate_answer_format(question, answer)
            if issue:
                console.print(f"[warning]{issue}[/warning]")
                continue
            break

        correct = validator._validate_answer(question, answer)
        # A correct multiple-choice guess in a checkpoint does not advance its schedule.
        if not exam or not correct or question.get("type") != "multiple_choice":
            _record(number, question, correct, assisted=assisted and correct)
        correct_count += bool(correct and not assisted)
        if not correct:
            missed.append(number)

        clear_screen()
        render_compact_breadcrumb(
            number, titles.get(number, f"Chapter {number}"), mode_label, index, len(items), console,
        )
        if correct and assisted:
            console.print("[hint]Correct with card; try again tomorrow[/hint]")
        elif correct:
            console.print("[success]Correct[/success]")
        else:
            console.print("[warning]Needs review[/warning]")
        explanation = question.get("explanation", "")
        if explanation:
            console.print(explanation, markup=False)
        if exam:
            console.print("[dim]Checkpoint results do not change the review schedule.[/dim]")
        prompt = "\nPress Enter for the next question..." if index < len(items) else "\nPress Enter to finish..."
        try:
            read_prompt(prompt)
        except (EOFError, KeyboardInterrupt):
            return

    if exam:
        record_activity()
    clear_screen()
    console.print(f"[info]{mode_label}: {correct_count}/{len(items)} correct without the card[/info]")
    if missed:
        console.print(f"[hint]Revisit: {', '.join(f'chapter {n}' for n in sorted(set(missed)))}. Use 'kubepath recall N --card'.[/hint]")


def run_recall(chapter_number: int | None = None, *, card: bool = False, exam: bool = False, limit: int = 8) -> None:
    if chapter_number is not None and chapter_number not in get_available_chapters():
        get_console().print(f"[warning]Chapter {chapter_number} is not available.[/warning]")
        return
    if card:
        if chapter_number is None:
            get_console().print("[hint]Choose a chapter: kubepath recall 20 --card[/hint]")
        else:
            show_card(chapter_number)
        return
    if chapter_number is not None and not _questions(load_chapter(chapter_number)):
        get_console().print(
            f"[info]Chapter {chapter_number} has no authored recall questions yet. "
            f"Use 'kubepath recall {chapter_number} --card' to read its reference card.[/info]"
        )
        return
    if exam:
        progress = load_progress()
        numbers = [chapter_number] if chapter_number is not None else _studied_chapters(progress)
        items = []
        for number in reversed(numbers):
            questions = _questions(load_chapter(number))
            if questions:
                due_ids = {_question_id(question) for _, question in due_items(number)}
                ordered = sorted(questions, key=lambda question: _question_id(question) not in due_ids)
                items.extend((number, question) for question in ordered[:5 if chapter_number is not None else 1])
            if len(items) >= limit:
                break
        if not items:
            get_console().print("[info]No authored recall questions are available for studied chapters yet.[/info]")
            return
        _run_items(items[:limit], exam=True)
    else:
        _run_items(_short_session(due_items(chapter_number), limit))
