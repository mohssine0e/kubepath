# Kubepath Content Analysis and Improvement Plan

Status: analysis of the current `0.2.15` content. No content edits yet. Kubepath's technical structure is strong (all starters were cluster-tested, content lint guards scenario manifests), but the learning-content layer has several gaps.

## Current inventory

- 38 chapters across 6 modules.
- 113 concepts (usually 3 per chapter).
- 113 command practices (all command-based; all with validation and points; none authored with extra `hint`/`why` text).
- 76 scenarios (2 per chapter).
- 336 quiz questions: 169 multiple choice, 48 true/false, 63 `command_challenge`, 56 fill-YAML.
- Recall cards authored for **9 chapters**: 1–5 and 16–20.
- Scenario debriefs authored for **26/76** scenarios; **50 missing**.
- Module review circuits exist for all 6 modules.
- Every chapter has a 3–5 point `chapter_summary`.

## What is already good

- Strong hands-on core: 113 graded command practices and 76 cluster scenarios.
- Real verification of cluster state and scenario starters.
- Complete chapter summaries and module review circuits.
- Good command-question coverage (63 command challenges).
- Dedicated `kubepath` namespace now isolates lab work.

## Highest-priority gaps

### 1. Quiz hints and feedback
- **273/336** quiz questions have no `hint`.
- **251/336** have no `retry_hint` — missing for 109 MC, 39 TF, 50 fill-YAML, and 53 command questions.
- The quality audit only requires `retry_hint` for questions labelled `difficulty: transfer`, so most items have only the generic fallback or bare explanation.
- Static worked explanations appear after a correct/skip/final answer, but wrong answers often only get the retry prompt and no concept-specific clue.

Suggestion:
- Add `hint` and `retry_hint` to every question; for command questions use placeholder command shapes such as `kubectl get <resource> -n <namespace> -o <format>`.
- For MC/TF/fill: point to the distinguishing rule or field shape without revealing the answer.
- Make content lint require hints/retry hints on all questions, not just transfers.

### 2. Missing scenario debriefs
- 50/76 scenarios lack authored `debrief.cause` / `debrief.fix`:
  - Chapters 6, 7, 8 (one), 9–14, 18 (partial), 21–38 mostly.
- Fallback labels are now honest ("Task summary / Last hint") but still less useful than authored cause/fix.

Suggestion: author debriefs for all 50 remaining scenarios, starting with the chapters that teach debugging/diagnosis (9, 12–14, 22–25, 35–38).

### 3. Recall content coverage
- Only Chapters 1–5 and 16–20 have authored recall cards.
- Chapters 6–15 and 21–38 have no authored recall questions; recall now schedules only authored cards, so those chapters show "no authored recall questions yet."
- No chapter has authored `recall.explain` prompts; Explain mode uses the generic chapter overview fallback.

Suggestion:
- Author 3 recall questions (recall/apply/transfer) for every remaining chapter, prioritizing 6–15 and 21–38.
- Add 1–2 `recall.explain` prompts per chapter with model answers and self-rating.

### 4. Objectives are missing everywhere
- **No chapter has `objectives`** (although chapters 20/21 content mentions learning goals). 
- Without objectives there is no explicit map from concept → practice → scenario → quiz.
- `prerequisites` are not authored for any chapter.

Suggestion:
- Add 2–3 `objectives` per chapter and a short `prerequisites` list.
- Map each quiz question/practice/scenario to an objective during review.

### 5. Concept depth and edge cases
- Concepts average ~2,100 chars, which is solid, but one concept has no code block (Chapter 22 concept 1 "Why Resources Matter").
- Several concepts are mostly prose without a “what breaks / how to verify” example.
- Review each chapter's concepts against current Kubernetes behavior (e.g., ServiceAccount token handling, StorageClass defaults, API deprecations) and add a short verification line.

Suggestion: dedicate an editorial pass to add “verify with: kubectl ...” and “common failure” lines to each concept, and add a YAML example to Chapter 22 concept 1.

### 6. Practice depth
- All 113 practices are command exercises, which is good, but:
  - 0 practices have authored `hint` text; hints fall back to generic command-family text.
  - 43 practice instructions are short (<150 chars), which may under-explain the task.
- There is no YAML-writing practice variant outside the heredoc/editor flow; most declarative exercises are in scenarios.

Suggestion:
- Author a specific `hint` for every practice (not the solution, but the command family/flag to consider).
- Expand short instructions with task, expected outcome, and a verification cue.
- Consider adding one YAML-authoring practice per chapter where declarative manifests matter.

## Secondary improvements

### Chapter flow / learning loop
- Add a short recap screen after concepts (already prints `chapter_summary`, but could be made an explicit "read this before practice" screen with pause).
- Ensure every chapter's final transfer question connects to a concept and, where relevant, a scenario.
- Add a prerequisite/objectives screen at chapter start.

### Module structure
- Module review circuits exist; verify each module's 3–4 scenarios actually cover distinct skills and add a short explanation of why those scenarios were chosen.
- Consider adding module-level checkpoint quizzes in addition to review circuits.

### Topic coverage to check
- `kubectl` tips/shortcuts? Not essential.
- Service mesh / Gateway API not in CKAD core; skip unless scope expands.
- Add deeper coverage of:
  - resource quotas and LimitRange interactions (Chapter 26 has this; add more scenarios?),
  - NetworkPolicy egress/DNS (Chapters 33–34),
  - probes + startup timing (Chapters 35–36),
  - Ingress path types and TLS,
  - kustomize basics (if still CKAD-relevant for the learner's target),
  - `kubectl` debug ephemeral containers (`kubectl debug`) in Chapter 9/37.

## Suggested execution order

1. **Quiz hints and retry hints** for all 336 questions + tighten content lint.
2. **Missing scenario debriefs** (50).
3. **Objectives + prerequisites** for all 38 chapters.
4. **Recall + explain content** for remaining 29 chapters.
5. **Practice hints + instruction expansion**.
6. **Concept editorial pass** (verification/common-failure lines, missing code block).
7. **Extra practice/scenario coverage** where chapters rely too much on a single pattern.

## Verification

- `uv run python -m kubepath.content.quality --strict` clean.
- Full test suite passes.
- Spot-check chapter flow: objectives → concepts → recap → practice → scenarios → quiz.
- Confirm hints never reveal the exact final answer before retry/skip.
- Confirm recall shows authored content rather than empty/no-authored state for all chapters.
