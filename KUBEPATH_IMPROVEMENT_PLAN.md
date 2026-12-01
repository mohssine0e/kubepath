# Kubepath learning and reliability improvement plan

Updated 2026-12-01. This is the tracker for bringing the proven ActionsPath ideas into Kubepath while retaining the concepts → command practice → scenarios → quiz flow and existing chapter numbers. Changes happen in reviewable slices; a checked box requires evidence.

## Baseline and learner data

- Source checkout: upstream `e2e017e`, local recap and progress safety commit `0d676a6`.
- 38 chapters, 113 concepts, 113 command practices, 76 scenarios, 293 quiz questions. Chapters 1–3 have 6–7 questions; most later chapters have 8.
- The learner save was at chapter 20 when work began. Keep `~/.kubepath/progress.json` intact. Dated backups exist outside the checkout. Tests use per-test isolated progress and config directories.
- Existing save fields and chapter/scenario IDs remain readable. Add new fields as optional extensions. Never reset an old chapter to migrate it.

## P0: correctness and data integrity

- [x] Replace direct JSON writes atomically; stop on malformed progress instead of silently resetting it. Tests cover interrupted replacement.
- [x] Isolate tests from real learner progress and config, including subprocess tests.
- [x] Keep the exact quiz question order and error-bank mix in saved attempts; legacy attempts remain readable.
- [x] Honor a 0% review mix; previously it still requested one error-bank item.
- [x] Award quiz points for first-try answers, keep missed items weak after a correct retry, and make the pass threshold control chapter completion.
- [x] Avoid repeated quiz XP from failed attempts and replays, including old completed chapters with no stored best score.
- [x] Reject fragment-only command quiz answers when complete alternatives exist.
- [x] Charge AI hints against the current quiz question when answered, so a hint on the first question is not free; preserve the count on resume.
- [x] Parse quoted validator commands correctly; support an `all_of` outcome check and exact output.
- [ ] Audit and repair all scenario validators. The 19 static blockers have drafted repairs and `content.quality --strict` now reports zero findings. Ten scenarios in chapters 12, 17, 20, 26, 29, 32 and 38 passed starter, wrong-state, solution and cleanup checks on a disposable Kind cluster. The rest still need cluster trials.
  See [the per-scenario audit](docs/CONTENT_AUDIT.md) for IDs and repair direction.
- [x] Add a read-only content audit command. Strict mode now passes static checks for all 38 chapters, including Pod and workload starter API versions and required Pod images. The scan found and repaired three scenarios in chapters 6–7; a Chapter 20 cluster trial found and repaired another invalid Deployment starter.
- [x] Check all authored scenario starters against a disposable cluster. All 64 YAML starters pass server or client dry run after repairing a rejected Deployment, an invalid API version, and a namespace ordering mistake. Dry runs do not verify the remaining learner solution flows.
- [ ] Review practice grading: the legacy route can accept unrelated successful commands that print an expected substring. Chapter 32 now requires the requested Helm command and meaningful output, using the bundled chart without a remote repository. Extend this to the remaining practice items after fixing their authored checks.
- [x] Prevent duplicate XP from replaying practice and scenario sections by awarding only score improvements. Legacy completed sections are XP locked when replayed.
- [x] Store completed practice item IDs and the current ID so interrupted sessions resume after content reordering. Scenario item indices are already saved, but scenario content changes still need an ID-based migration.
- [ ] Add versioned progress backup and recovery for a damaged main file, without discarding a newer save.
- [x] Track learner-created scenario resources for cleanup, refuse preexisting matching resources, and delete dependents before their definitions. The disposable cluster exposed and verified a PVC-before-PV cleanup correction. Manifest setup now runs an appropriate dry run before applying any document, refuses an existing starter resource, and cleans resources reported as newly created if the later apply fails.

## P1: learning and content

- [x] Add chapter recap and read-only `summary` command. Chapter 20 has an authored recap; other chapters use existing key points pending review.
- [x] Rewrite Chapter 20's ConfigMap update scenario to require a real value change in a Deployment Pod; add two transfer quiz questions with retry hints. The starter, original wrong state, ConfigMap-only wrong state, corrected rollout and cleanup passed on a disposable Kind cluster.
- [x] Correct Chapter 21's Secret access model and obsolete automatic ServiceAccount token Secret claim; add an authored recap and two transfer questions. Checked against current Kubernetes Secrets and ServiceAccount documentation.
- [ ] Review each chapter's objectives, prerequisites, worked example, practice, scenarios, quiz and explanation against one another. Record objective-to-item mapping before changing item IDs or order.
- [ ] Graduate every quiz from foundation to application to transfer. Keep meaningful items; add questions only where they test a distinct skill. Start with chapters 1–3 and 19–21, then expand by module. Trial difficulty with a learner.
- [ ] Make wrong-answer feedback specific without revealing the answer before retry. Provide worked explanations after a final answer or skip.
- [x] Add next-day due dates and a `review` command. Normal quiz retries keep weak questions in the bank; correct later recall clears them. Review shows the source chapter recap without changing navigation.
- [ ] Add a direct link to the most relevant concept and a transfer task after successful review; chapter recap is the current route back.
- [x] Separate chapter completion from skill mastery. New saves record passed/skipped outcomes, and `stats` counts only four passed sections as mastered. Legacy completions remain unverified rather than being called mastered.
- [ ] Add optional end-of-module challenges only after the 76 existing scenarios are validated. Do not require a new cluster capability to complete theory and quiz.

## P2: UX and release

- [x] Add a read-only `stats` command for completed, mastered, skipped and legacy chapters plus error-bank size.
- [x] Show due review count in `stats`.
- [ ] Show failed quiz status and due review in `list`.
- [x] Remove fixed AI pricing/quota claims from setup text and state that optional AI help sends exercise context to the provider. A detailed privacy review of command history remains open.
- [ ] Audit terminal widths, interrupted input, unavailable kubectl/cluster, and updater behavior with a modified checkout.
- [ ] Run content lint, focused regressions, the full suite, a real chapter 20 session on a disposable cluster, and Python 3.14 smoke tests before switching the installed environment. Static lint reports zero findings, 647 tests pass, the wheel builds with its Helm chart, Python 3.14 `summary`/`stats` smoke checks pass, and the Chapter 20 scenario 2 trial passed. A full interactive chapter run and the remaining scenario solution trials remain. Never test by resetting the learner's save.

## Current slice acceptance

1. A wrong answer followed by a correct retry earns no first-try points; a failed quiz leaves the chapter at quiz and can be retried.
2. A saved quiz resumes the same questions, including the same error-bank positions.
3. `exec` alone cannot answer Chapter 20's command question.
4. Chapter 20 scenario 2 fails when only the ConfigMap changed and passes only when both ConfigMap and running Deployment Pod expose `debug`. Verified on the disposable cluster.
5. Existing chapter 20 progress remains readable and unchanged by read-only checks.

Reference for Chapter 20 behavior: [Kubernetes ConfigMaps](https://kubernetes.io/docs/concepts/configuration/configmap/), [updating configuration via a ConfigMap](https://kubernetes.io/docs/tutorials/configuration/updating-configuration-via-a-configmap/), and [kubectl exec](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_exec/). Checked 2026-11-30.

Reference for Chapter 21 behavior: [Kubernetes Secrets](https://kubernetes.io/docs/concepts/configuration/secret/) and [Service Accounts](https://kubernetes.io/docs/concepts/security/service-accounts/). Checked 2026-11-30.

Reference for Chapter 29 static binding and default StorageClass behavior: [Persistent Volumes](https://kubernetes.io/docs/concepts/storage/persistent-volumes/) and [Storage Classes](https://kubernetes.io/docs/concepts/storage/storage-classes/). Reference for Chapter 38 API lifetimes and CRD fields: [Kubernetes deprecation policy](https://kubernetes.io/docs/reference/deprecation-policy/) and [CustomResourceDefinitions](https://kubernetes.io/docs/tasks/extend-kubernetes/custom-resources/custom-resource-definitions/). Checked 2026-11-30.
