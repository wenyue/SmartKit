---
name: cleanup-worktree
description: Assess or clean linked Git worktrees across a repository, handle one after a merge or abandonment, or dispose of a temporary worktree and its remnants.
---

# Clean Up Worktrees

Use each worktree's purpose and the caller's authority to decide what can safely be removed. A task worktree can hold work awaiting delivery. A disposable worktree belongs to one bounded operation whose creation record and discard grant define what may be lost.

## Identify the scope and inventory

An assessment is read-only. From any checkout, verify the shared Git repository identity and registered worktrees. Use non-writing probes throughout inspection, following `smartkit/core-workspace-policy` for Git status and working-tree diffs. Keep the primary checkout outside the removal set.

Repository cleanup covers every linked worktree, including detached checkouts and work merged manually or in another session. A named target limits cleanup to that worktree. For disposal, follow only the recorded attempt, checking its path, registration and temporary branch independently even after partial creation or removal. Preserve any target whose purpose or ownership is uncertain.

For each selected checkout, identify its physical path, branch or detached HEAD, commit range, staged and unstaged changes, and untracked and ignored contents. Include changes inside nested repositories and locally edited configuration copies. Separate task work from reproducible outputs and unrelated or private files. Identify active users, shared outputs, and any other checkout that depends on a file in this tree, such as a linked configuration file. Account for unique evidence, incomplete operations and working-file transfers awaiting acceptance.

## Decide eligibility by purpose

### Disposable worktree

Confirm the operation has ended and match the inventory against the creation record and the agreed cleanup scope. Verify the repository, physical path, registration, branch, base commit and expected effects. Only items proven to belong to that attempt and covered by its discard grant qualify. Stop on unexpected data or effects, branch movement or uncertain provenance. Preserve colliding paths and recovery evidence.

A failed creation can leave just a branch. Before-and-after evidence must establish that this attempt created it and that it has stayed unmoved. A matching name and commit ID alone cannot prove ownership. Apply only the relevant removal checks below to each eligible remnant and report the outcome. Disposal involves no delivery assessment, remote access or publication.

### Task worktree

For a post-merge handoff, match the caller's path and merge evidence to the current registration. Opening a PR or completing a review round leaves the worktree available for further revisions.

Determine the intended destination and establish current authoritative tips of the repository's existing `main` and `master` branches. Use verified live refs or local refs established as authoritative.

1. **Check delivery.** For a local merge, identify the delivered source revision and verify the accepted result at the intended target using its ref and history, even when the target is a release branch. For a hosted merge, match the merged PR to its repository, base, head and exact delivered changes. Set aside only the changes verified at that destination. Compare everything left, including later commits and working files, against each applicable mainline. Without a verified merge, compare the full change. Ancestry can prove integration. Squash, rebase, cherry-pick or a different implementation can also satisfy the goal. Compare the relevant behavior, code and tests at the identified tips where commit identities differ. A branch name, patch title or partial match cannot establish that every change was delivered.
2. **Identify any remaining objective.** Use the actual diff, commits, issue or review and current mainline to explain the problem the change solves. Count an objective as obsolete only on direct evidence, such as removal of the affected feature or an accepted decision superseding the requirement. Age, merge conflicts and a closed unmerged PR alone do not establish obsolescence. When a worktree contains several goals, account for each.
3. **Decide.** A worktree qualifies for removal when its task work is entirely delivered, already satisfied, empty or demonstrably obsolete. In an authorized cleanup, high-confidence obsolescence warrants direct removal. Keep any worktree with remaining work for PR review, including when the case for obsolescence falls short. If the user instead declares the task abandoned, ask whether to delete its worktree and describe what would be lost. Reuse an explicit discard instruction that already covers those losses.

## Remove eligible worktrees and refs

Assess the actual loss before recommending or carrying out removal. Disposable caches and reproducible outputs can go with the checkout. For every other affected item, establish confirmed delivery, preservation outside the tree, high-confidence obsolescence of its own objective, or specific authority to discard it. Preserve shared outputs, unique evidence, unrelated files and resources another checkout still uses. Keep the source and recovery state of a transfer or interrupted operation until acceptance or recovery is verified.

Bind the authority to discard to the unique commits, local file contents, file types, modes, link targets, and publication or recovery refs it would affect. An uncommitted file can disappear even when its branch survives. If the operation could reach another checkout, record its HEAD and enough of its complete index and working state to verify preservation.

For an authorized removal, work from a surviving checkout. Coordinate with active writers, honor locks and complete project-owned shutdown steps. Immediately before removal, recheck the registration, HEAD, contents, dependent checkouts and evidence for the decision. Reassess material changes and retain the tree if protected items cannot be preserved under the grant. Use the creating host's removal interface for a host-managed tree and ordinary Git worktree removal otherwise. Force requires authority covering the full loss it would cause.

Verify that the physical checkout and its registration are gone and that affected neighboring state is preserved. Remove an owned local branch or recovery ref only with authority for that ref, after confirming no worktree uses it, and conditional on its expected old object ID. Verify each ref removal separately. After a failure or lost response, inspect registrations, paths and refs before retrying only the unfinished operation.

## Put remaining task work in review

A request to clean up and publish worthwhile work authorizes both eligible removals and creation or reuse of PRs, whether for a repository or a named worktree. Reuse any explicit publication authority covering the work. With cleanup authority alone, carry out eligible removals and report PR recommendations locally.

Bind publication to a stable, reviewable snapshot. Coordinate with active writers before preparing commits or changing their branch or index. Leave in-progress edits, interrupted operations and transfers awaiting acceptance intact. If the grant covers an independently reviewable commit, publish that exact scope without disturbing work in progress and report the remaining work separately. Otherwise retain the tree and report what must finish before publication. For stable uncommitted work or a detached HEAD, prepare a reviewable branch and commits containing only attributable changes within the granted Git operations. Keep private material and unrelated work local.

Immediately before publication, recheck the local snapshot, remote refs and PR state. Reassess any movement affecting scope or destination. Reuse an open or draft PR matching the repository, head, base and remaining objective. Add the assessment while preserving human-authored context and the PR's existing review state. If no PR matches, open one against the intended base, using a draft when the implementation needs replacing.

Explain what problem remains on mainline, whether to reuse, revise or reimplement the change and why, and whether to merge the current implementation. When recommending reimplementation, explain why the goal is still worth pursuing and recommend against merging the current code. Verify the published tip, PR destination, scope and URL. After an interruption, look for an existing push or PR before retrying. Keep the worktree available for revisions.

## Report each result

Report each selected worktree or partial attempt with its path, branch or HEAD, purpose, disposition, decisive evidence, actual results and any remnants. Include a verified PR URL when applicable. Distinguish a recommendation or pending authorization from a completed operation. If a required ref, host, permission or other prerequisite cannot be obtained, preserve affected work, name the failed check or operation and the next action, and continue with independent worktrees.
