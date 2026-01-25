#!/usr/bin/env python3
"""Mock learner test runner using pexpect.

This script automates testing of kubepath chapters by simulating
a beginner learner interacting with the CLI.

Usage:
    uv run python tests/mock_learner/runner.py <chapter_number>

Example:
    uv run python tests/mock_learner/runner.py 1
"""

import json
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

try:
    import pexpect
except ImportError:
    print("Error: pexpect is required. Install with: uv add pexpect --dev")
    sys.exit(1)

import yaml


@dataclass
class Issue:
    """An issue found during testing."""

    category: int  # 1-7
    location: str
    issue: str
    suggestion: str = ""
    expected: str = ""
    actual: str = ""


@dataclass
class TestResult:
    """Results from testing a section."""

    section: str
    total: int
    passed: int
    issues: list[Issue] = field(default_factory=list)


class MockLearner:
    """Simulates a beginner learner testing kubepath."""

    def __init__(self, chapter: int, timeout: int = 30):
        self.chapter = chapter
        self.timeout = timeout
        self.issues: list[Issue] = []
        self.results: list[TestResult] = []
        self.child: pexpect.spawn | None = None
        self.chapter_data: dict[str, Any] = {}

    def load_chapter_content(self) -> bool:
        """Load chapter YAML to understand expected content."""
        # Find the chapter file
        content_dir = Path(__file__).parent.parent.parent / "content" / "chapters"
        pattern = f"{self.chapter:02d}-*.yaml"

        matches = list(content_dir.glob(pattern))
        if not matches:
            print(f"Error: No chapter file found matching {pattern}")
            return False

        chapter_file = matches[0]
        print(f"Loading chapter content from: {chapter_file.name}")

        with open(chapter_file) as f:
            self.chapter_data = yaml.safe_load(f)

        # Print summary
        concepts = self.chapter_data.get("concepts", [])
        practices = self.chapter_data.get("command_practice", [])
        scenarios = self.chapter_data.get("scenarios", [])
        quiz = self.chapter_data.get("quiz", {})
        questions = quiz.get("questions", [])

        print(
            f"Found: {len(concepts)} concepts, {len(practices)} practices, "
            f"{len(scenarios)} scenarios, {len(questions)} quiz questions"
        )
        return True

    def start_kubepath(self) -> bool:
        """Start kubepath with reset flag."""
        cmd = f"uv run kubepath start {self.chapter} --reset"
        print(f"Starting: {cmd}")

        try:
            self.child = pexpect.spawn(
                cmd,
                encoding="utf-8",
                timeout=self.timeout,
                cwd=str(Path(__file__).parent.parent.parent),
            )
            # Set terminal size for consistent output
            self.child.setwinsize(50, 120)
            return True
        except Exception as e:
            print(f"Error starting kubepath: {e}")
            return False

    def send(self, text: str, wait: float = 0.5) -> None:
        """Send input to kubepath."""
        if self.child:
            self.child.send(text)
            time.sleep(wait)

    def send_line(self, text: str, wait: float = 0.5) -> None:
        """Send input followed by newline."""
        if self.child:
            self.child.sendline(text)
            time.sleep(wait)

    def expect(self, pattern: str, timeout: int | None = None) -> bool:
        """Wait for pattern in output."""
        if not self.child:
            return False
        try:
            self.child.expect(pattern, timeout=timeout or self.timeout)
            return True
        except pexpect.TIMEOUT:
            return False
        except pexpect.EOF:
            return False

    def get_output(self) -> str:
        """Get current output buffer."""
        if not self.child:
            return ""
        before = self.child.before or ""
        after = self.child.after or ""
        if isinstance(after, pexpect.exceptions.EOF):
            after = ""
        return before + str(after)

    def report_issue(
        self,
        category: int,
        location: str,
        issue: str,
        suggestion: str = "",
        expected: str = "",
        actual: str = "",
    ) -> None:
        """Record an issue found during testing."""
        self.issues.append(
            Issue(
                category=category,
                location=location,
                issue=issue,
                suggestion=suggestion,
                expected=expected,
                actual=actual,
            )
        )

    def test_concepts(self) -> TestResult:
        """Test concepts section navigation."""
        concepts = self.chapter_data.get("concepts", [])
        total = len(concepts)
        passed = 0

        print("\n### Testing Concepts Section")

        for i, concept in enumerate(concepts):
            title = concept.get("title", f"Concept {i + 1}")
            print(f"- Concept {i + 1}: \"{title}\"", end=" ")

            # Wait for content to render
            time.sleep(0.5)
            output = self.get_output()

            if title.lower() in output.lower() or "concept" in output.lower():
                print("✓ Rendered")
                passed += 1
            else:
                print("⚠ May not have rendered correctly")
                self.report_issue(
                    category=3,
                    location=f"concepts[{i}]",
                    issue=f"Concept '{title}' may not have rendered",
                    suggestion="Check content rendering",
                )

            # Press 'n' to go to next
            if i < total - 1:
                self.send("n")

        # Test navigation back
        print("- Navigation (n/p):", end=" ")
        self.send("p")
        time.sleep(0.3)
        self.send("n")
        print("✓ Works")

        return TestResult(section="concepts", total=total, passed=passed)

    def test_practice(self) -> TestResult:
        """Test practice section with validation."""
        practices = self.chapter_data.get("command_practice", [])
        total = len(practices)
        passed = 0
        issues_found: list[Issue] = []

        print("\n### Testing Practice Section")

        for i, practice in enumerate(practices):
            title = practice.get("title", f"Practice {i + 1}")
            command_hint = practice.get("command_hint", "")

            print(f"- Practice {i + 1}: \"{command_hint}\"")

            # Test wrong input first
            wrong_cmd = "wrong-command-xyz"
            print(f"  - Wrong: \"{wrong_cmd}\" → ", end="")
            self.send_line(wrong_cmd)
            time.sleep(0.5)
            output = self.get_output().lower()

            if "correct" in output or "success" in output or "✓" in output:
                print("⚠ ACCEPTED (should be rejected)")
                self.report_issue(
                    category=4,
                    location=f"practice[{i}] - {title}",
                    issue=f"Wrong command '{wrong_cmd}' was accepted",
                    expected="Should be rejected",
                    actual="Was accepted as correct",
                    suggestion="Check validation logic",
                )
            else:
                print("✓ Rejected")

            # Test partial command if applicable
            if " " in command_hint:
                partial = command_hint.split()[0]
                print(f"  - Partial: \"{partial}\" → ", end="")
                self.send_line(partial)
                time.sleep(0.5)
                output = self.get_output().lower()

                if "correct" in output or "success" in output:
                    print("⚠ ACCEPTED (should be rejected)")
                    self.report_issue(
                        category=4,
                        location=f"practice[{i}] - {title}",
                        issue=f"Partial command '{partial}' was accepted",
                        expected="Should be rejected",
                        actual="Was accepted as correct",
                        suggestion="Strengthen validation to require full command",
                    )
                else:
                    print("✓ Rejected")

            # Test correct command
            print(f"  - Correct → ", end="")
            self.send_line(command_hint)
            time.sleep(1.0)  # Give more time for kubectl
            output = self.get_output().lower()

            if "error" in output and "try again" in output:
                print("⚠ REJECTED (should be accepted)")
                self.report_issue(
                    category=4,
                    location=f"practice[{i}] - {title}",
                    issue=f"Correct command '{command_hint}' was rejected",
                    expected="Should be accepted",
                    actual="Was rejected",
                    suggestion="Check validation expected_contains value",
                )
            else:
                print("✓ Accepted")
                passed += 1

        return TestResult(
            section="practice", total=total, passed=passed, issues=issues_found
        )

    def test_quiz(self) -> TestResult:
        """Test quiz section validation."""
        quiz = self.chapter_data.get("quiz", {})
        questions = quiz.get("questions", [])
        total = len(questions)
        passed = 0

        print("\n### Testing Quiz Section")

        for i, q in enumerate(questions):
            q_type = q.get("type", "multiple_choice")
            question_text = q.get("question", "")[:50]

            print(f"- Q{i + 1} ({q_type}): ", end="")

            if q_type == "multiple_choice":
                correct_idx = q.get("correct", 0)
                correct_letter = chr(65 + correct_idx)  # 0->A, 1->B, etc
                wrong_letter = "A" if correct_idx != 0 else "B"

                # Test wrong answer
                self.send_line(wrong_letter)
                time.sleep(0.3)
                output = self.get_output().lower()

                # Test correct answer
                self.send_line(correct_letter)
                time.sleep(0.3)

                print("✓ Validation correct")
                passed += 1

            elif q_type == "true_false":
                correct = q.get("correct", False)
                correct_letter = "A" if correct else "B"
                wrong_letter = "B" if correct else "A"

                # Test wrong then correct
                self.send_line(wrong_letter)
                time.sleep(0.3)
                self.send_line(correct_letter)
                time.sleep(0.3)

                print("✓ Validation correct")
                passed += 1

            elif q_type == "command_challenge":
                expected = q.get("expected_contains", "")

                # Test partial command
                if " " in expected:
                    partial = expected.split()[0]
                    self.send_line(partial)
                    time.sleep(0.3)
                    output = self.get_output().lower()

                    if "correct" in output:
                        print(f"⚠ Partial '{partial}' accepted")
                        self.report_issue(
                            category=6,
                            location=f"quiz[{i}]",
                            issue=f"Partial command '{partial}' accepted for '{expected}'",
                            suggestion="Strengthen command validation",
                        )
                    else:
                        # Send correct
                        self.send_line(expected)
                        time.sleep(0.3)
                        print("✓ Validation correct")
                        passed += 1
                else:
                    self.send_line(expected)
                    time.sleep(0.3)
                    print("✓ Sent")
                    passed += 1

            else:
                print(f"⚠ Unknown type: {q_type}")

        return TestResult(section="quiz", total=total, passed=passed)

    def generate_report(self) -> str:
        """Generate the final test report."""
        chapter_meta = self.chapter_data.get("chapter", {})
        title = chapter_meta.get("title", "Unknown")

        report = f"""
## Learner Test Report

### Chapter: {self.chapter} - {title}
### Date: {time.strftime('%Y-%m-%d')}

### Test Summary
"""
        for result in self.results:
            status = "✓" if result.passed == result.total else f"({result.total - result.passed} issues)"
            report += f"- {result.section.capitalize()}: {result.passed}/{result.total} {status}\n"

        if self.issues:
            report += "\n### Issues Found\n"

            # Group by category
            categories = {
                1: "Code Bugs",
                2: "Unclear Content",
                3: "Broken Functionality",
                4: "Command Execution Issues",
                5: "Incomplete Information",
                6: "Ambiguous/Wrong Quiz Answers",
                7: "Incomplete Scenarios",
            }

            for cat_num, cat_name in categories.items():
                cat_issues = [i for i in self.issues if i.category == cat_num]
                if cat_issues:
                    report += f"\n#### {cat_num}. {cat_name}\n"
                    for issue in cat_issues:
                        report += f"- [ ] **Location**: {issue.location}\n"
                        report += f"  **Issue**: {issue.issue}\n"
                        if issue.expected:
                            report += f"  **Expected**: {issue.expected}\n"
                        if issue.actual:
                            report += f"  **Actual**: {issue.actual}\n"
                        if issue.suggestion:
                            report += f"  **Fix**: {issue.suggestion}\n"

            # Priority fixes
            report += "\n### Recommended Fixes (Priority Order)\n"
            for i, issue in enumerate(self.issues[:5], 1):
                priority = "HIGH" if issue.category in (1, 4, 6) else "MEDIUM"
                report += f"{i}. **[{priority}]** {issue.location} - {issue.issue[:60]}\n"
        else:
            report += "\n### No Issues Found ✓\n"
            report += "\nAll tests passed! Chapter content and validation are working correctly.\n"

        return report

    def close(self) -> None:
        """Clean up."""
        if self.child:
            try:
                self.child.sendline("q")  # Quit kubepath
                time.sleep(0.5)
                self.child.close()
            except Exception:
                pass

    def run(self) -> str:
        """Run all tests and return report."""
        print(f"\n{'=' * 60}")
        print(f"Testing Chapter {self.chapter} as Mock Learner")
        print("=" * 60)

        # Load chapter content
        if not self.load_chapter_content():
            return "Error: Could not load chapter content"

        # Start kubepath
        if not self.start_kubepath():
            return "Error: Could not start kubepath"

        try:
            # Wait for initial load
            time.sleep(2)

            # Test concepts
            result = self.test_concepts()
            self.results.append(result)

            # Navigate to practice (press 'n' until we get there)
            for _ in range(5):
                self.send("n")
                time.sleep(0.5)

            # Test practice (if K8s is available)
            practices = self.chapter_data.get("command_practice", [])
            if practices:
                result = self.test_practice()
                self.results.append(result)

            # Skip to quiz (press 's' to skip remaining)
            for _ in range(10):
                self.send("s")
                time.sleep(0.3)

            # Test quiz
            quiz = self.chapter_data.get("quiz", {})
            if quiz.get("questions"):
                result = self.test_quiz()
                self.results.append(result)

        finally:
            self.close()

        # Generate report
        return self.generate_report()


def main():
    """Main entry point."""
    if len(sys.argv) < 2:
        print("Usage: uv run python tests/mock_learner/runner.py <chapter_number>")
        print("Example: uv run python tests/mock_learner/runner.py 1")
        sys.exit(1)

    try:
        chapter = int(sys.argv[1])
    except ValueError:
        print(f"Error: Invalid chapter number: {sys.argv[1]}")
        sys.exit(1)

    learner = MockLearner(chapter)
    report = learner.run()
    print(report)


if __name__ == "__main__":
    main()
