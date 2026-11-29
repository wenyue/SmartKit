# Preparation

Read for PR or remote-aligned branch review and for local branch review that needs a display-workspace choice. This guide owns source and version evidence, PR Viewed filtering, workspace routes, and verified display context. The Skill entry owns ordinary review and user decisions.

## Establish the comparison

### Branch without a PR

Use read-only Git to establish repository identity, branch, tip, comparison base, and checkout/worktree state. For remote alignment, verify the authoritative remote and ref from an explicit choice or reliable repository evidence. Ask for the specific user-owned fact if the required remote, ref, or base remains ambiguous. Use the workspace inspection and choice guidance below for any required alignment or display workspace. Keep the branch scope unless the user explicitly selects a different comparison.

### Pull request

Verify the PR host, owning repository and number, source repository/fork and branch, and base/head from authoritative PR evidence. Preserve any selected historical version. Local tracking establishes a workspace relationship, while the PR metadata establishes the current PR version.

To apply the Viewed filter, obtain complete file states for the authenticated viewer with unchanged base/head across all pages. For a current `github.com` PR, run `snapshot` from the loaded Skill with a new private evidence directory outside the worktree. The bundled route uses authenticated GitHub access. Use another authorized interface only when it can establish the required PR and file-state evidence for the selected host and version.

```text
python "<skill-root>/scripts/complete_review.py" snapshot --pull-request owner/repo --number 123 --state "/private/viewed-snapshot"
```

Select `UNVIEWED` and `DISMISSED` paths from evidence for the selected version, including for historical comparisons. With `snapshot.json`, match its viewer and base/head to the intended review before using `candidate_paths`. Approval, comments, and earlier chat display cannot establish file states.

If the user asks to include viewed files, select all paths from the verified comparison. A matching current `snapshot.json` supplies these paths in the full `files` map. Apply the project's test-file exclusions with or without the Viewed filter.

If complete Viewed filtering remains unavailable after authorized acquisition, first ask directly for any genuinely needed user fact. Otherwise, when fixed comparison evidence is ready, ask directly whether the user wants to review all otherwise eligible files without the Viewed filter. Proceed with that broader scope only after an explicit choice; never fabricate historical or current Viewed states.

An independently verified fixed PR comparison needs the PR identity, selected base/head and scope, and complete before/after content. When using Snapshot, resolve any remaining filter and content evidence. Local display has its own requirements. For `local_web` Snapshot display, verify the exact Git worktree root and the pinned objects needed to reconstruct both sides, including renamed paths and genuine absences. Request `view="snapshot"` and check that it displays the fixed diff. Even a successful command can return a URL to a diagnostic page. Preserve the fixed evidence and follow the entry's display procedure when the local comparison cannot be rendered.

## Inspect workspaces for the selected task

For work that depends on a checkout, inspect even an apparently matching one. Use the branch-only Git route above or, for a supported `github.com` PR, resolve `local_web` from loaded SmartKit resources:

```text
python "<local_web>" --help
python "<local_web>" diff --inspect --input "<context.json>"
```

Supply verified PR context to `local_web`. Read `current` and `worktrees` and interpret `repository_status`, `branch_status`, and version `status` independently. Check current repository identity even when no alternatives are listed. Equal commits do not establish branch identity; related repositories do not establish source-branch identity. Inspection does not fetch, check out, or synchronize. Where the bundled inspection is unavailable, use read-only evidence from Git and the verified PR source to establish the same facts before offering a dependent route.

Retain path, repository relationship, branch, commit, and all staged/unstaged/untracked/conflicted `changes`, including partial staging and rename sources. An inventory records observed state. Establish preservation separately and keep unknown state visible. Explain the relevant paths and preservation effects to the user.

1. Establish whether the checkout belongs to the selected repository. For PRs, check its relationship to the PR owner and verified source repository. Preserve unrelated workspaces.
2. Verify the selected branch and its source. For a PR tracking alias, confirm its actual tracking remote resolves to the source repository and its merge ref to the source branch. Disclose the verified alias. A different branch or detached HEAD is ineligible for default reuse even at the target commit. Respect existing source-branch checkout ownership.
3. Compare the selected corresponding branch/workspace HEAD with target. A match needs no synchronization question; disclose dirty live contents. For ahead/diverged plans identify local and distinct target commits and preserve work/history.

Differing live links require verified fixed evidence and explicit disclosure. The pinned comparison still governs assessment and Viewed eligibility.

## Choose a workspace route for the actual task

Honor an explicit viable workspace, alignment, or display choice. Keep historical comparisons fixed. Preserve choices across replies until changed facts or requirements affect them. For a current PR, selecting a workspace alone leaves alignment to the default below. A choice to keep a differing live workspace or use Snapshot controls its own display and alignment.

### Default for a current PR

Reuse a previously selected verified workspace first. Otherwise reuse the current checkout if it is a verified match for the PR source, then the sole verified match among registered worktrees. Disclose the path and branch mapping, including any tracking alias, before proceeding. An explicit request to review a current PR with this Skill includes this default preparation. Follow applicable project and Harness permissions. Obtain the user’s explicit choice for creating a branch or worktree, switching branches, and the workspace decisions below.

If no worktree matches, use the independently verified fixed Snapshot when read-only review suffices. When a live worktree is required, explain the missing prerequisite or the choice that can establish it. For a selected matching worktree that needs the pinned PR head to classify its version, obtain that commit through an authorized fetch from the verified source and re-inspect. Keep the authoritative PR metadata as the target.

- If the selected workspace is at the pinned PR head, begin review. Disclose dirty live contents.
- If it is behind, fast-forward it before beginning review once preservation is established.
- If the selected worktree is ahead, or its relationship to the pinned head remains unknown after authorized evidence collection, keep the local branch in place. Use the independently verified fixed Snapshot when read-only review suffices and explain why the display is fixed. If the task requires live display, report the specific unresolved prerequisite or choice.
- Ask for a workspace decision when verified candidates remain ambiguous, the selected branch diverges, or preservation cannot be established for the needed update. If a required live workspace is unresolved, explain the specific choice needed to establish it. Investigate missing facts first and report an unavailable prerequisite directly when the user has no decision to make.

### Fast-forward safely

Confirm the local tip is a strict ancestor of the exact PR head. Check for conflicts or an in-progress Git operation. Compare incoming paths between the tips with existing changes, including both sides of renames, file and directory collisions, and untracked or ignored files at risk. Account for any checkout filters, hooks, and submodule effects that could affect preservation. Record the original tip and sufficient evidence to verify that the contents and staging of local work are preserved. If preservation is unresolved, leave the workspace intact and take the decision route below.

Disclose the path, old and pinned target commits, and what local work the update preserves. Ensure the worktree is available for the operation without concurrent changes. Revalidate the branch, tip, and preservation evidence immediately before running the fast-forward in that exact worktree. Use the pinned commit, disable autostash and ignored-file overwrites, and keep submodule worktrees untouched.

```text
git -C "<worktree>" -c submodule.recurse=false merge --ff-only --no-autostash --no-overwrite-ignore "<pinned-pr-head>"
```

If Git refuses or the operation is interrupted, inspect and report the actual state before proceeding. Retain any partial result for recovery. An alternate synchronization method needs its own authority and preservation plan.

### When a workspace decision remains

Resolve the source and version evidence before offering any route. Describe the competing paths or the exact preservation or history problem. Where the choice is between several verified worktrees, offer their concrete paths directly. Give each viable action once with consecutive letters and the recommendation first. Present a menu only when the user has a route decision to make. These actions prepare the comparison. Delivery and advancement retain their own decisions.

| Action | Applicable route and required disclosure |
| --- | --- |
| **Switch** | Change the current related checkout to the verified source branch using an established preservation plan. Name affected state and commits. A combined synchronization is included only when its exact method and safety are already verified and disclosed. |
| **Sync** | Align a selected corresponding branch/workspace to the exact target using a verified preservation plan. Disclose affected local/target commits and preserved index, worktree, untracked content, and history. |
| **Use** | Select a verified existing workspace. Give its path, repository/source-branch mapping, commit, and preserved changes. A differing live workspace requires independent fixed comparison evidence and explicit disclosure of the version difference. |
| **Create** | Create a clean isolated workspace at the verified immutable target. Name the path, branch, target, and readiness checks. Preserve current workspaces. When the task needs live PR source mapping, establish a feasible plan before offering Create. Use a same-name branch where it will identify the verified source, or disclose the tracking configuration needed to map an alias to that source. |
| **Snapshot** | For a PR with independently verified before/after evidence, review that fixed comparison without changing local work. Editing and local execution need their own ready workspace. |

For branch-only review, an already matching checkout or an explicitly selected viable route can proceed directly. Otherwise, if a safe Switch or Sync and a verified alternative worktree both exist, offer Switch or Sync first, then Use and Create. With no verified alternative, put Create before Switch or Sync. If the current checkout has no safe route, prefer Use and then Create among viable routes. List multiple verified worktrees under Use and ask for a path after Use if it remains ambiguous. Use may include a verified Sync plan with its concrete effects disclosed. A combined Switch and Sync appears once under Switch when the complete operation is verified. A recommendation or sole option still needs the user’s selection. Explain missing prerequisites that rule out a useful route.

After Create is selected, use [create-worktree](../../create-worktree/SKILL.md) with the user's clean choice and immutable base. Use its `ready` or `non-ready` result for creation and environment readiness. On `ready`, apply any tracking change authorized by the selected plan and verify the actual mapping along with the other requirements below. Reuse existing choices and resolve only outstanding decisions. Other synchronization methods, history rewriting, and publication each need their own authority.

## Verify before reviewing

After alignment rerun inspection on the exact path. Verify branch mapping, target commit, and preserved work. For a PR, refresh base/head and applicable Viewed evidence and reassess changed targets before review or links. After interruption inspect actual results before retrying. If a workspace is non-ready or its mapping is unresolved, report the blocker and retain the chosen route and partial state. Pause work that depends on readiness or mapping, including affected edits or local execution. Continue read-only assessment where the selected scope and independently verified evidence support it.

Retain the selected workspace, its verified mapping, the target, and the selected display mode as applicable. Use fixed display for historical PRs and comparisons on the Snapshot route. For PR live links use `view="worktree"` and bind `repo` to the exact workspace verified here, including a verified local alias. If source identity cannot be verified, follow the Snapshot or workspace-decision route above.
