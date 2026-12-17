# Kubepath Recall plan

Status: first usable slice implemented in source. Chapters 1–5 and 16–20 have authored recall sections; other chapters use existing summaries and quiz questions until reviewed. Verification: all 38 chapters load, the installed Recall command opens Chapter 20, an isolated interactive run saved three answers, and 125 focused tests passed. Learner progress was not used for these checks.

## Why this feature exists

The current `chapter_summary` gives every one of the 38 chapters three takeaways. `kubepath summary N` is available at any time. `kubepath review` brings back missed quiz questions, and `module-challenge` revisits scenarios. These are useful, but they do not schedule important knowledge that the learner originally answered correctly. Reading a summary also does not show whether the learner can retrieve or apply it later.

Recall will add a short, optional loop for older chapters: **retrieve → check → read the precise takeaway → schedule the next attempt**. It will not move the chapter cursor, redeploy cluster resources, or replace the concepts → practice → scenarios → quiz path.

This design is informed by experiments on [retrieval practice](https://pubmed.ncbi.nlm.nih.gov/18276894/), [spacing of review](https://digitalcommons.usf.edu/psy_facpub/1766/), and [using new questions to transfer knowledge](https://andymatuschak.org/files/papers/Butler%20-%202010%20-%20Repeated%20Testing%20Produces%20Superior%20Transfer%20of%20Learning%20Relative%20to%20Repeated.pdf). The exact intervals and session lengths below are product defaults to evaluate with learners, not results prescribed by those studies.

## Learner experience

1. `kubepath recall` opens a hub: **Due now**, **Choose a chapter**, **Checkpoint exam**, **Read summaries**, **Continue course**. It shows a due count and an estimated time, capped at about 10 minutes by default.
2. `kubepath recall 20` opens Chapter 20 directly. The learner chooses **Read card**, **Practice recall**, or **Chapter check**. `kubepath summary 20` remains a direct read-only shortcut.
3. A practice session asks a question **before** displaying the answer. After the answer it shows the authored explanation, the relevant summary point, and a link to the concept or standalone scenario. The next prompt uses a different example or question type when available.
4. `kubepath recall --exam` offers a short cumulative diagnostic using previously studied chapters. It mixes command writing, prediction, diagnosis, and selected response. It shows a topic-by-topic result and offers targeted follow-up. The learner can continue the course regardless of score.
5. On the first launch after a gap of at least two local calendar days, show one quiet **Welcome back** offer: 3-minute warm-up, 10-minute diagnostic, or continue. Do not ask repeatedly that day. A missed streak does not erase mastery or gate the next chapter.

`review` remains an alias/entry for the existing missed-question bank during migration. The hub can include those due questions so the learner has one clear place to return, without duplicating question state.

## Recall card format

Keep the existing `chapter_summary` as the short reference. Add authored data near it:

```yaml
recall:
  takeaways:
    - "A missing ConfigMap key can stop container configuration before the app starts."
  commands:
    - "kubectl describe pod broken-env-pod"
  traps:
    - "Updating a ConfigMap does not update existing container environment variables."
  questions:
    - id: cm-missing-key
      type: multiple_choice
      question: "A Pod requests DATABASE_URL, but only DB_URL exists. What happens?"
      options: ["It starts empty", "Container configuration fails"]
      correct: 1
      explanation: "configMapKeyRef names an exact key. Inspect Pod events and ConfigMap data."
```

Each chapter should have a reference card with **as many essential ideas, command patterns, and common mistakes as its content requires**. Authors decide what must be remembered; the future UI can fold long cards instead of imposing an arbitrary count. A recall prompt must ask the learner to predict, diagnose, explain, or write a command. Do not make a deck of isolated vocabulary definitions.

Aim for varied prompt forms per chapter: one explanation, one command or YAML construction, and one new situation that requires applying the idea. Keep stable IDs so future wording changes do not reset scheduling. A free-response practice card can show a model answer and ask the learner to rate it **Got it / Partial / Forgot**; self-rating is never used for a formal pass or XP. Scored exam items use deterministic answer rules. Optional AI feedback can comment on a free response but does not decide a formal score.

## Scheduling and progress

Add optional `chapter_recall` data to `~/.kubepath/progress.json`, keyed by stable chapter and prompt IDs. For each item keep `last_attempt_at`, `next_due_on`, `interval_days`, `success_count`, `lapse_count`, and `last_result`; keep a small bounded history for the dashboard. Store timestamps in UTC and calculate due dates in the learner's local timezone, matching the daily streak display.

Initial state in the first slice: unseen questions from chapters already reached appear due immediately. A future pass can defer newly completed chapters until the next day. Suggested intervals after demonstrated success: **1, 3, 7, 14, 30 days**; a lapse returns the item to the next day. These are simple tunable defaults, not claims of an optimal memory schedule. A weak item is shown sooner and more often, but each daily session has a cap and does not repeat an item immediately. Reading a summary does not advance its due date.

Use the existing atomic progress writer and backup policy. Missing `chapter_recall` state is normal for existing saves. Never change `active_chapter`, section outcomes, quiz mastery, old XP, or the error bank when merely opening a summary or leaving an unfinished recall session. Schedule only answered items.

## Streak behavior

The current streak resets after a gap longer than one day. The menu previously called `record_activity()` on launch; this first slice removes that call. Some direct commands still need a qualifying-action audit. Make the rule explicit: one completed learning action per local day counts, including a completed Recall warm-up, a correct due-review answer, command practice, scenario work, or a quiz answer. Opening the app or reading a summary alone does not count. Show whether today's action has counted.

Check the previous activity date **before** recording today's activity, so the Welcome back offer can be shown once. Preserve historical `current`, `longest`, and `last_active_date` fields; do not retroactively rewrite missed dates. A completed comeback session starts today's new streak and celebrates returning, without claiming the old streak was maintained.

## Checkpoint exam

Offer a 5-question chapter check and an 8–12-question cumulative check. Select from chapters the learner has reached, weighted toward due items, old essentials, and earlier misses. Avoid two near-identical prompts in one exam. No cluster is required. Start with one question per selected chapter where possible, then add weak areas.

Use the existing quiz rendering and validation where the answer format fits, but keep exam state and scoring separate from chapter quiz progression and XP. Report **strong / needs refresh / not yet checked** by essential idea. A missed item links to the exact summary point and concept; a practical weakness can offer an optional standalone challenge. The exam never blocks `start`, resets a chapter, or silently clears a due item on a lucky multiple-choice guess alone.

## AI boundaries

Reuse the optional Gemini client for a plain-language explanation, a hint after an attempt, or feedback comparing a typed answer with an authored rubric. The core Recall path works offline and without an API key. Authored essentials and accepted answers remain the source of truth. AI output is labeled, can be regenerated, and is never the sole judge of a scored answer. Do not send kubeconfig, cluster output, secrets, or the learner's progress file to the model. During content authoring, AI may draft cards, but a human reviews every answer and command.

## Build sequence

- [ ] **1. Streak contract:** menu launch no longer counts; pre-update gap detection and a one-per-day Welcome back offer are implemented. Audit other direct commands for a consistent qualifying-action rule.
- [x] **2. Recall content schema:** stable IDs, basic validation, authoring guidance, and a Chapter 20 reference card are in place.
- [ ] **3. Read-only hub:** command, main menu, and Browse entry points are in place. Add a due count to the main menu and direct concept/challenge links.
- [x] **4. Practice engine:** ask-before-reveal, deterministic checks, feedback, per-item scheduling, and safe progress writes are in place. Richer free-response feedback remains future work.
- [ ] **5. Pilot:** author Chapters 16–20, inspect question quality and session length, then tune intervals and prompts.
- [ ] **6. Cumulative exam:** a short optional check is available. Add stronger mixing, topic results, and precise follow-up links.
- [ ] **7. Full content:** author and review cards for all 38 chapters, prioritizing commands and common failure modes. Do not count recycled quiz wording as a new recall variant.
- [ ] **8. Optional AI feedback:** add only after the offline flow and authored rubric are dependable.
- [ ] **9. Navigation:** main menu, Browse, and Welcome back offer are available. Add a due count to the main menu; stats already shows it.

## Acceptance checks for implementation

- Old progress and the current chapter resume unchanged; summary and abandoned recall sessions do not move the course cursor or award chapter XP.
- A correct answer schedules a later attempt; a miss produces useful feedback and an earlier next due date.
- A learner can reach any completed chapter summary in at most two menu actions, and can skip the Welcome back offer immediately.
- The cumulative exam covers multiple chapters and reports exact follow-up links; it works without a cluster or AI key.
- Direct commands and the interactive menu use the same streak rule and local-day boundary.
- Content validation rejects duplicate IDs, empty essentials, invalid links, and ungradeable scored items.
