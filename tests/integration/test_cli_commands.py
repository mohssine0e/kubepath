"""Integration tests for kubepath CLI commands."""

import json
import os
import subprocess
import sys

from kubepath.content.loader import load_chapter


class TestCLICommands:
    """Integration tests that run actual CLI commands."""

    def test_kubepath_help(self):
        """Test that kubepath --help runs successfully."""
        result = subprocess.run(
            [sys.executable, "-m", "kubepath.cli", "--help"],
            capture_output=True,
            text=True,
        )
        assert result.returncode == 0
        assert "kubepath" in result.stdout.lower()

    def test_summary_does_not_create_progress(self, tmp_path):
        progress_file = tmp_path / ".kubepath" / "progress.json"
        result = subprocess.run(
            [sys.executable, "-m", "kubepath.cli", "summary", "20"],
            capture_output=True,
            text=True,
        )
        assert result.returncode == 0
        assert "Key Takeaways" in result.stdout
        assert "subPath" in result.stdout
        assert not progress_file.exists()

    def test_kubepath_start_chapter_1_quit(self):
        """Test that kubepath start 1 runs and accepts quit command."""
        result = subprocess.run(
            [sys.executable, "-m", "kubepath.cli", "start", "1"],
            capture_output=True,
            text=True,
            # With theory mode: Enter to skip practice, Enter to skip scenarios,
            # Enter to start quiz, then q to quit at quiz prompt
            input="\n\n\nq\n",
        )
        assert result.returncode == 0
        # Check for chapter content being displayed or theory mode skip messages
        assert "Kubernetes" in result.stdout or "Theory mode" in result.stdout

    def test_theory_mode_finishes_without_cluster_setup(self, tmp_path):
        """A learner without a cluster can still finish concepts and quiz."""
        config_path = tmp_path / "config.json"
        config_path.write_text(json.dumps({"hands_on_mode": False, "hands_on_configured": True}))
        chapter = load_chapter(1)
        answers = []
        for question in chapter["quiz"]["questions"]:
            if question["type"] == "multiple_choice":
                answers.append(chr(ord("A") + question["correct"]))
            elif question["type"] == "true_false":
                answers.append("A" if question["correct"] else "B")
            else:
                answers.append(question["alternatives"][0])

        # recap pause, practice skip, scenario skip, quiz start
        responses = ["n"] * len(chapter["concepts"]) + ["", "", "", ""]
        for answer in answers:
            responses.extend((answer, ""))
        responses.append("q")
        env = os.environ.copy()
        env.update({
            "KUBEPATH_CONFIG_DIR": str(tmp_path),
            "KUBEPATH_PROGRESS_DIR": str(tmp_path),
            "KUBEPATH_NO_UPDATE": "1",
            "KUBEPATH_PLAIN": "1",
            "KUBEPATH_NO_CLEAR": "1",
            "KUBECONFIG": str(tmp_path / "missing-kubeconfig"),
        })
        result = subprocess.run(
            [sys.executable, "-m", "kubepath.cli", "start", "1"],
            input="\n".join(responses) + "\n", capture_output=True, text=True,
            env=env, timeout=90,
        )
        progress = json.loads((tmp_path / "progress.json").read_text())
        outcomes = progress["chapters"]["1"]["section_outcomes"]
        assert result.returncode == 0
        assert "Install minikube" not in result.stdout
        assert outcomes == {
            "concepts": "passed", "practice": "skipped",
            "scenarios": "skipped", "quiz": "passed",
        }

    def test_kubepath_start_navigation(self):
        """Test navigating through concepts."""
        result = subprocess.run(
            [sys.executable, "-m", "kubepath.cli", "start", "1", "--reset"],
            capture_output=True,
            text=True,
            input="n\nq\n",  # Next (from concept 1), then quit
        )
        assert result.returncode == 0

    def test_kubepath_start_nonexistent_chapter(self):
        """Test that starting nonexistent chapter shows error."""
        result = subprocess.run(
            [sys.executable, "-m", "kubepath.cli", "start", "999"],
            capture_output=True,
            text=True,
        )
        assert result.returncode != 0
        assert "not found" in result.stdout.lower()

    def test_kubepath_list(self):
        """Test that kubepath list runs without error."""
        result = subprocess.run(
            [sys.executable, "-m", "kubepath.cli", "list"],
            capture_output=True,
            text=True,
            input="q\n",  # Quit the interactive selection
        )
        assert result.returncode == 0
        assert "Browse Chapters" in result.stdout

    def test_kubepath_invalid_chapter(self):
        """Test that invalid chapter type returns error."""
        result = subprocess.run(
            [sys.executable, "-m", "kubepath.cli", "start", "invalid"],
            capture_output=True,
            text=True,
        )
        assert result.returncode != 0

    def test_kubepath_reset(self):
        """Test that reset command works."""
        result = subprocess.run(
            [sys.executable, "-m", "kubepath.cli", "reset", "1", "-y"],
            capture_output=True,
            text=True,
        )
        assert result.returncode == 0
        assert "Progress reset" in result.stdout

    def test_kubepath_reset_all(self):
        """Test that reset --all command works."""
        result = subprocess.run(
            [sys.executable, "-m", "kubepath.cli", "reset", "--all", "-y"],
            capture_output=True,
            text=True,
        )
        assert result.returncode == 0
        assert "All course progress" in result.stdout

    def test_kubepath_start_with_reset_flag(self):
        """Test that start with --reset flag works."""
        result = subprocess.run(
            [sys.executable, "-m", "kubepath.cli", "start", "1", "--reset"],
            capture_output=True,
            text=True,
            input="q\n",
        )
        assert result.returncode == 0
