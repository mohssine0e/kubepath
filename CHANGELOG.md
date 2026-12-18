# Changelog

## 0.2.19 — 2026-12-18

- State exact required resource names in command-practice instructions and command quiz prompts, so learners are not rejected for choosing another valid-looking name.
- Add a content lint check to enforce that named resources required by a practice command appear in the task text.

## 0.2.18 — 2026-12-18

- Add chapter difficulty labels (beginner, intermediate, advanced) with validation and display alongside priority tags.
- Correct prerequisite mappings for later chapters and add bridge notes where volumes, ServiceAccounts, or storage are previewed before their dedicated lessons.

## 0.2.17 — 2026-12-18

- Add chapter and concept priority tags (`essential`, `important`, `optional`) with validation and display in headers, concept panels, summaries, and chapter browsing.
- Rewrite Chapter 23 (ServiceAccounts) with a clearer progression from resource limits to pod identity, concrete examples, common mistakes, and updated recall/questions.

## 0.2.16 — 2026-12-18

- Complete chapter metadata across all 38 chapters: objectives, prerequisites, practice hints, quiz hints/retry hints, scenario debriefs, and authored recall/explain prompts.
- Strengthened content quality checks to enforce metadata, hints, debriefs, recall, and explain prompts.
- Added `kubepath next`, `kubepath explain N`, and `kubepath search TERM` commands and rendered chapter prerequisites.

## 0.2.15 — 2026-12-17

- Pressing Enter with no input redraws the current screen in concepts, practice, scenarios, menu, browse, and standalone challenges, so terminal resize/layout changes can be refreshed on demand.

## 0.2.14 — 2026-12-17

- Restore the main menu `[c]` Continue option for the next unfinished chapter even when no active session is stored.

## 0.2.13 — 2026-12-17

- Start the next chapter when pressing Enter after chapter completion instead of returning to the menu and dropping the active session.
- Keep the next chapter available as the menu's continue option when returning to the menu or quitting from the completion screen.

## 0.2.12 — 2026-12-17

- Detect saved quiz attempts created from older course questions and start a fresh attempt instead of restoring stale questions and hints.

## 0.2.11 — 2026-12-17

- Add command-format guidance to command quiz hints (placeholders, flags, jsonpath/base64 patterns) without revealing the full answer.
- Update AI hint prompts to explain command shapes and syntax patterns while withholding the final answer.

## 0.2.10 — 2026-12-17

- Escape remaining dynamic terminal messages, titles, paths, and hints so bracketed content never breaks Rich rendering.
- Handle empty/non-string command output safely and guard EOF/interrupt on scenario setup prompts.

## 0.2.9 — 2026-12-17

- Fix the missing Rich `escape`/`Text` imports so failed commands and bracketed error output report normally instead of raising `NameError`.
- Verified wrong commands such as `kubectl apply /tmp/pod` return the error panel and keep the scenario prompt active.

## 0.2.8 — 2026-12-17

- Render command output, hints, explanations, and dynamic messages without Rich markup parsing so paths such as `[/tmp/pod]` and YAML bracket syntax no longer crash the CLI.
- Add regression tests for bracketed command output and hints.

## 0.2.7 — 2026-12-17

- Validate quiz and recall answer formats before grading; malformed input no longer enters the error bank or changes recall scheduling.
- Clear the screen between recall questions and results; empty Enter redraws the current question cleanly.
- Streamline scenarios: single task render, compact legend, full-task `clear`/`task`, tail-preserving output, and stale-resource cleanup on fresh starts.
- Always restart uncompleted scenarios fresh instead of restoring partial hints or command history.
- Pause after chapter recaps and section transitions; improve main menu labels, next-chapter start, and completed-chapter actions in Browse.
- Author recall cards for Chapters 1–5 and 16–19, plus scenario debriefs for Chapters 1–5 and 16–18.
- Add a recall hub with chapter chooser, reference cards, checkpoint exams, and self-rated explain mode.
- Isolate lab work in a dedicated `kubepath` Kubernetes namespace and restore the previous namespace on exit.
- Fix the Chapter 22 OOMKilled starter and auto-preload kind scenario images with local image aliases.
- Normalize emoji-heavy output and remove dead renderer helpers.

## 0.2.6 — 2026-12-14

- Enhance practice command handling with YAML editing and validation.
- Improve command validation and practice guidance in the Chapter 22 resource
  requests and limits lesson.

## 0.2.5 — 2026-12-05

- Keep command history and cursor editing active when a launcher redirects standard
  input but output still has a terminal. Use the controlling terminal when needed.
- Add a regression test for arrow keys with redirected standard input.

## 0.2.4 — 2026-12-05

- Show skipped scenario counts in the chapter browser. Enter `r <chapter>` to
  choose and retry one, then return to the browser without advancing the lesson.
- Track skipped scenario IDs independently of checkpoints and recover skips from
  older checkpoints when possible. A successful retry clears the skip and can
  update scenario mastery without awarding XP.
- Offer a manual replay list for older chapters whose skip details were cleared.

## 0.2.3 — 2026-12-05

- Ask before skipping a scenario, reducing accidental advances.
- Include the scenario catalog in checkpoints so newly inserted exercises before
  a saved cursor are visited when learning resumes.
- Label progress bars as route position; skipped sections still do not count as
  mastery.

## 0.2.2 — 2026-12-03

- Use terminal-aware input for menu, lesson, quiz, and pause prompts so arrow
  keys are consumed instead of appearing as escape text.
- Keep command previews, command history, and cursor editing in practice and
  scenario prompts.

## 0.2.1 — 2026-12-03

- Keep arrow-key editing active when standard output is redirected but the
  command input still comes from a terminal.
- Add `kubepath --version` so an installed copy can be identified easily.
- Verified the installed Python 3.14 wheel with redirected output and all 670
  automated tests before release.

## 0.2.0 — 2026-12-02

First independently maintained Kubepath release by mohssine0e, based on the
original [Kubepath](https://github.com/nithin-nk/kubepath) by Nithin K Anil.

- Added three-point chapter takeaways, transfer questions, next-day review,
  mastery status, and optional module review circuits.
- Repaired quiz scoring, retries, progress recovery, scenario cleanup, and
  command-practice grading while preserving existing learner saves.
- Verified all 76 scenarios and all 113 practice items on disposable Kind
  clusters; all 668 automated tests passed before release.
- Updated project links and installation instructions for this repository.
- Added editable terminal command input: arrow keys recall displayed and
  suggested commands, browse recent input, and move the cursor before running.

The release wheel installs directly from the GitHub release page. The package
name remains `kubepath` for CLI and save compatibility; `pip install kubepath`
from a package index does not identify this GitHub release.
