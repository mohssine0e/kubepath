# Kubepath content audit

Snapshot: 2026-11-30, after the Chapter 20/21 pilot. Read with [the improvement tracker](../KUBEPATH_IMPROVEMENT_PLAN.md). The audit is from YAML and grader inspection; a real cluster trial remains necessary before calling a scenario verified.

## Inventory

- 38 chapters, 113 concepts, 113 command practices, 76 scenarios.
- Original quizzes had 293 questions. Chapters 20 and 21 now have two additional transfer questions each, giving 297 total. Most chapters have eight questions; chapters 1–3 and some later chapters have six or seven.
- Every command challenge has full alternative commands. The grader previously accepted a short `expected_contains` fragment for 56 items; it now checks whole commands. Equivalent answers absent from the alternatives still need a chapter-by-chapter review.
- Every chapter has concept key points. Chapters 20 and 21 have authored summaries; other recaps currently select one key point per concept.

## Scenario validation blockers

The following 19 scenarios have a missing positive outcome check, shell syntax in a validator that executes argument arrays, or both. A successful check must demonstrate the intended fixed state, not merely run `kubectl` successfully.

Static grader repairs are now drafted for chapter 8 `scenario-01` and the endpoint scenarios in chapters 10, 15, 16 and 17. They require the target Pod to run or the target Service to have a real endpoint address. These five remain open until tested on a disposable cluster; the table records their original failure mode.
Chapter 27 `scenario-01` now requires a successful write inside the Pod. Chapter 31 `scenario-01` accepts either a changed `maxSurge` or `maxUnavailable`. These also await a disposable-cluster trial.

| Chapter | Scenario | Current issue | Repair direction |
|---|---|---|---|
| 8 | scenario-01 | Global `get pods` plus negative text can pass for the wrong Pod | Check `stuck-init` Ready and the init container termination state |
| 10 | scenario-01 | Endpoint command only excludes `<none>` | Require a real endpoint address for `my-service` |
| 15 | scenario-01 | Endpoint command only excludes `<none>` | Require a real endpoint address for `my-svc` |
| 16 | scenario-01 | Endpoint command only excludes `<none>` | Require a real endpoint address for `web-np` |
| 17 | scenario-02 | Endpoint command only excludes `<none>` | Require a real endpoint address for `api-svc` |
| 26 | scenario-01 | Empty expected output; starter may be rejected by LimitRange | Make setup deployable, then require an admitted Pod with CPU limit in range |
| 26 | scenario-02 | Empty expected output; quota change alone may not solve workload | Require the intended Pod to run within quota |
| 27 | scenario-01 | Validator contains `2>&1 || echo` and cannot prove write access | Use a successful write test inside the Pod with a disposable path |
| 29 | scenario-01 | Empty expected output | Require a named StorageClass and Bound PVC |
| 29 | scenario-02 | Shell fallback and empty expectation | Require the target PVC to bind to an existing StorageClass |
| 31 | scenario-01 | Empty expected output | Check changed rollout settings and healthy replicas |
| 32 | scenario-01 | Comments-only starter and `helm list || echo` | Provide a reproducible local Helm fixture and check workload health |
| 32 | scenario-02 | Comments-only starter and `helm list || echo` | Provide a reproducible release history and verify active revision |
| 35 | scenario-01 | Empty expected output | Check probe delay or startup probe and observed healthy Pod |
| 36 | scenario-01 | Empty expected output | Check timeout threshold and healthy Pod |
| 37 | scenario-01 | `logs || echo` reports success without diagnosis | Ask for the actual cause and supporting log line |
| 37 | scenario-02 | Pipe to `grep` cannot run in argument-array validator | Require a structured memory limit and an evidence-based diagnosis |
| 38 | scenario-01 | Deprecated API starter may fail to deploy; `|| echo` masks failure | Use editable manifest fixture and check `apps/v1` deployment |
| 38 | scenario-02 | CRD prerequisite unclear; `|| echo` masks absence | Make CRD optional or provide a local CRD fixture and require a valid resource |

Chapter 20 `scenario-02` is the first repaired example: a Deployment-based task with a composite check for both ConfigMap and running Pod values. Its `scenario-01` now benefits from correct JSONPath quote parsing. Chapter 21's Secret and ServiceAccount explanation was updated against current Kubernetes documentation.

## Next content pass

1. Fix the 19 blockers with starter, wrong, and solution checks on a disposable cluster; keep scenario IDs stable.
2. Audit the remaining 57 scenario outcomes for false passes, hidden prerequisites and cleanup behavior.
3. Map each question to a written chapter objective. Add transfer items only where they test a new decision or diagnosis.
4. Test the chapter 20 and 21 learner journeys, including intentional wrong answers and an interrupted quiz.
