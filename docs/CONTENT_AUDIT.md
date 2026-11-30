# Kubepath content audit

Snapshot: 2026-11-30, after the static scenario repair pass. Read with [the improvement tracker](../KUBEPATH_IMPROVEMENT_PLAN.md). `python -m kubepath.content.quality --strict` reports zero static findings. A real disposable-cluster trial remains necessary before calling a scenario verified.

## Inventory

- 38 chapters, 113 concepts, 113 command practices, 76 scenarios.
- Original quizzes had 293 questions. Chapters 20 and 21 now have two additional transfer questions each, giving 297 total. Most chapters have eight questions; chapters 1–3 and some later chapters have six or seven.
- Every command challenge has full alternative commands. The grader previously accepted a short `expected_contains` fragment for 56 items; it now checks whole commands. Equivalent answers absent from the alternatives still need a chapter-by-chapter review.
- Every chapter has concept key points. Chapters 20 and 21 have authored summaries; other recaps currently select one key point per concept.

## Scenario validation blockers

The following 19 scenarios have a missing positive outcome check, shell syntax in a validator that executes argument arrays, or both. A successful check must demonstrate the intended fixed state, not merely run `kubectl` successfully.

All 19 have static repairs. Endpoint checks require a real address; Chapters 26 and 29 have deployable starters and explicit repair states; Chapters 32 and 37 check Helm revision or command evidence; Chapter 38 no longer tries to deploy removed APIs or an unavailable cert-manager resource. The table records the original defect. Static checks cannot prove cluster deployability, learner flow, or cleanup safety.

The broader manifest scan also found three exercises outside that list: Chapter 6 `scenario-02` and Chapter 7 `scenario-01`/`scenario-02` used Pod starters that Kubernetes would reject before the learner could repair them. They now present the rejected manifest in the lesson and ask the learner to apply a corrected Pod. Static lint checks Pod API versions and container images so these defects do not return.

| Chapter | Scenario | Original defect | Draft repair |
|---|---|---|---|
| 8 | scenario-01 | Global `get pods` plus negative text can pass for the wrong Pod | Check `stuck-init` Ready and the init container termination state |
| 10 | scenario-01 | Endpoint command only excludes `<none>` | Require a real endpoint address for `my-service` |
| 15 | scenario-01 | Endpoint command only excludes `<none>` | Require a real endpoint address for `my-svc` |
| 16 | scenario-01 | Endpoint command only excludes `<none>` | Require a real endpoint address for `web-np` |
| 17 | scenario-02 | Endpoint command only excludes `<none>` | Require a real endpoint address for `api-svc` |
| 26 | scenario-01 | Empty expected output; starter may be rejected by LimitRange | Start with LimitRange, require raised max and admitted Pod |
| 26 | scenario-02 | Empty expected output; quota change alone may not solve workload | Require raised quota and the extra Pod |
| 27 | scenario-01 | Validator contains `2>&1 || echo` and cannot prove write access | Use a successful write test inside the Pod with a disposable path |
| 29 | scenario-01 | Empty expected output; default class varies by cluster | Require an explicit no-class PVC to bind to a learner-created static PV |
| 29 | scenario-02 | Shell fallback and empty expectation | Start with a wrong-class PVC and matching static PV; require corrected Bound PVC |
| 31 | scenario-01 | Empty expected output | Check changed rollout settings and healthy replicas |
| 32 | scenario-01 | Comments-only starter and `helm list || echo` | Bundle local chart, install broken release, require Helm upgrade and healthy image |
| 32 | scenario-02 | Comments-only starter and `helm list || echo` | Create two revisions, require rollback and healthy image |
| 35 | scenario-01 | Empty expected output | Check probe delay or startup probe and observed healthy Pod |
| 36 | scenario-01 | Empty expected output | Check timeout threshold and healthy Pod |
| 37 | scenario-01 | `logs || echo` reports success without diagnosis | Require successful `kubectl logs` evidence with the actual error line |
| 37 | scenario-02 | Pipe to `grep` cannot run in argument-array validator | Require successful `kubectl describe` evidence with the memory limit |
| 38 | scenario-01 | Deprecated API starter may fail to deploy; `|| echo` masks failure | Start without invalid resource; require an `apps/v1` Deployment with matching selector |
| 38 | scenario-02 | CRD prerequisite unclear; `|| echo` masks absence | Use built-in CRD schema discovery; require group and version evidence |

Chapter 20 `scenario-02` is the first repaired example: a Deployment-based task with a composite check for both ConfigMap and running Pod values. Its `scenario-01` now benefits from correct JSONPath quote parsing. Chapter 21's Secret and ServiceAccount explanation was updated against current Kubernetes documentation.

## Next content pass

1. Verify all 19 repairs with starter, wrong, and solution checks on a disposable cluster; keep scenario IDs stable.
2. Audit the remaining 57 scenario outcomes for false passes, hidden prerequisites and cleanup behavior.
3. Map each question to a written chapter objective. Add transfer items only where they test a new decision or diagnosis.
4. Test the chapter 20 and 21 learner journeys, including intentional wrong answers and an interrupted quiz.
