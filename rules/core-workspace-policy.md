# Workspace Policy

Preserve pre-existing staged, unstaged, and untracked changes in the current checkout and every linked worktree. Task edits may share a file with existing changes when you can distinguish the edits and verify that the existing work survives. If no safe way to proceed exists, stop and ask for direction.

To avoid refreshing the index, use `git --no-optional-locks status` for status and `git --no-optional-locks -c diff.autoRefreshIndex=false diff` for working-tree diffs.

## Choose and agree on the checkout

If the user specifies a checkout or a file to edit, make all related task edits directly in that checkout, even if it serves another purpose.

Otherwise, before editing, check whether the current checkout or another registered worktree clearly matches the task or PR. Treat a clean `main` or `master` as unassigned. If no suitable match exists and isolation is optional, ask whether to edit in the current checkout or create a separate worktree. Recommend the latter.

Before reusing a registered worktree from any directory, verify its physical path, repository, checked-out branch, `HEAD`, and staged, unstaged, and untracked changes. Use a suitable match without asking again. Ask only about unresolved ownership, target, or preservation conflicts. Reuse grants no additional authority.

When preservation, parallel work, the user, the Harness, or an applicable Skill requires isolation, use `smartkit:create-worktree` to select or create a worktree and establish readiness. Weigh the benefits of a new checkout against the cost of restoring dependencies and generating files. Read-only inspection and remote-only PR operations normally need no new checkout.

Before creating a worktree or branch, switching branches, or repurposing a worktree, explain the operations, specific path and branch as applicable, and effects on existing work. Obtain explicit user agreement to the operations and target. Reuse direct user instructions or choices in the conversation that cover them, including through another Skill. One choice can cover both worktree and branch. General implementation permission is insufficient.

For a disposable worktree, agree on the bounded operation and losses allowed at cleanup before creation. A temporary purpose alone grants no permission to choose the target or discard work.

Only authorized full Setup acceptance of `prepare-worktree-environment` delegates target choice and disposal without separate confirmation. The grant covers a fresh clean worktree at the business checkout's recorded `HEAD`, its temporary path and local branch, and removal of that worktree, contents proven to belong to that operation and the unmoved branch. It excludes reuse, carry, commits and remote operations. Host restrictions still apply and preparation effects require their own authority.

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
