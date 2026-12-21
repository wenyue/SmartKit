# Workspace Policy

Preserve pre-existing staged, unstaged, and untracked changes in the current checkout and every linked worktree. Task edits may share a file with existing changes when you can distinguish the edits and verify that the existing work survives. If no safe way to proceed exists, stop and ask for direction.

## Choose and agree on the checkout

Use the current checkout unless preserving existing work, parallel work, the user, the Harness, or an applicable Skill requires isolation. Read-only inspection and remote-only PR operations normally need no new checkout. When isolation is needed, use `smartkit:create-worktree` to select or create the worktree and establish readiness.

From any current directory, reuse an existing registered worktree that clearly matches the authorized task or its PR. Verify its physical path, repository, checked-out branch, `HEAD`, and staged, unstaged, and untracked changes. If those facts show it is suitable and existing work can be preserved, use its directory for the task without asking again. This changes where commands run, not the checked-out branch or the task's authority. Ask only about unresolved ownership, target, or preservation conflicts.

Explain the planned operations, concrete target path and branch as applicable, and effects on existing work before creating a worktree or branch, switching an existing checkout to another branch, or repurposing a worktree for a different task. Obtain the user's explicit agreement to the operations and target. Reuse a direct user instruction or choice in the conversation that already covers them, including one made through another Skill. One choice can cover both a worktree and its branch. General permission to implement is insufficient.

- **Task worktree.** Prefer a compatible existing task worktree. Weigh the benefit of a new checkout against the cost of restoring dependencies and generating files.
- **Disposable worktree.** Agree on the bounded operation and the losses allowed at cleanup before creation. A temporary purpose alone grants no permission to choose the target or discard work.

Only authorized full Setup acceptance of `prepare-worktree-environment` delegates target choice and disposal without separate confirmation. The grant covers a fresh clean worktree at the business checkout's recorded `HEAD`, its temporary path and local branch, and removal of that worktree, contents proven to belong to that operation and the unmoved branch. It excludes reuse, carry, commits and remote operations. Host restrictions still apply and preparation effects require their own authority.

## Inspect Git without refreshing the index

Use `git --no-optional-locks status` for status and `git --no-optional-locks -c diff.autoRefreshIndex=false diff` for working-tree diffs. Optional locks alone do not stop a diff from writing refreshed file metadata to the index, even if no file content changed.

## Scope local commits and remote writes

Leave task changes uncommitted unless an applicable Rule, Skill, or conversation instruction explicitly permits or requires a commit. Follow the scope and conditions of that authority.

After rechecking a ready result from `smartkit:create-worktree` for a task worktree, the owning workflow may make Checkpoint Commits in that exact worktree through normal repository commit hooks. Include only task-owned changes. Changes carried into the worktree keep their original ownership.

A later Agent may continue making Checkpoint Commits in a task worktree only if the accepted workflow identifies the exact worktree and base, and current Git evidence shows that every intervening commit and local change belongs to the same scope.

Changing remote Git state requires an explicit user request for the remote outcome. Read-only remote queries follow ordinary tool and network permissions.

When the user asks to revise a specific open PR, make only the necessary task commits and push to its existing head branch without force or reconfirmation, unless they request local-only work or no push. The push may introduce only verified task commits. An open PR alone does not authorize a push.

## Hand off the source worktree

Keep the source worktree available when handing off edits for review or opening a PR. Observing a merge performed by someone else leaves cleanup to a separate request.

After you carry out a requested merge and verify success at the local target or PR host, honor any request to retain the worktree. Otherwise, use current Git registration, history, and task or PR evidence to establish which linked source checkout, if any, still belongs to the merged task. Its `HEAD` may have advanced. For a confirmed match, invoke `smartkit:cleanup-worktree` with the registered path and merge evidence. If the match is uncertain, preserve the candidates and report why.

Cleanup decides whether to remove that checkout. Report any cleanup failure separately from the verified merge. Publication, branch deletion, and cleanup of other worktrees each require their own authority.
