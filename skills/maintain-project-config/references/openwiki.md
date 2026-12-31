# Git-root OpenWiki

Use the bound project as target with Git-root write authority. Let active runs finish in their owner’s worktree first. An independently bound root owns the Wiki. On nested refusal preserve binding, files and backup and identify the required root and authority.

In either local mode `wiki prepare` establishes Git treatment and completes maintenance. In repository mode require a current successful `update` before preparation or save planning.

```text
python "<maintain>" wiki prepare --target "<target>"
```

For `needs-choice` review exact differences. Deferral leaves preparation pending. Restore-only work offers application or deferral. Otherwise offer authorized writes by snapshot.

- Git-root project, ordinary snapshot. Use current `reconcile`. For `source-updated` offer application. For `needs-choice` with `local_updates_only` offer [guarded adoption](backup.md). For changes on both sides or uncertain direction offer either supported write.
- Nested project, `<entry-directory>/wiki/`. Offer application. Before offering or performing a save, require a successful `wiki save` preview of the exact selection. Verify an existing snapshot against the Git root’s `.agents/openwiki-config-sync.json` receipt for this binding and source. `source_changed_since_sync` can be false without a receipt. For a first save verify snapshot absence in the refreshed source.

Apply via `wiki prepare --accept-existing` with the reviewed inspection fingerprint. After saving during preparation, confirm agreement and rerun preparation.

For a finished Wiki verify the result and review the plan for `openwiki/`, `.openwikiignore` and any explicitly selected Git-root `AGENTS.md` or `CLAUDE.md`. Save with identical selections and the reviewed plan fingerprint, then [publish](backup.md) the verified scope.

```text
python "<maintain>" wiki save --target "<target>" > "<plan.json>"
python "<maintain>" wiki save --target "<target>" --accept-plan "<fingerprint>"
python "<maintain>" wiki publish --target "<target>" --plan "<plan.json>" --message "Back up OpenWiki"
```

Preserve work on refusal or unresolved direction. After interruption compare saved contents with the plan and use `wiki prepare` to record agreement if needed. Report save and publication separately.
