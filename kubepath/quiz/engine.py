"""Quiz engine for kubepath."""

from dataclasses import dataclass, field
import shlex
from typing import Any, Optional

from kubepath.utils.progress import (
    get_error_bank_questions,
    save_to_error_bank,
    record_review_success,
)


@dataclass
class QuizResult:
    """Result of checking an answer."""

    question_index: int
    correct: bool
    points_earned: int
    max_points: int
    user_answer: str
    explanation: str


class QuizEngine:
    """Engine for running interactive quizzes.

    Handles:
    - Question management with error bank mixing
    - Answer validation for 4 question types
    - AI hints (without revealing answers)
    - Score tracking
    - Progress persistence

    Example:
        engine = QuizEngine(chapter=1, quiz_data=quiz_data)
        engine.prepare_questions(error_bank_percent=20)

        while not engine.is_complete():
            question = engine.get_current_question()
            # Display question...
            result = engine.check_answer(user_input)
            if result.correct:
                engine.advance()
    """

    def __init__(
        self,
        chapter: int,
        quiz_data: dict[str, Any],
        gemini_client: Optional[Any] = None,
    ):
        """Initialize the quiz engine.

        Args:
            chapter: Chapter number for this quiz.
            quiz_data: Quiz dictionary from chapter YAML.
            gemini_client: Optional GeminiClient for AI hints.
        """
        self.chapter = chapter
        self.original_questions = quiz_data.get("questions", [])
        self.questions: list[dict[str, Any]] = []
        self.passing_score = quiz_data.get("passing_score", 70)
        self.gemini = gemini_client

        self.current_index = 0
        self.answers: dict[int, dict[str, Any]] = {}
        self.total_points = 0
        self.max_points = 0
        self.hints_used = 0
        self.ai_hint_penalty = 2
        self.hint_counts: dict[int, int] = {}
        self.hint_penalty_applied = 0

        # Track which questions came from error bank
        self._error_bank_indices: set[int] = set()
        self._missed_indices: set[int] = set()
        self._wrong_recorded_indices: set[int] = set()

    def prepare_questions(self, error_bank_percent: int = 20) -> None:
        """Prepare questions by mixing in error bank questions.

        Args:
            error_bank_percent: Percentage of questions to take from error bank.
        """
        # Start with original questions
        self.questions = list(self.original_questions)

        # Calculate how many error bank questions to include
        total = len(self.questions)
        error_count = max(1, int(total * error_bank_percent / 100)) if total > 0 and error_bank_percent > 0 else 0

        # Get error bank questions (excluding current chapter to avoid duplicates)
        error_questions = get_error_bank_questions(
            count=error_count,
            exclude_chapter=self.chapter,
        ) if error_count else []

        if error_questions:
            import random

            # Replace random questions with error bank questions
            indices_to_replace = random.sample(
                range(total),
                min(len(error_questions), total),
            )

            for i, idx in enumerate(indices_to_replace):
                if i < len(error_questions):
                    # Mark as from error bank
                    error_q = error_questions[i].copy()
                    error_q["_from_error_bank"] = True
                    self.questions[idx] = error_q
                    self._error_bank_indices.add(idx)

        # Calculate max points
        self.max_points = sum(q.get("points", 0) for q in self.questions)

    def get_current_question(self) -> Optional[dict[str, Any]]:
        """Get the current question.

        Returns:
            Current question dict, or None if quiz is complete.
        """
        if self.current_index >= len(self.questions):
            return None
        return self.questions[self.current_index]

    def check_answer(self, answer: str) -> QuizResult:
        """Check if the answer is correct.

        Does NOT advance to next question - call advance() after correct answer.

        Args:
            answer: User's answer (A/B/C/D, command, or text value).

        Returns:
            QuizResult with correctness, points, and explanation.
        """
        question = self.get_current_question()
        if not question:
            return QuizResult(
                question_index=self.current_index,
                correct=False,
                points_earned=0,
                max_points=0,
                user_answer=answer,
                explanation="No question available.",
            )

        q_type = question.get("type", "multiple_choice")
        points = question.get("points", 0)
        explanation = question.get("explanation", "")

        normalized = self.normalize_answer(question, answer)
        correct = self._validate_answer(question, answer)
        stored_answer = normalized if normalized is not None else answer

        if correct:
            first_try = self.current_index not in self._missed_indices
            hint_cost = min(points, self.hint_counts.get(self.current_index, 0) * self.ai_hint_penalty)
            eligible = first_try and self.current_index not in self.answers
            awarded = points - hint_cost if eligible else 0
            self.total_points += awarded
            if eligible:
                self.hint_penalty_applied += hint_cost

            self.answers[self.current_index] = {
                "answer": stored_answer,
                "correct": True,
                "points": awarded,
                "first_try_correct": first_try,
            }

            # A weak item clears only when recalled later from the due review mix.
            question_text = question.get("question", "")
            if first_try and question.get("_from_error_bank"):
                record_review_success(question_text)
        else:
            self._missed_indices.add(self.current_index)

        return QuizResult(
            question_index=self.current_index,
            correct=correct,
            points_earned=awarded if correct else 0,
            max_points=points,
            user_answer=answer,
            explanation=explanation if correct else (
                question.get("retry_hint") or question.get("hint") or self._retry_prompt(question, answer)
            ),
        )

    @staticmethod
    def _retry_prompt(question: dict[str, Any], answer: str) -> str:
        """Give a useful next step without showing the worked answer."""
        if question.get("type") == "multiple_choice":
            choice = answer.strip().upper()
            options = question.get("options", [])
            if len(choice) == 1 and "A" <= choice <= "D" and ord(choice) - ord("A") < len(options):
                return f"You chose '{options[ord(choice) - ord('A')]}'. Check that claim against the lesson, then compare the other choices."
        if question.get("type") == "fill_yaml":
            return "Read the surrounding YAML fields and choose the field or value that fits this exact location."
        if question.get("type") == "true_false":
            return "Look for a condition or counterexample in the lesson before deciding whether this statement holds."
        return "Check the command's verb, resource, and flags against the task."

    def normalize_answer(self, question: dict[str, Any], answer: str) -> Optional[str]:
        """Return a canonical answer string, or None when the input is malformed.

        Format errors must not be graded as wrong answers: doing so would corrupt
        recall scheduling and the error bank for a typo.
        """
        q_type = question.get("type", "multiple_choice")
        raw = (answer or "").strip()
        if not raw:
            return None

        if q_type == "multiple_choice":
            options = question.get("options", [])
            if not options:
                return None
            cleaned = raw.upper().rstrip(".)., ")
            if len(cleaned) == 1 and cleaned.isdigit():
                index = int(cleaned) - 1
                if 0 <= index < len(options):
                    return chr(ord("A") + index)
                return None
            if len(cleaned) == 1 and "A" <= cleaned <= "Z":
                index = ord(cleaned) - ord("A")
                if 0 <= index < len(options):
                    return cleaned
            return None

        if q_type == "true_false":
            cleaned = raw.upper().rstrip(".)., ")
            if cleaned in ("A", "TRUE", "T", "YES", "Y"):
                return "A"
            if cleaned in ("B", "FALSE", "F", "NO", "N"):
                return "B"
            return None

        if q_type == "fill_yaml":
            return raw

        if q_type == "command_challenge":
            try:
                tokens = shlex.split(raw)
            except ValueError:
                return None
            return raw if tokens else None

        return None

    def validate_answer_format(self, question: dict[str, Any], answer: str) -> Optional[str]:
        """Return a short user-facing message when the answer shape is invalid."""
        if self.normalize_answer(question, answer) is not None:
            return None
        q_type = question.get("type", "multiple_choice")
        if q_type == "multiple_choice":
            letters = [chr(ord("A") + index) for index in range(len(question.get("options", [])))]
            if len(letters) == 1:
                return "Enter A."
            if len(letters) == 2:
                choices = f"{letters[0]} or {letters[1]}"
            else:
                choices = f"{', '.join(letters[:-1])}, or {letters[-1]}"
            return f"Enter {choices}, or the option number."
        if q_type == "true_false":
            return "Enter A (True) or B (False)."
        if q_type == "fill_yaml":
            return "Enter a value."
        if q_type == "command_challenge":
            return "Enter a complete command."
        return "Enter a valid answer."

    def _validate_answer(self, question: dict[str, Any], answer: str) -> bool:
        """Validate answer based on question type."""
        q_type = question.get("type", "multiple_choice")
        answer = self.normalize_answer(question, answer)
        if answer is None:
            return False

        if q_type == "multiple_choice":
            return self._validate_multiple_choice(question, answer)
        elif q_type == "true_false":
            return self._validate_true_false(question, answer)
        elif q_type == "command_challenge":
            return self._validate_command_challenge(question, answer)
        elif q_type == "fill_yaml":
            return self._validate_fill_yaml(question, answer)

        return False

    def _validate_multiple_choice(self, question: dict[str, Any], answer: str) -> bool:
        """Validate an already-normalized multiple choice answer."""
        answer = answer.upper()
        options = question.get("options", [])
        if len(answer) != 1 or not ("A" <= answer <= "Z"):
            return False
        answer_index = ord(answer) - ord("A")
        if not 0 <= answer_index < len(options):
            return False
        return answer_index == question.get("correct", -1)

    def _validate_true_false(self, question: dict[str, Any], answer: str) -> bool:
        """Validate an already-normalized true/false answer."""
        answer = answer.upper().strip()
        if answer == "A":
            user_answer = True
        elif answer == "B":
            user_answer = False
        else:
            return False
        return user_answer == question.get("correct", False)

    def _validate_command_challenge(self, question: dict[str, Any], answer: str) -> bool:
        """Validate command challenge answer.

        Args:
            question: Question with 'expected_contains' and optional 'alternatives'.
            answer: User's command.

        Returns:
            True if answer contains expected text or matches an alternative.
        """
        try:
            answer_tokens = shlex.split(answer)
        except ValueError:
            return False
        if not answer_tokens:
            return False

        candidates = list(question.get("alternatives", []))
        expected = question.get("expected_contains", "")
        # Short fragments in older content are hints, not sufficient answers.
        if not candidates or len(shlex.split(expected)) >= 3:
            candidates.append(expected)

        for candidate in candidates:
            try:
                tokens = shlex.split(candidate)
            except ValueError:
                continue
            if not tokens or answer_tokens[:len(tokens)] != tokens:
                continue
            extra = answer_tokens[len(tokens):]
            if not extra:
                return True
            # Allow additional flags and their values, not another command.
            if any(token in {";", "&&", "||", "|", ">", "<"} for token in extra):
                continue
            if extra[0].startswith("-") and all(
                token.startswith("-") or (index > 0 and extra[index - 1].startswith("-"))
                for index, token in enumerate(extra)
            ):
                return True
        return False

    def _validate_fill_yaml(self, question: dict[str, Any], answer: str) -> bool:
        """Validate fill-in-the-blank YAML answer.

        Args:
            question: Question with 'expected' value.
            answer: User's answer.

        Returns:
            True if answer matches expected (case-insensitive).
        """
        expected = question.get("expected", "").strip().lower()
        return answer.strip().lower() == expected

    def skip_question(self) -> None:
        """Skip the current question.

        Awards 0 points and adds question to error bank.
        """
        question = self.get_current_question()
        if not question:
            return

        # Record as skipped
        self.answers[self.current_index] = {
            "answer": "skipped",
            "correct": False,
            "points": 0,
        }
        self._missed_indices.add(self.current_index)

        # Add to error bank (unless it came from error bank)
        if self.current_index not in self._error_bank_indices and self.current_index not in self._wrong_recorded_indices:
            save_to_error_bank(
                chapter=self.chapter,
                question_data=question,
                user_answer="skipped",
            )
            self._wrong_recorded_indices.add(self.current_index)

        # Move to next question
        self.current_index += 1

    def advance(self) -> None:
        """Advance to the next question."""
        self.current_index += 1

    def get_ai_hint(self, question: Optional[dict[str, Any]] = None) -> Optional[str]:
        """Get an AI-generated hint for the current question.

        A successful hint reduces points available on this question.

        Args:
            question: Optional question to get hint for (uses current if not provided).

        Returns:
            Hint text, or None if AI unavailable.
        """
        if not self.gemini:
            return None

        if question is None:
            question = self.get_current_question()

        if not question:
            return None

        # Build context for the AI
        q_type = question.get("type", "multiple_choice")
        q_text = question.get("question", "")

        context = f"Question type: {q_type}\nQuestion: {q_text}"

        if q_type == "multiple_choice":
            options = question.get("options", [])
            context += "\n\nOptions:"
            for i, opt in enumerate(options):
                context += f"\n  [{chr(65 + i)}] {opt}"

        elif q_type == "true_false":
            context += "\n\nOptions: [A] True  [B] False"

        elif q_type == "command_challenge":
            hint = question.get("hint", "")
            if hint:
                context += f"\n\nQuestion hint: {hint}"

        elif q_type == "fill_yaml":
            template = question.get("yaml_template", "")
            if template:
                context += f"\n\nYAML template:\n{template}"

        # Use the GeminiClient's answer_question method which handles
        # configuration and rate limits properly
        hint_text = self.gemini.answer_question(
            context_title="Quiz Question",
            context_content=context,
            learner_question=(
                "Give a concise 2-3 sentence hint that guides the learner without revealing the final answer. "
                "For command questions, show the command shape with placeholders, such as "
                "`kubectl get <resource> <name> -o <format>` or `cmd <arg> | tool <flag>`, "
                "and name the needed verb, resource, flag, or syntax pattern. Do not provide the complete final command. "
                "For YAML questions, describe the field shape without giving the final value. "
                "For multiple choice, point toward the relevant concept without naming the correct option."
            ),
            section_type="quiz",
        )

        if hint_text:
            # Charge this question when it is answered, so an early hint is not free.
            self.hint_counts[self.current_index] = self.hint_counts.get(self.current_index, 0) + 1
            self.hints_used += 1
            return hint_text[:400]

        return None

    def is_complete(self) -> bool:
        """Check if quiz is complete.

        Returns:
            True if all questions have been answered.
        """
        return self.current_index >= len(self.questions)

    def get_summary(self) -> dict[str, Any]:
        """Get quiz summary statistics.

        Returns:
            Dictionary with score, max_score, correct count, passed status, etc.
        """
        correct_count = sum(1 for a in self.answers.values() if a.get("correct", False))
        first_try_count = sum(
            1 for a in self.answers.values()
            if a.get("first_try_correct", a.get("correct", False))
        )
        percentage = int((self.total_points / self.max_points) * 100) if self.max_points > 0 else 0
        passed = percentage >= self.passing_score

        return {
            "score": self.total_points,
            "max_score": self.max_points,
            "correct": correct_count,
            "first_try_correct": first_try_count,
            "total": len(self.questions),
            "percentage": percentage,
            "passed": passed,
            "hints_used": self.hints_used,
            "hint_penalty_total": self.hint_penalty_applied,
            "error_bank_questions": len(self._error_bank_indices),
        }

    def restore_state(self, state: dict[str, Any]) -> None:
        """Restore quiz state from saved progress.

        Args:
            state: Saved state dictionary with current_index, answers, etc.
        """
        self.current_index = state.get("current_index", 0)
        self.answers = state.get("answers", {})
        self.total_points = state.get("total_points", 0)
        self.hints_used = state.get("hints_used", 0)
        self.hint_counts = {int(index): count for index, count in state.get("hint_counts", {}).items()}
        self.hint_penalty_applied = state.get("hint_penalty_applied", 0)
        if state.get("questions"):
            self.questions = state["questions"]
            self.max_points = sum(q.get("points", 0) for q in self.questions)
            self._error_bank_indices = set(state.get("error_bank_indices", []))
        self._missed_indices = set(state.get("missed_indices", []))
        self._wrong_recorded_indices = set(state.get("wrong_recorded_indices", []))
        self._missed_indices.update(
            index for index, item in self.answers.items()
            if not item.get("first_try_correct", item.get("correct", False))
        )

    def get_state_for_persistence(self) -> dict[str, Any]:
        """Get current state for saving to progress file.

        Returns:
            State dictionary suitable for JSON serialization.
        """
        return {
            "current_index": self.current_index,
            "answers": self.answers,
            "total_points": self.total_points,
            "hints_used": self.hints_used,
            "hint_counts": self.hint_counts,
            "hint_penalty_applied": self.hint_penalty_applied,
            "questions": self.questions,
            "error_bank_indices": sorted(self._error_bank_indices),
            "missed_indices": sorted(self._missed_indices),
            "wrong_recorded_indices": sorted(self._wrong_recorded_indices),
        }

    def record_wrong_answer(self, answer: str) -> None:
        """Record a wrong answer and add question to error bank.

        Called when user gets a question wrong (not when they retry successfully).

        Args:
            answer: The wrong answer the user gave.
        """
        question = self.get_current_question()
        if not question:
            return

        # Add to error bank (unless it came from error bank)
        if self.current_index not in self._error_bank_indices and self.current_index not in self._wrong_recorded_indices:
            save_to_error_bank(
                chapter=self.chapter,
                question_data=question,
                user_answer=answer,
            )
            self._wrong_recorded_indices.add(self.current_index)
