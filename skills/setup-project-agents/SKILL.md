---
name: setup-project-agents
description: Initialize or upgrade project Agent configuration and its first OpenWiki, restore a backup, or synchronize local configuration.
disable-model-invocation: true
---

# Setup Project Agents

Use one installed SmartKit release and the user-selected business project (`<target>`). Resolve `<skill-root>` to this Skill and `<maintain>` to `../maintain-project-config/scripts/maintain.py` beside it. Use command `--help` for options.

Reuse decisions and current evidence. Explain open choices in the user’s language and await their answer. [Confirm uncovered effects](references/confirm-setup-effects.md). If a prerequisite or operation fails, preserve progress, report the gap and pause dependent work.

## Choose the operation

- **Restore files** through [Restoration](references/restoration.md). A restored version marker still needs local initialization if ownership is missing.
- **Sync locally** under [Ownership](references/ownership.md). Invoke `smartkit:maintain-project-config` for `sync-project` on established configuration or `sync-project-rules` for the Rule index alone, even before initialization. Run `--check` first, render authorized drift after required backup agreement and verify `check: clean` with `setupVersion` unchanged.
- **Full Setup** starts with the first inspection below. Use the second when binding evidence is needed.

```text
python "<skill-root>/scripts/workflow.py" inspect --target "<target>"
python "<maintain>" inspect --target "<target>"
```

For inspection alone, run both and report versions, migrations, binding evidence, errors and open choices. If the operation is undecided, run both before fetching or writing and [compare outcomes](references/choose-operation.md).

For any repository source, including Wiki work after skipped migrations, treat a copied binding as a proposal until a matching successful local receipt or explicit choice confirms it. [Resolve missing details](references/choose-configuration-repository.md) before using it. Settle [startup sync](references/choose-startup-sync.md) before recording a preference.

## Follow the Setup result

| Result | Action |
| --- | --- |
| `skipped: true` | Keep the version. Resume any evidenced pending publication and go to [OpenWiki](#9-complete-openwiki-and-hand-off). |
| `next_command: start` | Prepare below, then follow the [initialization session](references/session-protocol.md). Reuse verified restored outputs where eligible. |
| `next_command: upgrade` | Prepare below, then follow the [in-place upgrade](references/generated-authoring.md#upgrade-in-place). |

Before ordinary maintenance or writes for initialization or upgrade, follow [Migrations](references/migrations.md) and [Ownership](references/ownership.md). Preserve staged, unstaged and untracked work. Resolve inspection errors before the affected step.

1. **Source.** Invoke `smartkit:maintain-project-config`. Resolve an open [mode](references/choose-maintenance-mode.md). For a repository, refresh or reuse the current source, [resolve scope and differences](references/confirm-configuration-changes.md) and apply accepted inputs. Reuse matching receipts and retain exact source changes, imports and accepted plans.
2. **Project.** [Complete missing context](references/confirm-project-context.md) under that source. Reinspect after changes, require `matt.present: true` and reconcile custom Agents under Ownership.
3. **CodeGraph.** With installation, indexing and startup authority, run `python "<skill-root>/scripts/workflow.py" setup-codegraph --target "<target>" --harness "<active-harness>" --approved`. Require exit 0 and `ready: true`.

Use the current successful inspection for the selected route. Address `pending_assessment` and verify [all blueprint outputs](references/generated-authoring.md) before finish. Check exit 0, expected `phase` (`finish` or `upgrade`), `check: clean`, `codegraph.ready: true`, `setup_version` (`a.b.0` for release `a.b.c`), installed files and Rules listed by `ruleEntry`.

## Complete OpenWiki and hand off <a id="9-complete-openwiki-and-hand-off"></a>

After local success publish verified repository changes through maintenance. Retain exact paths or accepted plans and the remote result, applicable publication exception or recoverable commit. Report pending publication separately.

Follow the [OpenWiki handoff](references/openwiki-handoff.md) even after skipped migrations. Full Setup requires the configuration result, publication accounted for under maintenance, and verified Wiki and applicable backup.

Report target, binding, scope, provenance, hosts, versions, migration results, changed and preserved paths, Git exclusions and tracked files. Include Agent decisions, reused outputs, writer and verification results, CodeGraph, publication, Wiki and backup evidence. Identify substantial conditional policy in always-loaded Rules suited to a rule-led Skill. For unfinished work give the failed check, retained progress and evidence needed to resume.
