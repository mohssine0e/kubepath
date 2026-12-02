# Kubepath learning and reliability improvement plan

Updated 2026-12-02. This is the tracker for bringing the proven ActionsPath ideas into Kubepath while retaining the concepts → command practice → scenarios → quiz flow and existing chapter numbers. Changes happen in reviewable slices; a checked box requires evidence.

## Baseline and learner data

- Source checkout: upstream `e2e017e`, with local improvements layered on top.
- 38 chapters, 113 concepts, 113 command practices, 76 scenarios, 336 quiz questions. All chapter quizzes have at least eight questions and end with a transfer item.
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
- [x] Audit and repair all 76 scenario validators. Static lint reports zero findings. All 64 YAML starters started and cleaned on an isolated Kind cluster. A delayed broken-state sweep found three more false passes and they were repaired. Every scenario passed starter, wrong-state, intended-solution, and cleanup trials. The final default namespace and PV check found no lab resources left.
  See [the per-scenario audit](docs/CONTENT_AUDIT.md) for IDs and repair direction.
- [x] Add a read-only content audit command. Strict mode now passes static checks for all 38 chapters, including Pod and workload starter API versions and required Pod images. The scan found and repaired three scenarios in chapters 6–7; a Chapter 20 cluster trial found and repaired another invalid Deployment starter.
- [x] Check all authored scenario starters against a disposable cluster. All 64 YAML starters passed real start and cleanup after repairing rejected manifests. A delayed sweep checked that the broken starter did not pass its solution check.
- [x] Require a meaningful learner command for all 113 practice items. Simple commands use an authored prefix; multi-step commands require the displayed sequence. State-changing tasks also check the resulting cluster state where authored. Every practice hint and its grader passed in chapter order on a disposable Kind cluster after repairs to Docker/kubectl output expectations and Pod/Deployment readiness timing. Full Chapter 20 and 21 journeys also passed.
- [x] Prevent duplicate XP from replaying practice and scenario sections by awarding only score improvements. Legacy completed sections are XP locked when replayed.
- [x] Store completed practice item IDs and the current ID so interrupted sessions resume after content reordering. Scenario item indices are already saved, but scenario content changes still need an ID-based migration.
- [x] Keep ten versioned snapshots of earlier valid saves and provide `backups` and guarded `recover` commands. A valid current save cannot be replaced by an older snapshot; damaged files are retained.
- [x] Save scenario checkpoints by stable IDs, with migration for legacy index checkpoints.
- [x] Track learner-created scenario resources for cleanup, refuse preexisting matching resources, and delete dependents before their definitions. The disposable cluster exposed and verified a PVC-before-PV cleanup correction. Manifest setup now runs an appropriate dry run before applying any document, refuses an existing starter resource, and cleans resources reported as newly created if the later apply fails.

## P1: learning and content

- [x] Add authored three-point recaps for all 38 chapters and a read-only `summary` command.
- [x] Rewrite Chapter 20's ConfigMap update scenario to require a real value change in a Deployment Pod; add two transfer quiz questions with retry hints. The starter, original wrong state, ConfigMap-only wrong state, corrected rollout and cleanup passed on a disposable Kind cluster.
- [x] Correct Chapter 21's Secret access model and obsolete automatic ServiceAccount token Secret claim; add an authored recap and two transfer questions. Checked against current Kubernetes Secrets and ServiceAccount documentation.
- [ ] Review each chapter's objectives, prerequisites, worked example, practice, scenarios, quiz and explanation against one another. All chapters now have authored recaps, all scenarios have full cluster trials, and all quizzes end with transfer. An explicit objective-to-item map and learner feedback on difficulty remain.
- [x] End every chapter quiz with a distinct troubleshooting or design transfer question and an authored retry hint. Content lint enforces this structure. The learner difficulty trial remains open below.
- [ ] Make wrong-answer feedback specific without revealing the answer before retry. New transfer items have authored retry hints; older items use their existing hints or a type-specific prompt and show a related concept when matched. Worked explanations appear after a final answer or skip. Older recall items still need authored feedback.
- [x] Add next-day due dates and a `review` command. Normal quiz retries keep weak questions in the bank; correct later recall clears them. Review shows the source chapter recap without changing navigation.
- [x] Suggest a related concept and standalone scenario after a correct review answer. `concept` is read-only; `challenge` uses the existing scenario engine without changing chapter progress or XP. Authors may override the lexical suggestion with explicit IDs.
- [x] Separate chapter completion from skill mastery. New saves record passed/skipped outcomes, and `stats` counts only four passed sections as mastered. Legacy completions remain unverified rather than being called mastered.
- [x] Add optional end-of-module review circuits after validating all 76 scenarios. `module-challenge` runs three or four curated, independent labs from different chapters, with cleanup after each, no XP or chapter-progress changes, and no extra requirement for theory or quizzes. Module references are checked by strict content lint.

## P2: UX and release

- [x] Add a read-only `stats` command for completed, mastered, skipped and legacy chapters plus error-bank size.
- [x] Show due review count in `stats`.
- [x] Show failed quiz retry status and due review count in `list`.
- [x] Remove fixed AI pricing/quota claims. AI requests now receive authored exercise context, not learner command history or command output by default; history remains in local progress for resume and validation.
- [x] Finish terminal and environment audit. Command hints rendered at widths 40 and 80 without errors, quiz pause interruptions checkpoint before exit, scenario start failures offer retry/skip/quit, and the updater skips dirty checkouts. Kind receives the same ready status as Minikube. Every practice item passed in sequence on disposable Kind. Chapter 1 completed end to end in theory mode with an unreachable kubeconfig: practice and scenarios were skipped, quiz passed, and no cluster setup prompt appeared.
- [x] Complete the local install gate. All 665 tests passed, strict content lint found zero issues, and the wheel contains all 38 chapters and its Helm fixture. Chapters 20 and 21 passed full isolated journeys. The Python 3.14 environment uses the rebuilt local wheel; installed `stats`, `summary`, `concept`, `challenge`, and `module-challenge` smoke checks passed from outside the checkout. The real progress file's SHA-256 matched its pre-upgrade backup after the latest installation.

## Current slice acceptance

1. A wrong answer followed by a correct retry earns no first-try points; a failed quiz leaves the chapter at quiz and can be retried.
2. A saved quiz resumes the same questions, including the same error-bank positions.
3. `exec` alone cannot answer Chapter 20's command question.
4. Chapter 20 scenario 2 fails when only the ConfigMap changed and passes only when both ConfigMap and running Deployment Pod expose `debug`. Verified on the disposable cluster.
5. Existing chapter 20 progress remains readable and unchanged by read-only checks.
6. All 38 recaps and all 38 final transfer items parse and pass static content lint. Their actual difficulty still needs learner feedback.
7. The installed Python 3.14 CLI reads the existing progress location. Its package and the learner save were backed up before installation; no live progress reset was used.

Reference for Chapter 20 behavior: [Kubernetes ConfigMaps](https://kubernetes.io/docs/concepts/configuration/configmap/), [updating configuration via a ConfigMap](https://kubernetes.io/docs/tutorials/configuration/updating-configuration-via-a-configmap/), and [kubectl exec](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_exec/). Checked 2026-11-30.

Reference for Chapter 21 behavior: [Kubernetes Secrets](https://kubernetes.io/docs/concepts/configuration/secret/) and [Service Accounts](https://kubernetes.io/docs/concepts/security/service-accounts/). Checked 2026-11-30.

Reference for Chapter 29 static binding and default StorageClass behavior: [Persistent Volumes](https://kubernetes.io/docs/concepts/storage/persistent-volumes/) and [Storage Classes](https://kubernetes.io/docs/concepts/storage/storage-classes/). Reference for Chapter 38 API lifetimes and CRD fields: [Kubernetes deprecation policy](https://kubernetes.io/docs/reference/deprecation-policy/) and [CustomResourceDefinitions](https://kubernetes.io/docs/tasks/extend-kubernetes/custom-resources/custom-resource-definitions/). Checked 2026-11-30.
