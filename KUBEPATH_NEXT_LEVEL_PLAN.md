# Kubepath Next-Level Plan

Status: strategic plan for Kubepath `0.2.15+`. This builds on `KUBEPATH_CONTENT_IMPROVEMENT_PLAN.md`, `UX_IMPROVEMENT_PLAN.md`, and `KUBEPATH_RECALL_PLAN.md`. It is a direction document, not a commitment to ship everything at once.

## North star

Turn Kubepath from a strong interactive Kubernetes course into a reliable Kubernetes **coach** that can answer three questions for the learner at any moment:

1. **Where am I really?** — verified mastery by objective, not just chapter completion.
2. **What should I do next?** — one clear next action: next chapter, weak objective, due recall, failed scenario, or command practice.
3. **Why was I wrong?** — specific feedback that points back to the concept, not just “Incorrect”.

Keep the terminal-first, low-friction design. Everything remains usable without AI, without a cluster for theory/quiz/recall, and without deep views.

---

## Current state

- 38 chapters, 6 CKAD modules, 113 concepts, 113 command practices, 76 cluster scenarios, 336 quiz questions.
- Module review circuits (`module-challenge`), chapter summaries (`summary`), spaced recall hub (`recall`), weak-question review (`review`), stats (`stats`), backups/recovery.
- Scenario and practice verification on a real cluster; dedicated `kubepath` namespace isolation with automatic cleanup.
- Strong technical foundation; content/feedback layer is still uneven:
  - 0 chapters have objectives/prerequisites.
  - 273/336 questions lack `hint`, 251/336 lack `retry_hint`.
  - 50/76 scenarios lack authored debriefs.
  - Only 9/38 chapters have authored recall cards; 0 have authored explain prompts.
  - 0/113 practices have authored hints; 43 have short instructions.
  - No objective-level mastery model; progress is mostly chapter/section level.
  - No search, no diagnostic placement, no consolidated “next action”.

---

## Phase 1 — Content foundation and feedback

**Goal:** every chapter teaches and corrects cleanly.

1. **Objectives and prerequisites for all 38 chapters**
   - 2–3 measurable objectives per chapter.
   - Prerequisite chapter/concept list.
   - Show objectives on chapter start; map content and assessment to them.
2. **Hints and retry hints for all 336 quiz questions**
   - Command questions: placeholders/shape (`kubectl get <resource> -n <namespace> -o <format>`).
   - MC/TF/fill: point to the deciding rule or YAML field without revealing the answer.
   - Tighten content lint to require hints/retry hints on every question, not just transfers.
3. **Scenario debriefs for all 76 scenarios**
   - Author `debrief.cause` and `debrief.fix` for the 50 missing scenarios.
   - Remove fallback “Last hint” presentation once complete.
4. **Practice guidance**
   - Author a specific `hint` for every practice.
   - Expand short instructions: task, expected result, what to verify.
   - Add “why this command” / common-mistake text where useful.
5. **Concept depth pass**
   - Add a YAML/code block to Chapter 22 concept 1.
   - Add a short “Verify with …” and “Common failure …” line to each concept.
   - Review content against current Kubernetes behavior and deprecations.
6. **Content quality gates**
   - Extend `kubepath.content.quality` to enforce objectives, hints, retry hints, debriefs, recall coverage, explain prompts, and code examples.

**Acceptance:** strict content audit reports zero gaps; no question lacks feedback; every chapter has objectives.

---

## Phase 2 — Mastery model and adaptive review

**Goal:** tell the learner what they actually know and what to do next.

1. **Objective IDs and mapping**
   - Add stable objective IDs to chapter YAML.
   - Tag each quiz question, practice, and scenario with the objective(s) it measures.
   - Validate references in the content lint.
2. **Objective-level progress**
   - Track first-try correctness, retries, hints, scenario outcomes, and practice outcomes per objective in `progress.json`.
   - Keep new fields optional so existing saves remain readable.
3. **Unified review hub**
   - One place for due recall, weak quiz questions, scenario retries, and explain prompts.
   - Show due counts and estimated time.
   - Folder-style chapter chooser and objective-filtered review.
4. **“What next?” recommendation**
   - Add a `kubepath next` command and a main-menu “Recommended next” line.
   - Priority logic: due recall → weak objectives → failed/weak quiz questions → next unfinished chapter.
5. **Mastery dashboard**
   - `kubepath stats` expanded: per-module mastery, weak objectives, due reviews, time invested, scenario/practice first-try rates.
   - Separate finished vs mastered vs verified (already partly present).
6. **Checkpoint exams**
   - Module checkpoint built from objective-mapped questions.
   - Optional cumulative CKAD-style knowledge exam with topic breakdown and follow-up links.

**Acceptance:** `next` always gives a concrete action; stats show objective/module weak areas; recall and review share one queue.

---

## Phase 3 — Practice and assessment depth

**Goal:** practice matches real Kubernetes work, not only recognition.

1. **YAML authoring practice**
   - Add at least one declarative/YAML practice per chapter (or for chapters with manifest content).
   - Use the editor/heredoc flow, dry-run validation, server-side checks, and cleanup.
   - Keep existing command practices.
2. **More question types**
   - Add `predict_output` / `diagnose`-style questions (e.g. predict Pod status from YAML, identify the failing field, interpret `kubectl describe` output).
   - Expand command challenges where useful (`kubectl`, `helm`, `kubectl debug`, rollout commands).
3. **Transfer and interleaving**
   - Cross-chapter scenarios in module reviews.
   - Questions that combine two chapters/modules, especially in later modules.
   - Explain-from-memory prompts with rubric for every chapter.
4. **Mock exam mode**
   - Optional `kubepath exam` with timed or untimed modes.
   - Mix of concept, command, and cluster tasks; clear feedback and review links.
   - Do not block the main course path on exam scores.
5. **Content expansion (validate with user)**
   - Kustomize basics if still relevant to CKAD/learner goals.
   - Ingress path types/TLS; `kubectl debug`; Gateway API overview.
   - More troubleshooting and observability depth.
6. **Automated cluster verification**
   - Script that runs all practices/scenarios against a disposable cluster.
   - Run for any content change that touches manifests, validators, or starters.

**Acceptance:** practice is not only command-recall; later chapters have multiple assessment types; every manifest change is cluster-verified.

---

## Phase 4 — Terminal UX and CLI polish

**Goal:** the app feels fast, legible, and predictable in everyday use.

1. **Resize and redraw**
   - Automatic redraw on terminal resize where practical (SIGWINCH), in addition to Enter-to-redraw.
2. **Output browsing**
   - `full`/pager option for long `kubectl get/describe` output; keep tail-preserving summary.
3. **Search and filtering**
   - `kubepath search <term>` across concept titles/content, summaries, scenarios, and commands.
   - Browse filters: status (unstarted/in progress/completed), module, keyword.
4. **Help and key discoverability**
   - A single consistent help overlay (`help` command or dedicated key) listing keys for the current mode.
   - Keep `?` for AI help in content/quiz; avoid ambiguous meanings.
5. **More useful direct commands**
   - `kubepath next`, `kubepath summary`, `kubepath explain <chapter>`, `kubepath recall`, `kubepath review`, `kubepath stats`, `kubepath search`.
   - Optional non-interactive output modes (JSON/plain) where useful.
6. **Terminal resilience**
   - Narrow-width layouts, plain mode, missing Unicode/emoji, redirected stdio, EOF/Ctrl-C, missing kubectl/docker/helm.

**Acceptance:** no navigation screen requires guessing keys; resize never requires restarting; long output is readable without losing Events.

---

## Phase 5 — Reliability, performance, and release engineering

1. **Progress robustness**
   - Schema versioning for new objective/mastery fields.
   - Export/import progress; keep atomic writes, rotation backups, and guarded recovery.
2. **Performance**
   - Cache chapter metadata and titles during a session instead of reloading all chapters on every menu/browse draw.
   - Avoid redundant writes; keep writes only on meaningful state changes.
3. **Error handling and cluster safety**
   - Namespace switch restore on exceptions/interrupts; clear messages when cluster is unreachable; stale resource cleanup.
   - Never delete unrelated resources; keep cleanup tracking strict.
4. **Testing**
   - Interaction tests for redraw/Enter, quiz input validation, recall hub, namespace switching, stale saves, missing commands.
   - Mock learner end-to-end runs; disposable-cluster content sweep script.
5. **Authoring workflow**
   - Authoring guide for `objectives`, `hints`, `retry_hint`, `debrief`, `recall`, `explain`.
   - Content lint as the required gate; optional authoring templates.
6. **Release**
   - Keep CHANGELOG and versioned releases; build wheel/sdist; smoke-test installed CLI; update README and plan checkboxes.

---

## Phase 6 — Optional AI layer (safe, additive)

1. **AI wrong-answer explanation**
   - Only after an incorrect attempt, grounded in the authored concept/explanation.
   - Never reveal the answer before a retry/skip; label AI output; work offline with authored feedback.
2. **AI explain-from-memory feedback**
   - Compare free response to the authored rubric; feedback is advisory, never the sole grader.
3. **Privacy and provider behavior**
   - Keep API keys backend/local only; do not send kubeconfig, secrets, or full progress files.
   - Log brief system events on provider fallback; use authored text when AI is unavailable.

---

## Explicit non-goals for now

- No web UI or account/auth system.
- No new external services/frameworks beyond the existing stack.
- No AI-only mastery or grading.
- No streak/gamification pressure that rewards opening the app without learning.
- No forced deep view or learning session to mark progress.

---

## Suggested execution order

1. **Slice 1:** objectives/prerequisites + all quiz hints/retry hints + missing debriefs + lint rules.
2. **Slice 2:** recall + explain content for remaining chapters; practice hints/instruction expansion.
3. **Slice 3:** objective IDs + mapping + objective-level progress + `next` recommendation.
4. **Slice 4:** unified review hub + expanded stats + module checkpoint.
5. **Slice 5:** YAML practice additions + new question types + concept depth pass.
6. **Slice 6:** search/browse/help/redraw polish + performance/caching.
7. **Slice 7:** optional mock exam and safe AI feedback; new topic modules if validated.

---

## Success signals

- 100% content metadata/feedback coverage and zero strict-lint issues.
- Learner can always see one recommended next action and why.
- Mastery is per objective/module and distinguishes finished vs mastered vs verified.
- Wrong answers consistently explain the rule and link to the concept.
- Every scenario/practice change is verified on a disposable cluster.
- No crashes on bracketed output, resized terminals, Ctrl-C/EOF, missing tools, or stale saves.
