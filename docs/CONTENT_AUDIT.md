# Kubepath content audit

Snapshot: 2026-12-02, after the full disposable-cluster trial. Read with [the improvement tracker](../KUBEPATH_IMPROVEMENT_PLAN.md). `python -m kubepath.content.quality --strict` reports zero static findings. Cluster work used a separate Kind context, never the learner's `tp-k8s` cluster.

## Inventory

- 38 chapters, 113 concepts, 113 command practices, 76 scenarios.
- 64 scenarios have authored YAML starters. All 64 started and cleaned up on the disposable Kind cluster. The other 12 start without a YAML manifest, including investigations and Helm fixtures.
- The course has 336 quiz questions. Every chapter has a final, tagged transfer question with a specific retry hint. These additions need a learner difficulty trial.
- Every command challenge has full alternative commands. The grader rejects fragments when full alternatives exist. Equivalent answers absent from the alternatives still need a chapter-by-chapter review.
- Every chapter now has an authored three-point recap. The 113 command-practice items require the taught command or its authored prefix; unrelated output cannot satisfy the command gate. Cluster state checks supplement output checks where authored.

## Scenario validation blockers

The following 19 scenarios have a missing positive outcome check, shell syntax in a validator that executes argument arrays, or both. A successful check must demonstrate the intended fixed state, not merely run `kubectl` successfully.

All 19 have static repairs. Endpoint checks require a real address; Chapters 26 and 29 have deployable starters and explicit repair states; Chapters 32 and 37 check Helm revision or command evidence; Chapter 38 no longer tries to deploy removed APIs or an unavailable cert-manager resource. The table records the original defect. Static checks cannot prove cluster deployability, learner flow, or cleanup safety.

The broader manifest scan also found three exercises outside that list: Chapter 6 `scenario-02` and Chapter 7 `scenario-01`/`scenario-02` used Pod starters that Kubernetes would reject before the learner could repair them. They now present the rejected manifest in the lesson and ask the learner to apply a corrected Pod. Static lint checks Pod API versions and container images so these defects do not return.

On isolated Kind clusters, all 76 scenarios passed starter, initial-state rejection, intended solution, and cleanup checks. This includes the original ten in chapters 12, 17, 20, 26, 29, 32, and 38; the 15 first repair trials; three delayed-state repairs; four no-manifest diagnostics in chapters 1–2; and the 44 remaining scenarios in later batches. All 64 YAML starters also passed a delayed broken-state sweep; the three false passes it found were repaired and retested. The final cleanup check found no lab resources left in the default namespace or PersistentVolumes. Chapter 17 required a successful full-name DNS lookup from the app Pod. Chapter 20 rejected a ConfigMap-only change and passed after the Deployment restarted. Chapter 29 exposed a PVC-before-PV cleanup correction. Chapter 32 uses a smaller nginx image for the Helm rollout lab.

The later trials found and repaired further content defects: a private-registry lab that accepted a public image, a DNS lookup that returned NXDOMAIN with the short name in BusyBox, a rollback lab with no previous revision, a Service patch that left a stale selector key, an Ingress lab that required a minikube-specific controller, and weak checks that accepted a running Pod without its intended ConfigMap, Secret, or ServiceAccount wiring. Policy labs that validate configuration now say explicitly when live traffic enforcement needs a capable networking plugin.

An invalid later document in a multi-resource starter can leave earlier resources behind when `kubectl apply` partially succeeds. Scenario deployment now checks manifests before applying, refuses an already existing starter, and cleans resources reported as newly created if the later apply fails. Most starters use a server dry run. Starters that create a Namespace or ServiceAccount alongside dependent resources use a client dry run because server dry run processes those documents independently. The sweep also found that Chapter 12's mismatched Deployment was rejected before the lesson could begin; it now asks the learner to apply a corrected Deployment. Chapter 17's namespace was declared after its resources and is now first.

Chapter 32 command practice uses the bundled local chart. Its three exercises inspect values, lint the chart, and render a value override. Across the course, command practice checks the submitted command before output, with independent cluster checks for exercises that require a created or changed resource. The Chapter 20 and 21 full journeys passed all four stages on isolated progress and Kind. A later chapter-order sweep executed and graded all 113 displayed practice commands on a separate disposable Kind cluster. It found 11 initial failures in nine chapters. Chapters 9, 12, 13, 23, 24, 27, and 37 needed waits for new Pods or Deployment replicas; Chapters 5 and 33 depended on CLI column headers that changed. All nine chapters passed their full practice sequences on rerun, and the final audit reported zero failures. The Docker image exercise now explains that a local Docker image is not automatically present on a Kind node; the [Kind image loading guide](https://kind.sigs.k8s.io/docs/user/quick-start/#loading-an-image-into-your-cluster) describes the explicit load step.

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

1. Map each question to a chapter objective and review the new transfer items with a learner. Revise questions that are too obvious, ambiguous, or unrelated to the lesson.
2. Run a learner difficulty trial on the transfer questions and revise items that feel too obvious or unclear.
3. Author more targeted retry hints for the older recall questions. The current fallback gives the question type and a related concept when one matches, while the new transfer items have authored hints.
