---
name: cleanup-worktree
description: Assess or clean linked Git worktrees across a repository, or handle one worktree after a merge or when its task is abandoned.
---

# Clean Up Worktrees

Find which work has reached its destination, which goals have expired, and which changes still deserve review. Decide from the repository and the PR host so the same procedure works after a merge in another session.

## Set the scope

From any checkout, use Git's shared repository identity and registered worktree list. A repository cleanup covers every linked worktree, including detached ones. A named worktree limits the scope to that checkout. When an Agent completes a requested merge, run cleanup for the merged task's worktree. Keep the primary checkout outside the removal set. Opening a PR or completing a review round leaves its worktree available for further revisions.

An assessment is read-only. A request to clean up the repository and publish worthwhile work authorizes both removal of eligible trees and creation or reuse of PRs. The same choices apply to a named worktree. If cleanup was requested without authority to publish, carry out eligible removals and report the PR recommendations locally. Reuse any explicit publication authority already covering the work.

## Account for all the work

For each registration, identify its physical path, branch or detached HEAD, commit range, staged and unstaged changes, and untracked and ignored contents. Separate task work from reproducible outputs and from unrelated or private local material. Identify active uses, incomplete operations and recovery evidence, including a working-file transfer awaiting acceptance. Determine the intended destination and establish current authoritative tips of the repository's existing `main` and `master` branches. Use verified live refs or local refs established as authoritative.

1. **Check delivery.** Match a merged PR to its repository, base, head and exact delivered changes. Set aside the covered work and assess everything left, including commits and working files added after the merge. For work without a matching merge, compare the full change against each applicable mainline. Ancestry can prove integration. Squash, rebase, cherry-pick or a different implementation can also satisfy the goal. Compare the relevant behavior, code and tests at the identified tips where commit identities differ. A branch name, patch title or partial match cannot establish that every change was delivered.
2. **Identify any remaining objective.** Use the actual diff, commits, issue or review and current mainline to explain the problem the change solves. Count an objective as obsolete only on direct evidence, such as removal of the affected feature or an accepted decision superseding the requirement. Age, merge conflicts and a closed unmerged PR alone do not establish obsolescence. When a worktree contains several goals, account for each.
3. **Decide.** Remove a worktree whose task work is entirely delivered, already satisfied, empty or demonstrably obsolete. In an authorized cleanup, high-confidence obsolescence warrants direct removal. Keep any worktree with remaining work for PR review, including when the case for obsolescence falls short. If the user instead declares the task abandoned, ask whether to delete its worktree and describe what would be lost. Reuse an explicit discard instruction that already covers those losses.

## Put remaining work in review

Bind publication to a stable, reviewable snapshot. Coordinate with active writers before preparing commits or changing their branch or index. Leave in-progress edits, interrupted operations and transfers awaiting acceptance intact. If the grant covers an independently reviewable commit, publish that exact scope without disturbing work in progress and report the remaining work separately. Otherwise retain the tree and report what must finish before publication. For stable uncommitted work or a detached HEAD, prepare a reviewable branch and commits containing only attributable changes within the granted Git operations. Keep private material and unrelated work local.

Immediately before publication, recheck the local snapshot, remote refs and PR state. Reassess any movement affecting scope or destination. Reuse an open or draft PR matching the repository, head, base and remaining objective. Add the assessment while preserving human-authored context and the PR's existing review state. If no PR matches, open one against the intended base, using a draft when the implementation needs replacing.

Explain what problem remains on mainline, whether to reuse, revise or reimplement the change and why, and whether to merge the current implementation. When recommending reimplementation, explain why the goal is still worth pursuing and recommend against merging the current code. Verify the published tip, PR destination, scope and URL. After an interruption, look for an existing push or PR before retrying. Keep the worktree available for revisions.

## Carry out and report the decision

Use the [removal procedure](references/remove-worktree.md) to assess the actual loss and, in execution mode, remove each eligible checkout. Report one entry per selected worktree with its path, branch or HEAD, objective, disposition, decisive evidence, and actual result, including a verified PR URL when applicable. Distinguish a recommendation or pending authorization from a completed operation. If a required ref, host, permission or other prerequisite cannot be obtained, preserve affected work, name the failed check or operation and the next action, and continue with independent worktrees.
