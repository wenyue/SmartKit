# Preparing a PR Review

## Reuse an existing workspace and fast-forward

In this fictional PR review, `/work/app` is on `main`. The only verified worktree for the PR is `/work/app/.worktrees/export-review`. Its local branch `codex/export-review` tracks `contributor/feature/export`, and `contributor` identifies the verified source fork. The worktree is at `b1ce402`, a strict ancestor of the pinned PR head `38bf06d`.

The local index has edits to `notes.md`, and that file also has additional unstaged edits. The incoming changes affect `src/export.ts` only. With no conflicting or running Git operation and preservation established, disclose the path, tracking alias, commits, and both layers of edits. Fast-forward without an alignment question. Confirm the tip and the two layers of edits, refresh PR and Viewed evidence, and begin review with live links to that worktree.

## Ask when an update cannot preserve local work

If the same worktree instead has local staged and unstaged edits to `src/export.ts` and the incoming changes would replace them, leave the worktree intact. Explain which edits prevent the update and ask whether to review the fixed Snapshot or use another verified workspace if one is available.

## When the Viewed filter is unavailable

The fixed comparison is available, but authorized acquisition cannot establish complete Viewed states and needs no further user facts. Ask whether to review all otherwise eligible non-test files. If the user keeps the filter, preserve the fixed comparison and leave the filtered review pending until complete Viewed evidence is available.
