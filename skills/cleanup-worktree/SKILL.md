---
name: cleanup-worktree
description: Assess or clean linked Git worktrees across a repository, or handle one worktree after a merge or when its task is abandoned.
---

# Clean Up Worktrees

Find which work has reached its destination, which goals have expired, and which changes still deserve review. Use Git evidence and, for hosted PRs, the PR host.

## Set the scope

From any checkout, use Git's shared repository identity and registered worktree list. A repository cleanup covers every linked worktree, including detached checkouts and work merged manually or in another session. A named worktree limits the scope to that checkout. For a post-merge handoff, match the caller's path and merge evidence to the currently registered task worktree. Keep the primary checkout outside the removal set. Opening a PR or completing a review round leaves its worktree available for further revisions.

An assessment is read-only. A request to clean up the repository and publish worthwhile work authorizes both removal of eligible trees and creation or reuse of PRs. The same choices apply to a named worktree. If cleanup was requested without authority to publish, carry out eligible removals and report the PR recommendations locally. Reuse any explicit publication authority already covering the work.

After failed or interrupted acceptance worktree creation or removal, check the recorded temporary branch even without a registration. If only the branch remains, apply the ref removal safeguards below only when before-and-after evidence proves this attempt created it and it has stayed unmoved. Name and commit ID alone cannot establish ownership. Preserve colliding paths and uncertain refs.

## Account for all the work

For each selected registration, identify its physical path, branch or detached HEAD, commit range, staged and unstaged changes, and untracked and ignored contents. Include changes inside nested repositories and locally edited configuration copies. Separate task work from reproducible outputs and unrelated or private files. Identify active users, shared outputs, and any other checkout that depends on a file in this tree, such as a linked configuration file. Account for unique evidence, incomplete operations and working-file transfers awaiting acceptance.

**For authorized lifecycle cleanup of a `prepare-worktree-environment` test worktree**, limit disposal to the recorded attempt. Use non-writing probes with `GIT_OPTIONAL_LOCKS=0` for Git inspections. Match the inventory against the recorded repository, physical path, registration, temporary branch, base commit and expected test effects. Only proven test-owned items within the discard grant qualify. After interruption, establish provenance for each remnant independently of its name. Stop and preserve recovery state on unexpected data, effects, branch movement or uncertain ownership. Apply the removal safeguards below to eligible remnants and report the result, skipping delivery assessment, remote access and publication.

Determine the intended destination and establish current authoritative tips of the repository's existing `main` and `master` branches. Use verified live refs or local refs established as authoritative.

1. **Check delivery.** For a local merge, identify the delivered source revision and verify the accepted result at the intended target using its ref and history, even when the target is a release branch. For a hosted merge, match the merged PR to its repository, base, head and exact delivered changes. Set aside only the changes verified at that destination. Compare everything left, including later commits and working files, against each applicable mainline. Without a verified merge, compare the full change. Ancestry can prove integration. Squash, rebase, cherry-pick or a different implementation can also satisfy the goal. Compare the relevant behavior, code and tests at the identified tips where commit identities differ. A branch name, patch title or partial match cannot establish that every change was delivered.
2. **Identify any remaining objective.** Use the actual diff, commits, issue or review and current mainline to explain the problem the change solves. Count an objective as obsolete only on direct evidence, such as removal of the affected feature or an accepted decision superseding the requirement. Age, merge conflicts and a closed unmerged PR alone do not establish obsolescence. When a worktree contains several goals, account for each.
3. **Decide.** Remove a worktree whose task work is entirely delivered, already satisfied, empty or demonstrably obsolete. In an authorized cleanup, high-confidence obsolescence warrants direct removal. Keep any worktree with remaining work for PR review, including when the case for obsolescence falls short. If the user instead declares the task abandoned, ask whether to delete its worktree and describe what would be lost. Reuse an explicit discard instruction that already covers those losses.

## Remove an eligible worktree

Assess the actual loss before recommending or carrying out removal. Disposable caches and reproducible outputs can go with the checkout. For every other affected item, establish confirmed delivery, preservation outside the tree, high-confidence obsolescence of its own objective, or specific authority to discard it. Preserve shared outputs, unique evidence, unrelated files and resources another checkout still uses. Keep the source and recovery state of a transfer or interrupted operation until acceptance or recovery is verified.

Bind an explicit discard to the unique commits, local file contents, file types, modes, link targets, and publication or recovery refs it would affect. An uncommitted file can disappear even when its branch survives. If the operation could reach another checkout, record its HEAD and enough of its complete index and working state to verify preservation.

For an authorized removal, work from a surviving checkout. Coordinate with active writers, honor locks and complete project-owned shutdown steps. Immediately before removal, recheck the registration, HEAD, contents, dependent checkouts and evidence for the decision. Reassess material changes and retain the tree if protected items cannot be preserved under the grant. Use the creating host's removal interface for a host-managed tree and ordinary Git worktree removal otherwise. Force requires authority covering the full loss it would cause.

Verify that the physical checkout and its registration are gone and that affected neighboring state is preserved. Remove an owned local branch or recovery ref only with authority for that ref, after confirming no worktree uses it, and conditional on its expected old object ID. Verify each ref removal separately. After a failure or lost response, inspect registrations, paths and refs before retrying only the unfinished operation.

## Put remaining work in review

Bind publication to a stable, reviewable snapshot. Coordinate with active writers before preparing commits or changing their branch or index. Leave in-progress edits, interrupted operations and transfers awaiting acceptance intact. If the grant covers an independently reviewable commit, publish that exact scope without disturbing work in progress and report the remaining work separately. Otherwise retain the tree and report what must finish before publication. For stable uncommitted work or a detached HEAD, prepare a reviewable branch and commits containing only attributable changes within the granted Git operations. Keep private material and unrelated work local.

Immediately before publication, recheck the local snapshot, remote refs and PR state. Reassess any movement affecting scope or destination. Reuse an open or draft PR matching the repository, head, base and remaining objective. Add the assessment while preserving human-authored context and the PR's existing review state. If no PR matches, open one against the intended base, using a draft when the implementation needs replacing.

Explain what problem remains on mainline, whether to reuse, revise or reimplement the change and why, and whether to merge the current implementation. When recommending reimplementation, explain why the goal is still worth pursuing and recommend against merging the current code. Verify the published tip, PR destination, scope and URL. After an interruption, look for an existing push or PR before retrying. Keep the worktree available for revisions.

## Report each result

Report one entry per selected worktree with its path, branch or HEAD, objective, disposition, decisive evidence, and actual result, including a verified PR URL when applicable. Distinguish a recommendation or pending authorization from a completed operation. If a required ref, host, permission or other prerequisite cannot be obtained, preserve affected work, name the failed check or operation and the next action, and continue with independent worktrees.
