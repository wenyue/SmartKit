# Worktree Configuration

This supported reference covers configuration preparation, later edits, and source lifetime. Resolve `<prepare>` as `scripts/prepare_configuration.py` beside this Skill, from the loaded SmartKit installation. Reading this reference does not invoke worktree creation.

## Prepare from the initialized source

Use Git-shared (`local`) configuration already supplied by checkout or carry. For `local-only` and `repository`, prepare missing files from the accepted, initialized project in the repository's primary checkout. Use the same repository-relative project path in both checkouts, including for nested projects. Preparation needs no access to the configuration repository. A setup marker alone does not establish source or host readiness.

Select only required files and configuration directories. Leave synchronization receipts, ownership locks and other worktree-local state in their own checkout. Review checkout-specific paths and required consumers before preparation. Keep exclusive access to the selected source and target during the operation.

```text
python "<prepare>" --help
python "<prepare>" prepare --source "<source-project>" --target "<target-project>" --path ".agents/config.json" --path ".agents/rules" --path ".agents/skills"
```

The helper prefers symbolic links and falls back to regular copies when the platform denies linking. Copies prune Git metadata, known caches and dependency directories, and worktree-local synchronization state before traversal; required source files must remain within the selected scope. Existing target content is preserved. The helper records each path's actual method and source in the worktree's private Git directory and narrowly excludes prepared paths from business Git without changing the index.

If a required host consumer cannot use a link, use `--copy` only for the affected path. Before converting an existing link, inspect its origins as described below. Replace only an authorized, recorded link that still points to its accepted, initialized source. Stop on conflicts or unverifiable records or sources. This example assumes the host rejects a linked `.agents/config.json`.

```text
python "<prepare>" prepare --source "<source-project>" --target "<target-project>" --path ".agents/config.json" --copy
```

After a failure, inspect retained origin records and partial paths before retrying. Retries retain matching copies, add missing files and stop on conflicts. Preparation establishes file availability only. Run the required consumer checks and verify actual instruction, Skill and host usability before declaring the worktree ready.

## Edit configuration at its recorded source

Treat prepared configuration as read-only in the task worktree. For an authorized change, inspect the affected worktree's origins first. The command reports every project's mappings in that worktree. An absent record reports no mappings. An invalid record stops inspection.

```text
python "<prepare>" inspect --target "<worktree-or-project>"
```

Verify the recorded source and current link targets. Have the configuration owner edit the source directly in the primary checkout, preserving links even when an editor replaces files atomically. If an existing mapping names another source, preserve it and resolve ownership before proceeding.

For recorded copies, the owner must review both sides, apply the same intended change to the source and copy in one authorized operation, and verify both. This includes additions, renames and deletions beneath a recorded directory. Preserve unrelated differences. A conflict or unavailable source leaves the edit incomplete. Paths outside the recorded scope retain their ordinary ownership.

Before renaming or deleting a recorded root, inspect origins across registered worktrees and include every affected link or copy mapping in the accepted change; otherwise retain the current paths. Rename the source and affected target paths, retarget symbolic links, and rename each key in the reported `record` under `projects[<project-relative-path>].paths`, retaining its method and local Git exclusion. After a deletion, remove the affected keys and emptied project entries. Write records atomically, preserving other entries, then inspect again and verify all affected locations before completing the edit.

## Preserve sources during cleanup

Keep a linked source checkout available while another worktree depends on it. Before removing a worktree, inspect origins in the repository's registered worktrees, including nested project mappings, and resolve any links that depend on the checkout being removed. Preserve copied configuration changes not yet reflected in their source before removing their worktree. An origin record establishes the relationship, not that copies still agree or that discarding differences is authorized.
