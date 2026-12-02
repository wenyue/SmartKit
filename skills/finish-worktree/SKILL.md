---
name: finish-worktree
description: Hand off work from a linked Git worktree when edits are ready for review, a pull request, or an authorized local merge.
---

# Finish Worktree

Finish the current round by reporting where the work stands or delivering it to the user's chosen destination. The implementation workflow owns the content, checks and review. The issue tracker's owner decides when to close records.

## Choose the handoff

Match the work to its repository, registered worktree path, branch and HEAD. Check the task scope, local changes and any interrupted operation. When the request ends at completing edits, report the state a reviewer or a later session needs: the worktree path, branch and commit, relevant uncommitted changes, verification results and outstanding work. Leave the checkout available for the next round.

When delivery is requested, reuse the agreed destination and authorization. Ask if a consequential choice is still open. Read the applicable route before changing state:

| Route | Verified outcome |
| --- | --- |
| [Create a pull request](references/create-pull-request.md) | The intended open PR points at the accepted commit and is available for review and further changes. |
| [Merge locally](references/merge-local.md) | The authorized local target contains the accepted result. |
| [Return for review](references/return-for-review.md) | The target working files contain the combined changes, with its HEAD and complete index preserved for user review. |

Publication, local integration and requested consolidation require [History Preparation](references/history.md). Preserve commits unless the user requests consolidation or project policy requires it. A working-file transfer requires formal review only where the project or caller requires it.

## Verify and report the result

Immediately before a write, refresh the identity, refs, files and host state it depends on. Coordinate writers and stop the affected operation if those facts change. Reuse still-valid checks. Return changed content to the implementation workflow for applicable checks and review.

After a failure or missing response, inspect the actual result before retrying. For example, if the push succeeded and PR creation failed, resume with the PR. Continue only the unfinished part of the selected route under its existing authorization. If an effect cannot be established or an essential capability is unavailable, preserve the working state and recovery evidence and report what would allow continuation.

Report the verified destination and evidence for the route taken, including the source path and commit, target branch or PR URL, checks and any pending review, acceptance or recovery action. An open PR and a working-file transfer are handoffs for review. Report integration only when verified at the target.
