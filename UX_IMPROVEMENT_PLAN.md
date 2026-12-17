# Kubepath UX/UI Improvement Plan

Status: analysis of current source (`0.2.6` working tree, based on `f0cabc8`). This plan focuses on terminal interaction quality, screen flow, input handling, and removing noisy/duplicated UI. It does not propose changing the learning model (concepts → practice → scenarios → quiz, plus recall/review).

---

## 1. What Kubepath is (and what the UI must protect)

Kubepath is an interactive terminal course for Kubernetes with 38 chapters. Each chapter has:

- **Concepts** — read-only theory screens.
- **Command practice** — run real `kubectl` commands against a cluster.
- **Scenarios** — debug broken cluster resources with progressive hints.
- **Quiz** — multiple choice, true/false, command, and YAML-fill questions.
- **Recall / review** (optional) — spaced retrieval of chapter questions and missed quiz items.
- **Gamification** — points, levels, streaks (currently part of the main menu).

The UI should behave like a terminal study tool: one clear task per screen, deterministic input, no accidental re-renders, and no repeated boilerplate. The current implementation often treats every loop iteration as a full screen redraw and grades any non-empty input as an answer. That is the root cause of most problems below.

---

## 2. Highest-priority problems

### 2.1 Recall question loop is broken as an interaction

Files: `kubepath/content/recall.py:176-222` (`_run_items`), `kubepath/quiz/engine.py:206-326`.

Current behavior:

1. The question is printed, then the prompt, then the answer feedback, then the next question is appended on the same screen. **The screen never clears between questions** (`_run_items` has no `clear_screen()` call).
2. Pressing Enter with no answer hits `if not answer: continue` (`recall.py:203-205`). It silently re-prompts the same `>` line; if the user expects Enter to advance, the screen looks frozen.
3. Typing `card` prints the entire reference card above the active question and then returns to the same prompt without redrawing or pausing.
4. There is **no answer-format prompt**. Multiple-choice questions print options `A.`–`D.` in the card, but the only instruction is “Answer from memory. Type 'q' to leave…”. True/false and fill-YAML have the same problem. `render_quiz_input_prompt` already exists (`renderer.py:990-1013`) but is unused.
5. **Malformed input is graded wrong and reschedules the item.** Every non-empty string goes to `_validate_answer`, then `_record(...)` (`recall.py:206-210`). Typing `1`, `b.`, `B)`, an out-of-range letter on a 2-option question, or an accidental command records a missed/lapsed item. This corrupts the spaced-repetition state.
6. `_validate_multiple_choice` (`quiz/engine.py:230-248`) only accepts `A`–`D`, while recall schema allows 2–4 options. A 2-option question still accepts `C`/`D` as valid letters and marks them wrong.
7. There is no distinct result screen: after answering, the user sees `Correct`/`Needs review` plus explanation and then immediately the next question. The user asked for: answer → clear screen → show feedback/next question cleanly.
8. `recall` starts without clearing the menu/previous command output; the header is a plain line (`Recall 1/8 · Chapter 20`), not the compact breadcrumb used elsewhere.
9. `--exam` silently skips scheduling for a correct multiple-choice answer but still shows ordinary “Correct” feedback and summary wording. The difference should be stated.

**Target flow**

```text
[Question screen]
  Kubepath › Recall · Chapter 20 › 1/8
  Question panel with options
  Input prompt appropriate for type (A-D / True or False / command / value)
  Footer: A-D answer · card reference · ? AI hint (none) · s skip · q quit

[after answer]
  clear_screen()
  Result screen:
    ✓ Correct / ✗ Not yet
    explanation
    next due summary (optional, one line)
  Press Enter for next question / q to finish

  clear_screen()
  next question
```

Required changes:

- Add `clear_screen()` at the start of each question and before the result screen; the result screen is the only place feedback and explanation appear.
- Empty Enter must not be a hidden loop. Re-prompt with one inline line (`Enter A, B, C, or D.`) and **do not clear or record**.
- Add a shared answer-format validator in `QuizEngine` (or a helper module), e.g. `validate_answer_format(question, answer) -> str | None` returning a user-facing error. Use it in both recall and quiz before grading.
- Normalize accepted answers:
  - multiple choice: `A`–`D` matching the actual option count; also accept `1`–`4` and `a)`/`A.`? At minimum trim, uppercase, strip trailing punctuation, and check range. Never accept an option index beyond `len(options)-1`.
  - true/false: accept `A`/`B`, `true`/`false`, `t`/`f`; reject anything else.
  - fill YAML: trim and compare case-insensitively (existing behavior is fine, but reject empty input before grading).
  - command: empty is invalid; do not record malformed shell quoting as a miss.
- `card` view: open a separate cleared screen with the card, mark the item as assisted, and return to a redrawn question after Enter. Do not append card text above the question.
- Use `render_compact_breadcrumb` for recall/exam and a one-line status (`Question 2/8 · correct without card: 1 · missed: 1` if useful).
- Make the exam/recall distinction explicit: exam shows “Checkpoint — does not change review schedule” and does not claim to update due dates.
- Add recall content coverage handling (see Section 6): only authored recall questions should be scheduled; fallback to quiz questions should be opt-in or clearly marked, and should not double-count the same question in both quiz and recall banks.

### 2.2 Quiz input loop re-renders the same question and accepts invalid input

File: `kubepath/cli.py:1487-1731`; renderer `kubepath/content/renderer.py:907-1112`.

Current behavior:

1. Pressing Enter on the answer prompt hits `if not answer: continue` (`cli.py:1635-1636`). Because the loop restarts at `clear_screen()` and `render_quiz_question`, Enter clears the screen and **re-renders the same question**. This matches the user’s “if clicked enter just rerender the current question” report.
2. `render_quiz_navigation_help` always prints “Press Enter to continue, or 'q' to quit” (`renderer.py:1111`), even while the quiz is waiting for an answer. It does not tell the user about `?`, `s`, or answer format, and “Enter” is wrong during question entry.
3. The prompt says `Enter your answer (A, B, C, D)` for **true/false** questions (`cli.py:1573-1574`), even though only A/B are valid. `render_quiz_input_prompt` has the correct wording but is unused.
4. Any non-empty wrong input (typo, `E`, arbitrary text) is graded wrong, marks the question missed, and adds it to the error bank (`cli.py:1639-1664`). Format errors should not count as an answer attempt.
5. After a wrong answer, pressing Enter clears the screen and re-renders the question without the retry hint, so the hint disappears from the working screen. Keep a compact retry hint in state and show it under the re-rendered question, or show result and allow retry without a full clear.
6. On resume, `interactive_quiz` prints “Resuming quiz…” and `pause()` prints “Press Enter to continue…” as a second line; combine into one prompt.
7. `render_quiz_result` / explanation wording uses emoji and mixed styles (`📖`, `🤖`), and the quiz header/status lines are scattered across three unscreen-cleared lines. Consolidate into one header.

Required changes:

- Remove the unconditional `clear_screen()` on empty input. Handle empty Enter at the prompt level: show `Choose A–D, type s to skip, or q to quit.` without clearing or grading.
- Replace the duplicate prompt code in `interactive_quiz` with `render_quiz_input_prompt(q_type, console)` (or delete the renderer if not used). Fix true/false to `A=True, B=False`.
- Replace `render_quiz_navigation_help` with type-aware help:
  - MC/TF: `A–D choose · ? AI hint · s skip · q quit`
  - command/fill: `Type answer · ? AI hint · s skip · q quit`
- Validate input format before calling `engine.check_answer`; malformed input re-prompts and does not touch error bank or missed state.
- Persist retry state (`last_result`) so a wrong answer can redraw the question with the retry hint visible; keep the source of truth in `QuizEngine`.
- On correct answer: result screen → Enter → clear → next question. On wrong answer: result + retry hint → Enter → clear → same question with the hint retained.
- Use one clear quiz header: `Chapter X › Quiz › Question i/n` plus points/hint status.
- Keep `?` AI hint behavior and fix the stale `google-generativeai` installation message everywhere (`cli.py:685`, `918`, `1395`, `1607`) to `google-genai` or simply “Reinstall Kubepath”.

### 2.3 Scenarios show too much and duplicate screens

Files: `kubepath/cli.py:1090-1484`, `kubepath/content/renderer.py:714-900`, `kubepath/scenarios/engine.py`.

This is the area with the largest UI/UX gap: the scenario screen has valuable content but presents it repeatedly and in the wrong order.

Current behavior:

1. **Double render on start.** `render_scenario` is called before deploy (`cli.py:1188`), then after deploy `clear_screen()` and `render_scenario` again (`cli.py:1244-1249`). The learner sees the full scenario, then a deploy warning, then the same scenario again. Deploy should happen under a one-line “Preparing lab…” state; render the scenario once when it is actually ready.
2. **Wrong ready message for investigation scenarios.** Line `cli.py:1253` always prints “Broken resources are ready. Diagnose and repair them.” even when the scenario has no YAML manifest (for example Chapter 1/2 configuration investigations, Chapter 32 Helm fixtures). Those need a distinct “Investigation task — run the checks below and verify evidence” state, or the message lies.
3. **Navigation help is printed on every loop iteration** (`cli.py:1264-1272`), i.e. before every command, after every command, after every hint, verify, task, etc. It is followed by a second dim hint line. This is the “many things shown” feeling: three lines of chrome per command plus a large description panel and tool list.
4. **Full task panel includes suggested tools** (`renderer.py:752-756`). Only 6 scenarios have `tools`, but when present they duplicate `t` tools and make the start screen longer. Keep tools under `t` only.
5. **Command output truncates the wrong end.** `render_command_output` keeps only the first 20 lines (`renderer.py:646-651`). For `kubectl describe`, the Events section — the diagnostic evidence the learner needs — is at the **bottom** and gets cut off with `… (N more lines)`. This breaks the core debugging loop.
6. **Nav hints are confusing.** `h` shows `Hint {hints_used}/{total_hints}` (used/total), not remaining; the base points in the panel title never update after hint penalties; there is no indicator of what `v` checks or what is currently deployed.
7. **Inconsistent keys across modes.** In scenarios `?` means “show task” (`cli.py:1279`), while in concepts/practice/quiz `?` means AI help. `a` is AI help only in scenarios. `clear` both clears and re-renders the task, wiping command output. `task` does a full clear + re-render, losing the output the learner was reading.
8. **Every command writes progress and a backup snapshot.** `persist_scenario` runs after every command (`cli.py:1439-1449`), calling `_write_progress` which writes a new snapshot to `~/.kubepath/backups` and prunes to 10 (`progress.py:82-125`). For a long debugging session this churns disk and backup files for read-only `kubectl get` commands. Persist on state changes (start, hint, verify success, skip, quit, and at most a debounced interval for command history), not after every command.
9. **Debrief coverage is tiny.** Only 11 of 76 scenarios have authored `debrief`; `render_scenario_debrief` falls back to the first description paragraph and the **last hint** as “Resolution” (`renderer.py:763-770`), which is not a resolution and can be misleading.
10. **Success/cleanup ordering.** Result + debrief are printed, then cleanup runs (`cli.py:1340-1345`) and may print a warning under the debrief, making a successful solve look partially failed. Cleanup warning should be shown in a consistent status area or only as a separate system note after the debrief.

**Target scenario screen**

```text
[Compact header — printed once per screen]
Kubepath › Chapter 20: Using ConfigMaps › Scenarios (1/2)
┌ Lab: ConfigMap Key Missing ───────────────────── +25 pts ┐
│ <task description, mission first>                       │
└─────────────────────────────────────────────────────────┘
Lab deployed. Investigate and fix the issue.
Keys: v verify · h hint (3 left) · t tools · task show task · s skip · q quit · clear

$ kubectl get pods
<output panel>
$ kubectl describe pod ...
<output panel — full/continued, Events visible>
```

Changes:

- **One-screen start:** clear → compact breadcrumb → “Preparing lab…”/“Starting…” → deploy/start → clear → render compact header + task once. If start fails, show failure panel with retry/skip/quit; do not render the task twice before failure.
- **Distinguish investigation vs lab:** add a derived `scenario_kind` (`lab` when `has_yaml_content(manifest)` or Helm setup, `investigation` otherwise) and show the right status line and footer verb.
- **Stop printing navigation help every command.** Print a single compact key legend with the task screen (and after explicit `task`/`clear` redraws). After command output, show only the prompt; optionally a one-line status `Points left: 25 · Hints left: 3` before the prompt if the terminal is generous. Avoid the long `↑/↓ command history · ←/→ move cursor · task or clear: show task` line on every iteration; put it in `?` help or the initial legend.
- **Output paging/tail preservation:** change `render_command_output` so it does not drop the tail. Options:
  - show up to 60 lines; if longer, show first 10 + `… N lines omitted — type full again to show less or scroll` + last 30;
  - or add `output` / `less` behavior and never silently hide Events from `kubectl describe`.
  A tail-preserving summary is required for `kubectl describe`.
- **Status, not decoration:** show base/remaining points and hints remaining in the header/status, update after each hint. `Hint (3 left)` is clearer than `Hint 0/3`.
- **Action keys:**
  - `?` = AI hint everywhere (remove scenario-only task meaning).
  - `task` = show full task + legend, then `Press Enter to return` and restore the compact working header; do not silently discard command output.
  - `clear` = clear output area/redraw compact header without reprinting the full task (or remove `clear` alias; `task` is enough).
  - `t` = tools/methods; keep task-specific content and remove the generic six-line tutorial from every invocation, or move generic text under help.
  - `h` hint, `v` verify, `s` skip, `q` quit — match practice/quiz.
- **Verify feedback:** show concise learner-facing failure text (`Not fixed yet: <what is still true>`) rather than raw validator JSON/commands where possible; keep exact evidence requirement in the hint/task. On success show result + debrief, then `Press Enter for next scenario` with no immediate nav spam.
- **Persistence:** remove per-command backup writes. Save state on start, before quit, after hints/verify/skip, and at most every N commands or when command history materially changes; keep resume behavior.
- **Debrief:** author `debrief.cause/fix` for all scenarios, or at minimum render the fallback under different labels (“Task summary” / “Last hint”) so learners are not told a hint is the resolution.

---

## 3. Other screen-flow bugs

### 3.1 Concepts: empty Enter redraws the whole concept; hidden navigation

File: `kubepath/cli.py:597-725`.

- Pressing Enter (or any unhandled key) hits the top of `while True` and calls `clear_screen()` + re-renders the concept. Fix: handle input before redraw; empty/invalid keys show a one-line hint at the bottom without clearing.
- `p` on the first concept returns `"previous"` and jumps to the previous chapter (`cli.py:662-670`) even though navigation help hides `[p]rev` on the first concept (`renderer.py:285-286`). Make this explicit (`Go to previous chapter? y/N`) or remove the hidden behavior.
- `c` only works on the last concept; on earlier concepts it does nothing. Either show `[c]ontinue to practice` only on the last concept or make it ask for confirmation when skipping ahead.
- `n` on the last concept completes the section although the help only advertises `[c]ontinue`. Keep `n` as “next” or remove it from the last screen; document keys exactly.
- `?` AI setup messages are stale (`google-generativeai`); update package name/text and reduce emoji noise.

### 3.2 Chapter summary is flashed and immediately cleared

File: `kubepath/cli.py:1791-1812` (and the practice→scenarios transition at `1852-1884`).

- When concepts finish, `run_chapter` clears the screen, prints the transition and `render_chapter_summary`, then immediately calls `check_k8s_environment_interactive()` (which clears the screen again) or moves to a section that clears it. The recap is never readable.
- Same issue for the practice→scenarios transition: `render_section_transition` is cleared by the environment check right after.
- Fix: one transition screen per section boundary, with the recap and “Press Enter to continue”; only then run the environment check (which can show its own screen). In theory mode, show the skip message on the same screen with a pause.

### 3.3 Practice: empty Enter redraws; key legend is incomplete

File: `kubepath/cli.py:766-1035`, `renderer.py:299-371`.

- `if not user_command: continue` (`cli.py:911-912`) restarts the loop and clears/re-renders the practice item on empty Enter. Same fix: re-prompt inline without clearing.
- `render_command_prompt` lists `hint, solution, s skip, ? ask AI, q quit` but `p` (previous) and `n` (skip) also work; `edit` is only shown for heredoc items. Show one consistent legend and include `p` when available. Remove `hint`/`solution` words from the reserved-command list only if they can collide with real commands; otherwise keep and display them.
- `render_practice_navigation_help` and `render_validation_result` are imported in `cli.py` but the live practice loop uses custom output; remove dead imports/renderers or use them.
- Schema promises `why_this_command` and `common_mistakes`, but none of the 113 practice items author them and the renderer ignores them. Either render them after success/failure and author a subset, or remove them from `schema.md` so content authors do not add fields with no effect.

### 3.4 Main menu: wrong labels, wrong start, clutter

File: `kubepath/cli.py:440-515`, `renderer.py:401-464`.

- Active-session label maps every non-concepts section to “Practice” (`cli.py:429`): `section_label = "Concepts" if section == "concepts" else "Practice"`. Scenarios and quiz show “Continue … → Practice”. Use the same mapping as `render_continue_prompt` (Concepts / Command Practice / Debugging Scenarios / Quiz).
- `s` (“Start Learning”) always starts `chapters[0]` — Chapter 1 — even after completing chapters (`cli.py:498-499`). It should start the next incomplete/unstarted chapter, or resume the active chapter, and be labelled accordingly (`Start Learning (Chapter N: ...)`).
- Main menu redraws the banner + progress + player status + menu on every key, including empty Enter and invalid keys. Keep the full menu on first entry; on invalid/empty keys only show a short hint line rather than clearing/redrawing. Consider dropping the large ASCII banner after the first display on small terminals (currently ~30+ lines and scrolls the prompt).
- Main menu hides recall due count and weak-review availability; `k` starts a recall session immediately without a hub or count. Add `Recall: N due` (and `Weak questions due: N` if review is surfaced) to the menu/progress line; open a small recall entry (due session / choose chapter / card / exam) instead of dumping questions under the menu.
- `show_main_menu` reloads titles, content counts, and gamification on every loop/first redraw; cache chapter metadata for the menu session to avoid disk rereads.

### 3.5 Browse chapters: overloaded hidden commands and dead-end for completed chapters

File: `kubepath/cli.py:2202-2324`, `2326-2364`.

- `card <n>`, `k <n>`, and `r <n>` are only explained in one long hint line; `k` means recall on the main menu but “practice recall” in browse. Simplify: selecting a chapter number opens the chapter; provide explicit actions in a chapter prompt (e.g. `o open`, `c recap card`, `r retry skipped`, `b back`), or use unambiguous commands (`recap <n>`, `retry <n>`).
- Opening a completed chapter immediately shows the completion screen and next-chapter prompt; there is no way to revisit concepts or practice from browse. At minimum label completed chapters as “review” and offer open/replay/menu choices.
- `retry_skipped_scenarios` calls `mark_reviewed_scenarios_passed(chapter_num, scenario_ids)` after solving one retry; verify it only marks the full chapter passed when all skipped IDs are solved (it requires all IDs in `solved`, so it is safe, but the prompt/flow should state the exact remaining skipped count).

---

## 4. Global interaction contract

Adopt these rules across concepts, practice, scenarios, quiz, and recall so the app stops re-rendering by accident:

1. **One screen = one task.** `clear_screen()` is called only on explicit transitions: next item, next question, section transition, result screen, or `task`/help overlay return. Never on empty input, invalid input, or a command prompt.
2. **Empty Enter is never a destructive action.** At an answer or command prompt, empty Enter either re-prompts without clearing or does nothing with an inline hint. Only explicit “Press Enter to continue” result screens advance.
3. **Invalid input is not an answer.** Validate input shape before grading; never record malformed answers in the error bank, recall schedule, or points.
4. **One key map per mode, printed once.** Keep a small legend on the task screen; do not reprint it after every command. `?` AI hint, `h` hint, `v` verify, `s` skip, `q` quit, `task` task, `t` tools, `p` previous, `n` next/continue where applicable. If a key is not available, omit it rather than showing a dead key.
5. **One persistent header.** Use `render_compact_breadcrumb` + one status line for chapter/title/section/index/points/hints. Avoid stacking banner + progress + player status in every sub-loop.
6. **Feedback has a home.** Correct/incorrect explanations, hints, and verify results appear in a dedicated result area/screen, then the next item reduces to a clean task screen.
7. **Output must be useful.** Truncation must preserve the diagnostic tail (`kubectl describe` Events, logs end). Show an explicit omitted-lines marker; do not silently cut the end.
8. **No hidden duplicate state writes.** Save after meaningful state changes; do not create a backup snapshot for every read-only command.

---

## 5. What to remove or simplify

| Item | Location | Action |
|---|---|---|
| `render_quiz_input_prompt` unused / duplicate prompt text in `interactive_quiz` | `renderer.py:990`, `cli.py:1572-1578` | Use the renderer in both quiz and recall; delete the duplicated inline block. |
| `render_scenario_deployed` unused | `renderer.py:789` | Remove or replace with the new ready/status renderer. |
| `render_practice_navigation_help`, `render_validation_result` unused imports/duplicates | `renderer.py:344`, `374`; `cli.py:34,35` | Remove dead renderers/imports or wire into the new flow. |
| Scenario `?` as task alias | `cli.py:1279` | Remove; `?` is AI hint everywhere; use `task`. |
| Scenario `clear` reprinting the full task | `cli.py:1282-1284` | Change to clear/redraw compact header only, or remove alias and keep `task`. |
| Scenario nav help printed every loop | `cli.py:1264-1272`, `renderer.py:833-861` | Print a compact legend once per task screen; never after each command. |
| Scenario suggested tools in main task panel | `renderer.py:752-756` | Show under `t` only. |
| Per-command scenario persistence/backups | `cli.py:1439-1449` | Persist on state changes/debounced history; keep quit/resume safety. |
| Duplicate pre-deploy scenario render | `cli.py:1187-1253` | Remove; render once after deployment succeeds. |
| Stale `google-generativeai` install messages | `cli.py:685-686, 918-919, 1395-1396, 1607-1608` | Replace with `google-genai` or a generic reinstall message. |
| Emoji-heavy result strings (`📖`, `🤖`, `💡`, `🔧`) | `renderer.py` | Optional but recommended: normalize to plain text/markup consistent with terminal theme. |
| Unused practice schema fields `why_this_command`, `common_mistakes` | `schema.md` | Either render them after attempts and author content, or remove from schema to avoid dead fields. |
| Quiz-driven recall fallback counted as scheduled recall | `recall.py:52-56, 117-136` | Stop silently counting recycled quiz questions as authored recall items; require authored cards or mark them explicitly and exclude from due counts/scheduling. |

---

## 6. Content-related UX gaps

These are not just styling; they directly affect what the UI can show honestly.

1. **Recall content:** only Chapter 20 has authored `recall.questions` (3 items). The other 37 chapters fall back to their quiz questions (`recall.py:52-56`). This violates the recall plan’s own rule (“Do not count recycled quiz wording as a new recall variant”) and inflates due counts with every quiz question from every studied chapter. Recommended: author recall cards/questions for a pilot set (Chapters 16–20), then the rest; until then, exclude fallback questions from `due_items()` and show a “Recall cards not authored yet” state instead of silently recycling.
2. **Scenario debriefs:** only 11/76 scenarios have authored `debrief`. The fallback uses the last hint as the “Resolution” (`renderer.py:763-770`). Author debriefs for all scenarios, or change the fallback labels/content so a hint is not presented as the fix.
3. **Practice feedback:** 0/113 practice items use `why_this_command`/`common_mistakes`; if they stay in the schema, the post-pass/failure screen should use them. Otherwise remove them.
4. **Recall option count:** schema allows 2–4 options; validation must use the actual option count, not hard-coded `A`–`D`.

---

## 7. Suggested implementation order

Work in small, reviewable slices. Each slice should keep existing save compatibility and tests isolated from real learner progress.

### Slice 1 — Shared input/answer handling (fixes recall + quiz core)

- Add a shared answer/input normalization and format-validation helper (likely in `kubepath/quiz/engine.py` or a new `quiz/input.py`).
- Change `interactive_quiz`:
  - no clear/redraw on empty Enter;
  - validate format before grading;
  - use `render_quiz_input_prompt`;
  - type-aware help text;
  - retain retry hint on wrong answer;
  - clear on result/next transitions.
- Change `recall.py::_run_items`:
  - clear screen per question and per result;
  - typed input prompt;
  - no grading on malformed input;
  - separate result screen with Enter to continue;
  - separate card screen;
  - breadcrumb/header and summary.
- Add unit tests with mocked `clear_screen`/`read_prompt` verifying: empty Enter does not clear or record; malformed input does not record; answer → clear → result → next question; true/false rejects C/D; 2-option MCQ rejects D.

### Slice 2 — Scenario screen redesign

- Deploy/start before single render; correct investigation vs lab status.
- Remove per-command nav output; add compact persistent header/legend and status (points/hints left).
- Remove `?` task alias and `clear` task reprint; `task` overlay with return.
- Make `render_command_output` tail-preserving.
- Move tools under `t`; clean success/debrief/cleanup order.
- Debounce/remove per-command progress writes.
- Add renderer tests for fixed width, no duplicate header output, and output tail preservation.

### Slice 3 — Concepts, practice, transitions, menu

- Empty/invalid input no longer clears/re-renders concepts or practice.
- Explicit previous-chapter confirmation; consistent keys/legend.
- Pause after chapter recap/transitions before environment check.
- Main menu: correct section label, start next unfinished chapter, due recall count, compact redraw behavior, cached titles.
- Browse: simplify shortcuts and completed-chapter actions.

### Slice 4 — Content and cleanup

- Remove dead renderers/imports and stale install messages; normalize emoji/style.
- Resolve recall fallback/content coverage, author debriefs, decide on unused practice schema fields.
- Update `schema.md`, `README.md`, and `KUBEPATH_IMPROVEMENT_PLAN.md` checkboxes to match actual behavior.

---

## 8. Acceptance checklist

- [x] In recall and quiz, pressing Enter on an empty answer does **not** clear the screen and does not re-render the question.
- [x] Answering a recall question clears to a distinct result screen; pressing Enter clears to the next question; explanations and question text never stack on the same screen.
- [x] Malformed input (`1` for an A–D prompt where not normalized, `E`, `B.` if unsupported, arbitrary text) is rejected with an inline hint and does not alter recall scheduling, quiz score, or error bank.
- [x] True/false prompt says `A=True, B=False`; MCQ validation respects the actual number of options.
- [x] `card` in recall opens a separate screen and returns to a redrawn question.
- [x] Scenario start renders the task once, after deployment; investigation scenarios do not claim broken resources are ready.
- [x] Scenario command output keeps the tail/Events section visible; long output shows an explicit omission marker.
- [x] Scenario key legend is printed once per screen, not after every command; `?` means AI hint consistently in all modes.
- [x] Chapter recap and section transitions pause for Enter before the next screen clears them.
- [x] Main menu never labels Quiz/Scenarios as Practice; “Start Learning” names the actual next chapter; due recall count is visible.
- [x] No per-command backup snapshot churn during scenario debugging; resume/quit state still works.
- [x] Content/UI no longer presents recycled quiz questions as authored recall cards or a hint as a scenario resolution.
