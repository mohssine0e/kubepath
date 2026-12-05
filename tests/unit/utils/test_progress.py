"""Unit tests for progress tracking."""

import json
import pytest
from pathlib import Path
from unittest.mock import patch, MagicMock

from kubepath.utils.progress import (
    ProgressCorruptionError,
    load_progress,
    save_progress,
    get_current_concept,
    clear_progress,
    get_progress_dir,
    get_progress_file,
    record_quiz_attempt,
    record_section_points,
    get_chapter_mastery,
    mark_section_completed,
    save_to_error_bank,
    get_due_review_count,
    record_review_success,
    get_error_bank_questions,
    list_progress_backups,
    recover_progress,
    save_scenario_state,
    load_scenario_state,
    resolve_scenario_state,
)


class TestGetProgressDir:
    """Tests for get_progress_dir function."""

    def test_returns_path_in_home(self):
        """Test that tests use their isolated progress directory."""
        result = get_progress_dir()
        assert result.name == ".kubepath"
        assert result.parent != Path.home()


class TestLoadProgress:
    """Tests for load_progress function."""

    def test_returns_empty_when_no_file(self, tmp_path):
        """Test that missing file returns empty progress."""
        with patch("kubepath.utils.progress.get_progress_file", return_value=tmp_path / "nonexistent.json"):
            result = load_progress()
            assert result == {"chapters": {}}

    def test_loads_existing_progress(self, tmp_path):
        """Test loading existing progress file."""
        progress_file = tmp_path / "progress.json"
        progress_file.write_text('{"chapters": {"1": {"current_concept": 2}}}')

        with patch("kubepath.utils.progress.get_progress_file", return_value=progress_file):
            result = load_progress()
            assert result["chapters"]["1"]["current_concept"] == 2

    def test_handles_corrupted_json(self, tmp_path):
        """A damaged progress file must never look like a new learner."""
        progress_file = tmp_path / "progress.json"
        progress_file.write_text("not valid json {{{")

        with patch("kubepath.utils.progress.get_progress_file", return_value=progress_file):
            with pytest.raises(ProgressCorruptionError, match="has not been changed"):
                load_progress()
        assert progress_file.read_text() == "not valid json {{{"

    def test_save_refuses_to_overwrite_corrupted_json(self, tmp_path):
        progress_dir = tmp_path / ".kubepath"
        progress_dir.mkdir()
        progress_file = progress_dir / "progress.json"
        progress_file.write_text("broken")
        with patch("kubepath.utils.progress.get_progress_dir", return_value=progress_dir):
            with patch("kubepath.utils.progress.get_progress_file", return_value=progress_file):
                with pytest.raises(ProgressCorruptionError):
                    save_progress(20, 2)
        assert progress_file.read_text() == "broken"


def test_rotating_backups_and_recovery_preserve_newer_save(tmp_path, monkeypatch):
    monkeypatch.setenv("KUBEPATH_PROGRESS_DIR", str(tmp_path))
    save_progress(20, 1)
    save_progress(20, 2)
    backup = list_progress_backups()[0]
    assert json.loads(backup.read_text())["chapters"]["20"]["current_concept"] == 1
    with pytest.raises(ValueError, match="valid save"):
        recover_progress(backup.name)
    assert load_progress()["chapters"]["20"]["current_concept"] == 2
    get_progress_file().write_text("damaged JSON")
    damaged = recover_progress(backup.name)
    assert damaged is not None and damaged.read_text() == "damaged JSON"
    assert load_progress()["chapters"]["20"]["current_concept"] == 1
    for index in range(12):
        save_progress(20, index)
    assert len(list_progress_backups()) == 10


def test_full_reset_keeps_a_recovery_snapshot(tmp_path, monkeypatch):
    monkeypatch.setenv("KUBEPATH_PROGRESS_DIR", str(tmp_path))
    save_progress(20, 7)
    clear_progress()
    assert not get_progress_file().exists()
    backup = list_progress_backups()[0]
    assert json.loads(backup.read_text())["chapters"]["20"]["current_concept"] == 7
    recover_progress(backup.name)
    assert get_current_concept(20) == 7


def test_scenario_checkpoint_uses_ids_after_reordering(tmp_path, monkeypatch):
    monkeypatch.setenv("KUBEPATH_PROGRESS_DIR", str(tmp_path))
    save_scenario_state(8, 1, {0}, 15, scenario_ids=["first", "second"])
    saved = load_scenario_state(8)
    assert saved["completed_ids"] == ["first"]
    current, completed, points, _ = resolve_scenario_state(saved, ["second", "first", "new"])
    assert (current, completed, points) == (0, {1}, 15)
    legacy = {"current_index": 1, "completed": [0], "total_points": 15}
    assert resolve_scenario_state(legacy, ["first", "second"])[:3] == (1, {0}, 15)


def test_new_scenario_before_saved_cursor_is_not_missed(tmp_path, monkeypatch):
    monkeypatch.setenv("KUBEPATH_PROGRESS_DIR", str(tmp_path))
    save_scenario_state(8, 2, {0}, 15, scenario_ids=["first", "skipped", "current"])
    saved = load_scenario_state(8)
    assert saved["scenario_ids"] == ["first", "skipped", "current"]
    assert resolve_scenario_state(saved, ["first", "new", "skipped", "current"])[:3] == (1, {0}, 15)
    # Skipped items already in the catalog remain behind the cursor.
    assert resolve_scenario_state(saved, ["first", "skipped", "current"])[:3] == (2, {0}, 15)


class TestSaveProgress:
    """Tests for save_progress function."""

    def test_creates_directory_and_file(self, tmp_path):
        """Test that save creates directory and file."""
        progress_dir = tmp_path / ".kubepath"
        progress_file = progress_dir / "progress.json"

        with patch("kubepath.utils.progress.get_progress_dir", return_value=progress_dir):
            with patch("kubepath.utils.progress.get_progress_file", return_value=progress_file):
                save_progress(1, 3)

                assert progress_dir.exists()
                assert progress_file.exists()

                data = json.loads(progress_file.read_text())
                assert data["chapters"]["1"]["current_concept"] == 3

    def test_updates_existing_progress(self, tmp_path):
        """Test that save updates existing chapter progress."""
        progress_dir = tmp_path / ".kubepath"
        progress_dir.mkdir()
        progress_file = progress_dir / "progress.json"
        progress_file.write_text('{"chapters": {"1": {"current_concept": 0}}}')

        with patch("kubepath.utils.progress.get_progress_dir", return_value=progress_dir):
            with patch("kubepath.utils.progress.get_progress_file", return_value=progress_file):
                save_progress(1, 5)

                data = json.loads(progress_file.read_text())
                assert data["chapters"]["1"]["current_concept"] == 5

    def test_preserves_other_chapters(self, tmp_path):
        """Test that saving one chapter preserves others."""
        progress_dir = tmp_path / ".kubepath"
        progress_dir.mkdir()
        progress_file = progress_dir / "progress.json"
        progress_file.write_text('{"chapters": {"1": {"current_concept": 2}}}')

        with patch("kubepath.utils.progress.get_progress_dir", return_value=progress_dir):
            with patch("kubepath.utils.progress.get_progress_file", return_value=progress_file):
                save_progress(2, 1)

                data = json.loads(progress_file.read_text())
                assert data["chapters"]["1"]["current_concept"] == 2
                assert data["chapters"]["2"]["current_concept"] == 1

    def test_interrupted_replace_preserves_existing_file(self, tmp_path):
        progress_dir = tmp_path / ".kubepath"
        progress_dir.mkdir()
        progress_file = progress_dir / "progress.json"
        original = '{"chapters": {"20": {"section": "scenarios"}}}'
        progress_file.write_text(original)
        with patch("kubepath.utils.progress.get_progress_dir", return_value=progress_dir):
            with patch("kubepath.utils.progress.get_progress_file", return_value=progress_file):
                with patch("kubepath.utils.progress.os.replace", side_effect=OSError("interrupted")):
                    with pytest.raises(OSError, match="interrupted"):
                        save_progress(20, 2)
        assert progress_file.read_text() == original
        assert progress_file.read_text() == original
        assert not list((progress_dir / "backups").glob("*.tmp"))

    def test_quiz_xp_only_counts_new_passed_score(self, tmp_path):
        progress_file = tmp_path / "progress.json"
        with patch("kubepath.utils.progress.get_progress_file", return_value=progress_file):
            assert record_quiz_attempt(20, 30, False) == 0
            assert record_quiz_attempt(20, 40, True) == 40
            assert record_quiz_attempt(20, 35, True) == 0
            assert record_quiz_attempt(20, 45, True) == 5
            data = json.loads(progress_file.read_text())
            assert data["chapters"]["20"]["quiz_attempts"] == 4
            assert data["chapters"]["20"]["quiz_best_score"] == 45

    def test_skipped_stage_advances_without_mastery(self, tmp_path):
        progress_file = tmp_path / "progress.json"
        with patch("kubepath.utils.progress.get_progress_file", return_value=progress_file):
            for section in ("concepts", "practice", "scenarios", "quiz"):
                mark_section_completed(20, section, outcome="skipped" if section == "practice" else "passed")
            assert not get_chapter_mastery(20)
            data = json.loads(progress_file.read_text())
            assert data["chapters"]["20"]["section"] == "completed"
            assert data["chapters"]["20"]["section_outcomes"]["practice"] == "skipped"

    def test_replaying_scenario_only_awards_improved_score(self, tmp_path):
        progress_file = tmp_path / "progress.json"
        with patch("kubepath.utils.progress.get_progress_file", return_value=progress_file):
            assert record_section_points(20, "scenarios", 25) == 25
            assert record_section_points(20, "scenarios", 25) == 0
            assert record_section_points(20, "scenarios", 40) == 15

    def test_wrong_question_requires_later_review(self, tmp_path):
        progress_file = tmp_path / "progress.json"
        question = {"type": "true_false", "question": "Pods update env vars automatically?", "correct": False, "points": 5}
        with patch("kubepath.utils.progress.get_progress_file", return_value=progress_file):
            save_to_error_bank(20, question, "true")
            assert get_due_review_count() == 0
            assert get_error_bank_questions(1) == []
            assert not record_review_success(question["question"])
            data = json.loads(progress_file.read_text())
            data["error_bank"][0]["next_review"] = "2000-01-01"
            progress_file.write_text(json.dumps(data))
            assert get_due_review_count() == 1
            assert get_error_bank_questions(1)[0]["_source_chapter"] == 20
            assert record_review_success(question["question"])
            assert get_due_review_count() == 0
            assert len(json.loads(progress_file.read_text())["review_history"]) == 1


class TestGetCurrentConcept:
    """Tests for get_current_concept function."""

    def test_returns_zero_when_no_progress(self, tmp_path):
        """Test that missing progress returns 0."""
        with patch("kubepath.utils.progress.get_progress_file", return_value=tmp_path / "nonexistent.json"):
            result = get_current_concept(1)
            assert result == 0

    def test_returns_saved_index(self, tmp_path):
        """Test that saved index is returned."""
        progress_file = tmp_path / "progress.json"
        progress_file.write_text('{"chapters": {"1": {"current_concept": 3}}}')

        with patch("kubepath.utils.progress.get_progress_file", return_value=progress_file):
            result = get_current_concept(1)
            assert result == 3

    def test_returns_zero_for_unknown_chapter(self, tmp_path):
        """Test that unknown chapter returns 0."""
        progress_file = tmp_path / "progress.json"
        progress_file.write_text('{"chapters": {"1": {"current_concept": 3}}}')

        with patch("kubepath.utils.progress.get_progress_file", return_value=progress_file):
            result = get_current_concept(99)
            assert result == 0


class TestClearProgress:
    """Tests for clear_progress function."""

    def test_clear_specific_chapter(self, tmp_path):
        """Test clearing a specific chapter."""
        progress_dir = tmp_path / ".kubepath"
        progress_dir.mkdir()
        progress_file = progress_dir / "progress.json"
        progress_file.write_text('{"chapters": {"1": {"current_concept": 2}, "2": {"current_concept": 1}}}')

        with patch("kubepath.utils.progress.get_progress_dir", return_value=progress_dir):
            with patch("kubepath.utils.progress.get_progress_file", return_value=progress_file):
                clear_progress(1)

                data = json.loads(progress_file.read_text())
                assert "1" not in data["chapters"]
                assert data["chapters"]["2"]["current_concept"] == 1

    def test_clear_all_progress(self, tmp_path):
        """Test clearing all progress."""
        progress_dir = tmp_path / ".kubepath"
        progress_dir.mkdir()
        progress_file = progress_dir / "progress.json"
        progress_file.write_text('{"chapters": {"1": {"current_concept": 2}}}')

        with patch("kubepath.utils.progress.get_progress_file", return_value=progress_file):
            clear_progress(None)
            assert not progress_file.exists()

    def test_clear_nonexistent_file_no_error(self, tmp_path):
        """Test that clearing nonexistent file doesn't raise."""
        with patch("kubepath.utils.progress.get_progress_file", return_value=tmp_path / "nonexistent.json"):
            # Should not raise
            clear_progress(1)
            clear_progress(None)
