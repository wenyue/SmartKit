---
name: maintain-project-config
description: Inspect, bind, edit, verify, back up or restore project Agent configuration. Handle enabled startup sync and configuration requests from Setup or OpenWiki.
---

# Maintain Project Config

Work within the requested scope and authority. Reuse settled choices and current evidence. Full Setup sets its own source-first order and needs the user’s replacement decision before initializing over existing configuration.

Resolve `<maintain>` to this Skill’s `scripts/maintain.py` and `<target>` to the business project. Use `python "<maintain>" --help` and subcommand help for options. Configuration prepared from a primary checkout is read-only in task worktrees. Its authorized owner writes at the same project path in the primary checkout. Links grant no authority or redirection. Hold exclusive access to source and target during writes.

For configuration repository access, including refresh, backup, publication and repository-mode Wiki preparation or saving, establish Git and `gh` access as the personal owner. Reuse current evidence. `update` verifies checkout and fetch, so check uncertain ownership separately.

Start with the relevant operation. For [binding or switching](references/binding.md), [saving or publishing](references/backup.md) or [Git-root OpenWiki](references/openwiki.md), follow that guide.

## Edit or check locally

Use the project’s files and evidence and the loaded plugin’s `setup-assets/catalog/project-config.schema.json`. For Rule or Skill revisions give the actual Candidate to `smartkit:write-rules-and-skills`. Run applicable checks.

```text
python "<maintain>" sync-project --target "<target>" --check
python "<maintain>" sync-project-rules --target "<target>" --check
```

Use the first command for established configuration or the second for just the generated Project rules section selected by `ruleEntry` (`AGENTS.md` or `AGENTS.local.md`). Both check local inputs and applicable ownership even offline. A clean result covers that scope alone.

To render authorized drift, omit `--check`. Repository mode requires a readable matching backup for either write. Broad sync also retires the former plugin-owned Codex verifier when its recorded digest matches. Verify outputs before saving.

## Inspect or restore

```text
python "<maintain>" inspect --target "<target>"
```

Inspection reads local state without fetching or changing exclusions. For inspection alone, report the result and stop. Reuse a valid binding. For restoration confirm the source through a matching successful local receipt or the user’s explicit choice of repository, branch and existing entry. Resolve missing or changed [bindings](references/binding.md) first. Legacy bindings and file-level scopes need Setup migration.

To restore a backup, follow these steps.

1. Refresh the selected repository with `python "<maintain>" update --target "<target>"`. A failed refresh leaves synchronization pending.
2. Inspect the refreshed backup. Use the same scope options on `inspect` and `apply`. For project-owned ignores see [Binding](references/binding.md).
3. If `changes` is empty, run `python "<maintain>" apply --target "<target>"` with the chosen options to record agreement. Otherwise [resolve differences](#resolve-differences) first.
4. Reinspect. Verify exact bytes in scope, preserved files, the local `.agents/project-config-sync.json` receipt, [Git coverage](references/binding.md#git-treatment) and local prerequisites. Restoration ends here. Rendering, saving and full Setup are separate operations. Initial ownership needs full Setup even with a restored version marker.

### Preserve host settings

In repository mode `--host-settings keep` excludes three files from both sync directions and Setup rendering. Verify `excluded_paths` lists `.codex/config.toml`, `.codex/rules/setup-project-agents.rules` and `.cursor/cli.json`. Resolve conflicting declarations or ownership before affected writes. Other selected files stay in scope.

Use `--host-settings sync` to resume normal selection. Successful application records the choice for this checkout without changing the source manifest. Omission follows the receipt, defaulting to `sync`. Report agreement only within that scope, including later saves and startup.

### Resolve differences

Show exact additions, replacements and deletions, including binary differences. Offer supported directions within authority. Obtain a choice for those effects. Reuse it until they change.

- **Restore** the reviewed scope with `--accept-existing` and its inspection `fingerprint`. For example, to preserve host settings while applying other differences, use the following pair.

  ```text
  python "<maintain>" inspect --target "<target>" --host-settings keep
  python "<maintain>" apply --target "<target>" --host-settings keep --accept-existing "<fingerprint>"
  ```

- **Save** verified local changes through [Backup](references/backup.md). Adoption uses the recorded scope until a new choice is applied.
- **Defer** at any time, leaving both copies and the receipt in place.

## Enabled startup

Startup sync defaults off. Set `--auto-sync on` or `--auto-sync off` on `apply` for an explicit checkout preference. For enabled startup verify the binding and matching receipt, then refresh and run `python "<maintain>" reconcile --target "<target>"`.

| Result | Action |
| --- | --- |
| `in-sync` | Record agreement with `apply` without a token. |
| `source-updated` | Apply reviewed repository-only changes with the inspection fingerprint. Proof requires the previous manifest. |
| `needs-choice` with `local_updates_only` | Offer saving or deferral. Follow accepted saves through scoped publication. |
| Other `needs-choice` | [Resolve differences](#resolve-differences). |

## Report the result

Report findings, changed and excluded files, checks and missing prerequisites. Distinguish backup, receipt and publication results, including skipped or unknown effects. On invalid or unsupported state, missing resources or failure, preserve work on both sides and pause dependent steps. If exclusions fail, check files, receipt and exclusions separately.
