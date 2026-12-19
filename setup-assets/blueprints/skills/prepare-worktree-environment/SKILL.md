---
name: prepare-worktree-environment
description: Prepare an already-selected linked Git worktree on first use after creation, when evidence shows a missing or stale environment prerequisite for the current task, or when the user explicitly requests preparation; report environment readiness.
---

# Prepare Worktree Environment

## Purpose and evidence

For an independent request to create or revise `.agents/skills/prepare-worktree-environment/SKILL.md`, use `smartkit:write-rules-and-skills` to produce one target-owned, model-invoked Skill for an Agent preparing the exact linked worktree already selected by its owning workflow. It supplies repository-specific environment preparation and an environment-only result. `smartkit:create-worktree` combines this evidence with current selection and workspace state to decide immediate readiness; it runs no project baseline checks. Later lifecycle owners reconstruct current state and act under their own explicit grants.

Use `name: prepare-worktree-environment` and keep model invocation enabled. Supply [fixed-content.json](fixed-content.json) and this directory's source files to the public writer as fixed-content inputs: the blueprint's `description` is copied unchanged into the target Skill, [target metadata](target/agents/openai.yaml) supplies its six interface fields, and [the icon](target/assets/icon.svg) supplies its packaged asset. Preserve independent metadata fields and valid project additions. The blueprint and these sources work with the writer independently of Setup.

`SKILL.md` owns runtime judgment; repository owners retain commands, dependency inventories, generated mappings, and service configuration. Keep repository-specific selection and preparation details in the body, where the Agent can inspect them after the discovery trigger applies.

Establish the target repository from the accepted request and current evidence. The Author discovers and qualifies relevant target evidence: Rules and Skills, manifests and lock files, toolchain and runtime configuration, owned preparation and generation entry points, CI, required inputs and outputs, credential requirements without secret values, service lifecycles, and functional readiness checks. Reuse qualified caller-supplied evidence and discover missing facts directly; the caller need not prepare an evidence packet. Qualify sources by owner and provenance. Existing text is regression evidence, not design authority; visibility, executability, and write access confer no authority.

Preserve minimum preparation, accepted optional branches, primary-checkout rejection, functional readiness, safe reruns, partial-effect recovery, and bounded reporting. Replace cached recipes with current owner lookup and exact root binding; require pre-authorized effect envelopes and complete post-attempt censuses. Require scripted stable, repeatable preparation as described below, while leaving script shape to project evidence and retiring fixed waits and caller orchestration. At runtime, provisioning, worktree lifecycle, baseline or completed-change verification, implementation, history, integration, cleanup, and Agent synchronization are non-goals; `change-set-verification` owns completed-change verification. Acceptance of the target Skill exercises the lifecycle through its owners without transferring those responsibilities to the environment Skill.

## Refresh focus

Preserve accepted root-identity checks, Git protection, effect boundaries, recovery, and readiness meaning while they remain valid. Revisit the current dependency manifests, lock files, preparation entry points, required generated outputs, and service readiness owners when the environment changes. A new preparation command should update its owner lookup and effects without weakening the surrounding preservation contract.

Explain which evidence distinguishes an already-ready worktree from one needing preparation, and which failed condition prevents readiness. Keep working project-specific optional branches and reasons, refresh obsolete preparation facts in place, and remove superseded recipes instead of accumulating alternatives. Retain unchanged complete content where current evidence supports it.

## Environment contract

### Invocation and evidence reuse

Invoke for a newly created linked worktree's first use, an evidenced missing or stale environment prerequisite for the current task, or an explicit user request to prepare the selected worktree. Ordinary implementation and verification use the existing environment when their prerequisites are satisfied.

A linked-worktree location or an invalid cached preparation record does not by itself establish a preparation need. Changing preparation instructions or scripts may invalidate earlier evidence about them without proving a current environment gap. Within an otherwise warranted invocation, reuse prior evidence only while its root, inputs, preparation sources, selected branches, and observed readiness remain applicable; invalid evidence calls for fresh assessment within that invocation.

### Identity and preservation

The selected root and the caller's authority for its preparation effects are prerequisites. Before mutation, prove the lexical path, effective physical root, registration, repository identity, and Git common directory. Reject the primary checkout and ambiguous, unregistered, or different roots. Resolve commands from current target-owner evidence, binding their working directory or explicit repository argument to that physical root.

The **Git preservation invariant** protects the pre-effect `HEAD`, attachment state, current commit tree, and complete index state; an attached branch's name/ref and target also remain exact. No commit is created; no ref is created, deleted, or retargeted. Capture the baseline before any effect and prove this invariant immediately before and after every attempted effect and at the final census. An effect envelope cannot authorize changing protected Git state. Use non-writing probes throughout, including before the baseline. For Git reads such as `status` and `diff`, set `GIT_OPTIONAL_LOCKS=0` to prevent optional index refreshes.

### Preparation and effects

Establish the minimum preparation required for every supported new worktree, plus only optional, platform, or task branches selected by accepted context. Execute stable, repeatable preparation through the narrowest reliable current project-owned scripts, retaining locked entry points. When no reliable entry exists, the Author supplies the necessary deterministic orchestration under the script contract below. One-off operations may use direct owner-supported commands with an evidenced reason for remaining unscripted. A necessary underlying operation without a supporting target owner requires a stop, not an invented command, dependency, mapping, degraded result, or platform promise.

Before each effect, freeze its owner-backed invocation and **effect envelope**: filesystem targets, durable Git common-state changes, and external or persistent effects, including credential access and services. Bind the caller's authority for each mutation to this worktree. Missing, ambiguous, or unowned authority stops before the effect; preparation may change only authorized state inside its envelopes while preserving the Git invariant.

Permitted preparation consists of selected, evidenced dependency installation, input initialization, owned generation, and required services. A census of the worktree, Git common state, and every effect target brackets each attempt, including unavailable, failed, and interrupted attempts. Attribute every delta to its owner and grant, preserving partial output and process evidence.

A terminating operation needs its owner-declared successful exit; a persistent service needs its declared lifecycle, liveness, and readiness evidence. Long-running operations retain their process and output, with deadlines grounded in declared duration. Lost control or uncertain completion requires observing the original operation and its effects. Retry only after it has ended and its owner supports repetition from the observed partial state; otherwise retain evidence and stop. Wait and reporting intervals establish no completion fact.

Readiness requires current functional evidence for required configuration, outputs, tools, and services. A version probe suffices only when its owner declares it the readiness check. The final census proves every effect within its envelope, every selected branch ready, and Git preservation.

### Results and handoff

The first applicable condition determines the sole environment result and ends the run:

| Result | Discriminator |
| --- | --- |
| `environment-non-ready` | Identity or binding is invalid; necessary evidence, input, command, authority, or readiness is missing or ambiguous; an operation remains failed, interrupted, or uncertain after authorized recovery; an unexpected or out-of-envelope effect appears; Git preservation fails even inside an envelope; or the final census is incomplete. |
| `environment-ready` | Required preparation was already satisfied or completed, including authorized recovery; every selected optional branch is satisfied, every effect is authorized and in-envelope, functional readiness passes, and Git preservation holds. |

Report the root, preparation and optional-branch dispositions, invocations and results, effects, readiness evidence, Git preservation verdict, and work retained by other owners. A non-ready result also names the blocker, retained partial state, recovery condition, and when a fresh invocation is safe. A ready result supplies current environment evidence to its caller. Completed-change verification and authority for later lifecycle effects retain their owners.

## Author boundary

The Author may inspect qualified target evidence, run owner-supported read-only or non-fixing checks, and create or replace the Skill entry, target metadata and icon, and necessary Skill-owned scripts beneath the Candidate root authorized for this request. The target directory is `.agents/skills/prepare-worktree-environment/`, containing `SKILL.md`, `agents/openai.yaml`, `assets/icon.svg`, and any necessary `scripts/` files. No fixed staging directory is required. An authorized in-place upgrade uses the selected project or backup files as the Candidate. Deleting or moving files, changes outside the selected paths, and external effects require separate authority.

Reuse reliable repository-owned preparation scripts. Where qualified evidence establishes stable, repeatable deterministic preparation without a reliable entry, author the smallest script that supplies it. Derive its exact path, target-supported runtime, interface, effect envelope, validation, and retention, update, and removal owner from the accepted task and project evidence. Use the public writer's layout process to freeze exact Candidate paths and create or replace operations before writing. The Author may make these engineering choices within existing authority; the caller need not supply every field. Investigate discoverable facts and report unresolved access, evidence, or authority gaps through the writer.

Document each script's invocation, root binding, inputs and outputs, failure and partial-effect behavior, safe reruns, and functional checks. Keep intent, permission, optional-branch selection, recovery decisions, and interpretation of readiness in `SKILL.md`; scripts carry deterministic execution and probes. Script creation alone is not validation.

## Acceptance for the target Skill

The public writer owns authoring roles, review, Candidate evidence, and terminal results. The following requirements supply task-specific acceptance for the authored target Skill. Each supported runtime input must select exactly one environment result, and every accepted obligation needs evidence. Run every applicable owner-supported deterministic non-fixing check; omitting one requires qualified evidence that it does not apply.

### Select the required evidence

Bind acceptance to the complete frozen Candidate. For every route, use non-writing probes to record the business repository, source state and Candidate fingerprint. Invoke the Candidate against the primary checkout and verify that it returns `environment-non-ready` because of that identity, before any mutation. Establish authority for each preparation effect separately from authority over the worktree.

| Authoring context | Default path to verify |
| --- | --- |
| Full Setup, including unchanged and scriptless Candidates | Run the complete lifecycle below with the scoped authority passed by Setup. |
| Independent authoring with a new or modified preparation script | Run the same lifecycle with explicit agreement on the target, creation and cleanup losses. |
| Other independent authoring | Exercise the Candidate in an authorized representative linked worktree or reuse still-applicable evidence for this fingerprint. |

### Verify the complete lifecycle

1. **Check the inputs.** Verify that the business checkout’s recorded `HEAD` supplies the required project inputs. The Candidate may reside elsewhere. If an essential project change exists only in local edits, leave it in place and report the gap before creation.
2. **Exercise the Candidate.** Ask `smartkit:create-worktree` for a disposable worktree at that commit and supply the frozen `prepare-worktree-environment` entry, resources and fingerprint as the preparation source. Observe actual creation and invocation, with Skill resources resolved from the Candidate and project operations bound to the registered test root. Require functional readiness, `environment-ready` and final `ready` for that root. A mock, syntax check, installed substitute or separate invocation after creation cannot prove this path.
3. **Account for every attempt.** On success, failure or interruption, have resource owners stop test processes and release test resources. Pass the creation record, observed effects and scoped disposal authority to `smartkit:cleanup-worktree`, even if creation only partially succeeded. Verify removal of the test checkout, registration and temporary branch. Preserve shared caches and anything outside the proven test scope.

Stop on failure, interruption, uncertainty or unexpected effects. Keep diagnostics and partial state for recovery and perform only safe, authorized cleanup. Acceptance requires both a successful run and verified cleanup.

### Report coverage and remaining gaps

Record exact invocations, results, pre-effect baselines, functional checks, Git preservation during preparation, lifecycle effects, cleanup and residual state. Verify that the original checkout’s `HEAD`, branch, complete index and tracked, untracked and ignored contents remain unchanged.

Every accepted optional branch with materially distinct behavior, effects, or risk needs its own acceptance or owner-supported deterministic proof of its control path, envelope, preservation, and result. Qualified evidence may share proof across equivalent branches only. Unaccepted or unreachable branches are reported outside the accepted capability; an unproved accepted distinct branch blocks readiness.

Include evidence owners, obligation dispositions, acceptance coverage and effects, Git preservation, excluded or unreachable branches, and untested non-capabilities in the writer's handoff. For unresolved gaps, identify the blocker and boundary, consequence, retained evidence, resolving owner, discovery attempted, and observable condition and authority for continuation; material choices include their alternatives and consequences. The handoff must be independently usable by the caller. Generation and downstream effects remain with their owning workflows and explicit grants.
