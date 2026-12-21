---
name: create-worktree
description: Choose or create a linked Git worktree when an authorized repository task needs a different workspace.
---

# Create Worktree

Select or create one linked Git worktree, verify its configuration and environment, and return `ready` or `non-ready`. Protect existing work under its original ownership.

## 1. Choose the worktree by purpose

Start from the established need for isolation and the accepted task scope. Use existing choices of source, target, base, and permitted effects. Ask for unresolved required choices or permission, reusing decisions that already cover the operation. Resolve the source checkout, primary project checkout, and physical Git common directory from repository topology; the invoking linked checkout need not be the primary checkout.

Use non-writing probes throughout. For Git status and working-tree diffs, follow `smartkit/core-workspace-policy`.

A supplied Candidate is valid only for its authorized acceptance in a disposable worktree. If its purpose or scope is invalid or unclear, return `non-ready` before creation or reuse. Never fall back to project discovery for a supplied Candidate.

### Disposable worktree

Use this route only for an authorized disposable run with permission to create and clean up its worktree and temporary branch. Choose and explain a fresh private temporary path outside all checkouts and a unique local branch within that authority. Capture the complete source index bytes before the first status or diff probe and include ignored contents in the source snapshot.

Create clean at the recorded source `HEAD` even when local changes exist. Go directly to step 3 without reuse, carry, exclusion edits or background indexing.

### Task worktree

Find existing registered worktrees through the task repository's Git topology, regardless of the invoking directory. Apply `smartkit/core-workspace-policy` to select a matching task worktree, including checking its relationship to the task base. On a match, continue in that directory directly at step 4, preserving inherited and task changes. Return `non-ready` for unresolved evidence. Leave other tasks' worktrees untouched; a continued worktree needs no new transfer.

For a new worktree, resolve the base to an immutable commit and choose the starting state:

| Mode | Starting state and decision |
| --- | --- |
| **Carry** | Default: source `HEAD` plus staged, unstaged, and untracked nonignored changes, preserving the distinction between layers. |
| **Clean** | Explicit choice required: selected base without source changes. |

A different base requires an explicit clean choice or agreed compatible carry semantics. Establish how carried changes apply to that base before proceeding; a base choice alone does not authorize copying changes from another base. A caller that requires only task-owned state may reject inherited work, but that does not authorize dropping it or changing the carry default.

## 2. Plan a new task worktree

### Location

Honor an explicit target path. Otherwise prefer `<primary-project-root>/.worktrees/<task>` and use an existing valid `.worktrees` container. An invalid entry, unsafe physical alias, or tracked-content conflict requires resolution rather than fallback to another location.

When the container is absent and placement is undecided, ask the user to choose between exactly two locations, showing both concrete target paths:

1. `<primary-project-root>/.worktrees/<task>` with local Git exclusion.
2. The plugin's persistent `data/worktrees/<project-id>/<task>` location.

Resolve the plugin data root from authoritative host or configuration inputs. On Codex, SmartKit's convention is `<resolved-codex-configuration-root>/plugins/data/smartkit/worktrees/<project-id>/<task>`. Use `<project-name>-<short-hash-of-canonical-git-common-dir>` for the project ID, so linked worktrees share a location and same-name clones remain distinct. This is SmartKit's convention, not an official host capability. On another host without a known persistent root, obtain that location before offering the second path. Keep worktrees outside versioned plugin caches and Skill installs.

Choose a unique task path and named branch. Verify that the path, branch, and worktree registration are absent; resolve physical paths to avoid aliases and recursive nesting beneath the invoking worktree. Preserve an existing branch rather than repurposing it.

For project placement, verify effective Git exclusion. If necessary, resolve the local `info/exclude` through Git and narrowly add `/.worktrees/`, preserving other bytes and shared `.gitignore`. The placement choice authorizes this local exclusion within the caller's effect constraints. Wait until both placement and carry decisions are settled before changing the container or exclusion.

### Decide what to carry

For **clean**, skip transfer capture, counting, and carry approval. For **carry**, capture staged and unstaged changes separately, including when both affect one path, plus untracked inputs. Preserve contents, additions, deletions, renames, binary files, executable modes, and symlinks. Exclude ignored files, dependency caches, and nested worktrees; route required Agent configuration through configuration preparation below and other necessary omitted inputs through environment preparation. Establish the expected target state before copying, including any agreed cross-base transformation.

Count added plus deleted lines in staged and unstaged deltas and new untracked text. Count each distinct changed path once across all layers; binary changes count as paths without invented line counts.

Before creation or copying, if **lines >= 300 OR paths >= 10**, show the source, target, counts, and carried state, then obtain an explicit carry decision unless that snapshot and target already have one. Disclose unmeasurable items and obtain a decision covering them; they are not zero. Below both thresholds, proceed with default carry and report the counts.

A material change to the reviewed snapshot or target requires a fresh summary and decision. If carry is declined, obtain an explicit clean `HEAD`/base choice or cancel; silence is not approval.

## 3. Create and verify

For either mode, capture the source's `HEAD`, branch, index, working contents, and untracked nonignored state sufficiently to check that creation leaves them unchanged. An unresolved index conflict, in-progress operation, or unsupported file/index semantics stops creation unless the chosen mechanism can faithfully preserve that state.

Keep a creation record for recovery and cleanup. Before acting, record the repository, physical target path, branch ref, registration state, base commit, expected effects and who owns them. Record the invocation and its result, then compare each path, registration and ref with its prior state, including object IDs and evidence of which changes this attempt made. Do this even on failure or interruption. A branch can survive a failed checkout without a registration. A matching name and commit alone cannot prove ownership.

Immediately before creation, recheck the source snapshot, selected base and mode, decisions, and absence of the target path, branch, and registration. Use the host's applicable creation interface or Git with conflict-rejecting semantics. Account for material hooks, filters, and subprocess effects within the permitted operation before running it.

Create at the selected commit. For clean mode, copy no source changes during this transfer; configuration and environment preparation follow under their own accepted scope. For carry mode, reproduce the captured index and working state, including untracked inputs. Keep source bytes, index, `HEAD`, and branch unchanged: stash, commit, reset, and moving source files are not transfer methods.

Verify the registered target path, named branch, and `HEAD` at the chosen base. Compare its index and working state to the expected result, including file contents, types, modes, and staged versus unstaged changes. Compare the target index by semantics, ignoring binary extension metadata. For a disposable run, verify the entire source index byte for byte against the pre-probe snapshot. Confirm that the source stayed unchanged and that container, exclusion, and creation effects match the chosen plan. Drift or an incomplete comparison yields `non-ready`.

On collision, unexpected effects or uncertain isolation, preserve evidence and return `non-ready`.

### Continue safely after interruption

Inspect what actually exists before retrying after interruption or failure. Retain partial paths, branches, registrations, and copied work with enough context to continue safely; do not replay a copy over later changes. Remove partial artifacts only when they belong solely to this attempt, contain no other work, and removal is authorized. Recheck the applicable choices before resuming.

### Start CodeGraph only for a newly created task worktree

Run this step once after verifying creation, even for short tasks. Use the registered physical target as `<target-root>`. Within existing authorization, check for an installed CodeGraph CLI and its target-local database (normally `<target-root>/.codegraph/codegraph.db`, subject to the CLI's data-directory choice). Inspect the local path directly because CodeGraph status can resolve a parent index. Skip initialization if the database exists or any index writes would follow a link or change inherited files or their Git state.

Use the installed CLI's supported noninteractive options to keep generated index files local, Git hooks intact, and the scan within its existing scope. With CodeGraph 1.6.5, set `CODEGRAPH_NO_DOWNLOAD=1` for checks and launch. When creating fresh index metadata, run `codegraph init --local-only --yes "<target-root>"`. If the target already has an index-directory `.gitignore` that keeps generated files ignored and ordinary init preserves it (including the current stock file), use `codegraph init --yes "<target-root>"` to preserve its contents and Git status. Skip when neither mode preserves the verified state. For the init process alone, set `CODEGRAPH_NO_WATCH=0` and `CODEGRAPH_FORCE_WATCH=1` to suppress the hook fallback that `--yes` could otherwise accept.

Launch in a host-supported background job or yielding command session with the target as its working directory. If a scoped background launch is unavailable, skip it. Continue configuration and task work immediately. Retain the launch result and any job handle for the handoff. After an interruption, leave a prior or uncertain launch alone. Neither workspace readiness nor task delivery depends on index completion. While the index is building, busy, unavailable, or failed, use `rg` and direct source inspection.

## 4. Establish configuration and environment readiness

Identify the required instructions, Rules, Skills, custom Agents, MCP declarations and host settings. Check the selected worktree first and preserve usable configuration. If no project configuration is required, report `not-needed`. Choose one preparation source before transferring configuration.

### Supplied Candidate for acceptance

Use the supplied frozen `prepare-worktree-environment` Candidate directly. Verify the complete fingerprint, load the English `SKILL.md` at the exact supplied path and resolve bundled resources and scripts relative to it. Leave live configuration in place without copying or linking it.

Proceed to the host checks below and invoke this exact Candidate during creation. Require `environment-ready` for the verified target. If verification, loading or execution fails, return `non-ready` without substituting another version or cached result.

### Project discovery without a supplied Candidate

In a disposable worktree, use only the project configuration already available there. If required configuration is missing, return `non-ready`. Do not link or copy live configuration or change Git exclusions.

In task worktrees, Git-shared configuration (`local`) arrives through checkout or carry and needs no extra transfer. For task worktrees in `local-only` and `repository` modes, use the accepted, initialized source checkout and follow [Worktree configuration](references/configuration.md) to prepare missing configuration and handle later edits and cleanup of linked or copied configuration. Resolve corresponding project directories through Git topology; the source need not be a physical parent. Keep code and project operations rooted in the selected worktree.

Treat configuration preparation separately from clean or carry transfer, within the caller's accepted permissions. Preserve usable target configuration. Missing required source content, unresolved scope or conflicts, and incomplete preparation yield `non-ready`; retain the worktree and report the needed resolution.

Preparation applies on a newly created worktree's first use, when evidence shows a missing or stale environment prerequisite for the current task, or when the user explicitly requests preparation. Otherwise report `not-needed` and use the existing environment. A linked-worktree location or invalid cached preparation record alone establishes no preparation need.

When preparation applies, discover the selected target’s `prepare-worktree-environment` Skill after configuration is available. Use a still-valid result for that target or invoke the discovered Skill after checking host readiness.

If the Skill is absent, report `not-provided` and skip it; a known indispensable missing input or preparation still prevents readiness. If the absent Skill is indispensable, return `non-ready` and identify project setup as the route to provide it.

### Check the host and run the selected preparation

Make the selected configuration available through the active host's supported loading route. Before environment preparation, verify that required instructions and Skills can be resolved for the target and that settings and capabilities needed for preparation are usable. Reuse still-applicable evidence. Copied files, setup markers, or synchronization receipts alone do not prove activation; a required host reload, trust decision, or unavailable preparation capability yields `non-ready` with its next action. When a task-required capability depends on the project environment being prepared, verify it after preparation, before returning `ready`.

Bind every invocation to the verified physical worktree root within accepted preparation permissions. Mark inherited modifications as protected. Use the Skill’s `environment-ready` or `environment-non-ready` result. A required Skill that is unavailable, or preparation that fails, is interrupted or remains ambiguous yields `non-ready`.

After preparation, verify any remaining task-required host settings and MCP capabilities, including that their project operations target this worktree. Report configuration `ready` only when the required configuration is usable; unresolved activation or a required unavailable capability yields `non-ready` with its next action.

## 5. Verify and hand off the result

Recheck source preservation, target identity and expected state after the assessments and any preparation, accounting for authorized changes. Return `ready` only when creation or reuse is verified, existing work is preserved, configuration status is `ready` or `not-needed`, environment status is `environment-ready`, `not-needed`, or `not-provided`, and no unresolved choice, unauthorized effect, or indispensable prerequisite remains. Otherwise return `non-ready` and preserve the workspace and partial state for safe continuation.

Give the caller a concise readiness handoff:

- Status, target path, branch, immutable base, and current `HEAD`.
- Whether the worktree was created or reused, its carried/inherited-state summary and any carry decision, configuration source and scope with link/copy provenance and readiness, and environment status.
- For every creation attempt, the creation record with actual effects, ownership and remaining uncertainty. For a supplied Candidate, include its entry, fingerprint, invocation and result.
- For a newly created tree, the observed CodeGraph launch outcome (started, skipped with reason, or failed). Report completion only from a confirmed successful result already available at handoff.
- For `non-ready`, the blocker, retained partial state, and concrete next action.

For later CodeGraph queries in a created or reused worktree, pass its physical root as `projectPath`. Keep supporting observations available; the handoff need not reproduce the full evidence inventory.

Readiness covers the workspace and its preparation, not project health. This Skill runs no project baseline, build, or test checks. The implementation workflow owns those checks and commit decisions; carrying inherited work does not authorize committing it. Before using a returned workspace, recheck its current identity and state and investigate unexpected drift.
