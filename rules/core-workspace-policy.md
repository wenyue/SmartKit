# Workspace Policy

Preserve pre-existing staged, unstaged, and untracked changes in the current checkout and every linked worktree. Task edits may share a file with existing changes when you can distinguish the edits and verify that the existing work survives. If no safe way to proceed exists, stop and ask for direction.

## Choose and agree on the checkout

Use the current checkout unless preserving existing work, parallel work, the user, the Harness, or an applicable Skill requires isolation. Read-only inspection and remote-only PR operations normally need no new checkout. When isolation is needed, use `smartkit:create-worktree` to select or create the worktree and establish readiness. Prefer a compatible existing task worktree. Weigh the benefit of a new checkout against the cost of restoring dependencies and generating files.

Before creating a worktree or branch, switching branches, or doing task analysis or edits in another worktree, explain the planned operations, concrete target path and branch as applicable, and effects on existing work. Obtain explicit user agreement for those operations and that target. Reuse a direct instruction or a choice already made in the conversation, including through another Skill, when it covers them. One choice can cover both a worktree and its branch. General permission to implement is insufficient.

The sole exception to target confirmation is acceptance of `prepare-worktree-environment` during authorized full Setup. Let `smartkit:create-worktree` select and explain a fresh temporary path and local branch, create a clean worktree at the frozen business checkout `HEAD` and run the Candidate. No separate confirmation is needed for those choices or for `smartkit:cleanup-worktree` to remove that worktree, its proven test-owned contents and its unmoved temporary branch. This grant excludes reuse, carry, commits and remote operations. Host restrictions still apply and additional preparation effects need their own authority.

## Scope local commits and remote writes

Leave task changes uncommitted unless an applicable Rule, Skill, or conversation instruction explicitly permits or requires a commit. Follow the scope and conditions of that authority.

After rechecking a ready result from `smartkit:create-worktree`, the owning workflow may make Checkpoint Commits in that exact worktree through normal repository commit hooks. Include only task-owned changes. Changes carried into the worktree keep their original ownership.

A later Agent may continue making Checkpoint Commits only if the accepted workflow identifies the exact worktree and base, and current Git evidence shows that every intervening commit and local change belongs to the same scope.

Changing remote Git state requires an explicit user request for the remote outcome. Read-only remote queries follow ordinary tool and network permissions.

When the user asks to revise a specific open PR, make only the necessary task commits and push to its existing head branch without force or reconfirmation, unless they request local-only work or no push. The push may introduce only verified task commits. An open PR alone does not authorize a push.

## Hand off the source worktree

Keep the source worktree available when handing off edits for review or opening a PR. Observing a merge performed by someone else leaves cleanup to a separate request.

After you carry out a requested merge and verify success at the local target or PR host, honor any request to retain the worktree. Otherwise, use current Git registration, history, and task or PR evidence to establish which linked source checkout, if any, still belongs to the merged task. Its `HEAD` may have advanced. For a confirmed match, invoke `smartkit:cleanup-worktree` with the registered path and merge evidence. If the match is uncertain, preserve the candidates and report why.

Cleanup decides whether to remove that checkout. Report any cleanup failure separately from the verified merge. Publication, branch deletion, and cleanup of other worktrees each require their own authority.
