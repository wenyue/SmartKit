---
name: setup-project-agents
description: Initialize or upgrade project Agent configuration and its first OpenWiki, restore a configuration backup, or synchronize existing local configuration.
disable-model-invocation: true
---

# Setup Project Agents

Use the user-selected business project (`<target-root>`) and one installed SmartKit release. Resolve `<skill-root>` to this Skill directory and `<maintain>` to its sibling `../maintain-project-config/scripts/maintain.py`. Consult each command’s `--help` for options.

Reuse decisions, authority and current evidence. For open decisions explain the effects in the user’s language and await their choice. [Confirm missing authority](references/confirm-setup-effects.md) before acting. On missing prerequisites or failures, preserve progress, report the gap and pause dependent steps.

## Choose the outcome

If undecided, run both local inspections before fetching or writing. [Choose the operation](references/choose-operation.md) by assessing local usability and backup identity separately.

```text
python "<skill-root>/scripts/workflow.py" inspect --target "<target-root>"
python "<maintain>" inspect --target "<target-root>"
```

For **inspection only**, run both checks, report versions, migrations, binding evidence, open decisions and errors, then stop. Otherwise read [Ownership](references/ownership.md) and follow the requested route.

- **Restore a backup** through [Restoration](references/restoration.md). This recovers files. First initialization still requires full Setup.
- **Synchronize locally** through `smartkit:maintain-project-config`. Use `sync-project` on established configuration or `sync-project-rules` for the Rule index alone, even before full Setup. Run `--check` locally. Render only authorized drift after required backup agreement. Verify `check: clean` and preserve `setupVersion`.
- **Initialize or upgrade** through full Setup below. Inspect Setup first and use maintenance inspection when binding evidence is needed.

For any repository source, including Wiki work after skipped migrations, confirm a copied binding through a matching successful local receipt or explicit user choice. Resolve open [repository, branch and directory](references/choose-configuration-repository.md) details before use. Before recording [startup synchronization](references/choose-startup-sync.md), reuse this checkout’s preference or explicit choice and ask if undecided. Without a matching receipt, `automatic: false` is only a default.

## Follow Setup inspection

Use [Project Migrations](references/migrations.md). Before ordinary maintenance or writes read applicable guides and follow their preview and approval requirements.

| Result | Next step |
| --- | --- |
| `skipped: true` | Keep the version and skip configuration generation. Recover evidenced pending publication and proceed to [OpenWiki](#9-complete-openwiki-and-hand-off). |
| `next_command: start` | Establish initial ownership, even with a restored `setupVersion`. For an existing repository binding, backup or receipt, check the [repository migration guide](references/migrations/1_3_0.md) even without listed migrations. |
| `next_command: upgrade` | Read every `guide` in `migrations.entries` relative to `<skill-root>`. Upgrade the working configuration in place. |

Resolve errors before affected steps. Repository migration needs no Matt context. Resolve `migration_decision: choose_repository_relative_directory` through the guide and reinspect to confirm it cleared before ordinary maintenance or upgrade.

## Prepare for initialization or upgrade

1. **Source.** Resolve an open [maintenance mode](references/choose-maintenance-mode.md) and invoke `smartkit:maintain-project-config`. Both local modes author in the project. In repository mode refresh or reuse the current source, [settle scope and differences](references/confirm-configuration-changes.md) and apply accepted inputs before authoring. Reuse a current matching receipt. Retain imports, plans and exact source changes for publication.
2. **Context.** [Complete missing project context](references/confirm-project-context.md) under that source. Reinspect after changes and require `matt.present: true`.
3. **Agents.** Use a current `agents` inventory or `python "<skill-root>/scripts/adopt_project_agents.py" inspect --target "<target-root>"`. Check other enabled discovery mechanisms. Preserve behavior, model, reasoning, inheritance and host settings for all custom Agents, including undeclared and fileless roles. [Resolve conflicts or relocation](references/confirm-custom-agent-changes.md) with the owner. For first adoption use inventory paths and digests to build the manifest per `apply --help` and run `python "<skill-root>/scripts/adopt_project_agents.py" apply --target "<target-root>" --manifest "<manifest.json>"` under Ownership.
4. **Runtime.** With authority for installation, indexing and startup, run `python "<skill-root>/scripts/workflow.py" setup-codegraph --target "<target-root>" --harness "<active-harness>" --approved`. Require exit 0 and `ready: true`.

## Verify and finish

Follow the current successful inspection. Preserve staged, unstaged and untracked work and previous outputs for comparison. Address `pending_assessment` in planning and verification. Both routes require [Generated Authoring](references/generated-authoring.md) to accept every blueprint and the combined result before finish.

**Initialization.** Follow the [session protocol](references/session-protocol.md) from preflight through `start`, registration and one `finish` or `cancel`. Reuse accepted, unchanged requests from the applied backup where eligible. Never construct an ownership record by hand.

### Upgrade in place

Resolve owner corrections before the final preview. Run `python "<skill-root>/scripts/workflow.py" upgrade --target "<target-root>"`. Keep `fingerprint`, `authoring_root`, `generation_requests`, `outputs` and `retired_outputs`. The default selects each current English entry, required Chinese mirror and recorded support for current blueprints. For another selection pass all final paths with repeated `--output` at preview and finish.

Writers edit in place. Apply backed-up source edits through maintenance before final checks. With authority to acquire declared external Skills, run `python "<skill-root>/scripts/workflow.py" upgrade --target "<target-root>" --finish "<fingerprint>"` with the accepted selection. On failure retain files, previous version evidence and preview. Correct the cause and rerun affected checks. Retry while the fingerprint remains valid, otherwise reconcile changed inputs and ownership before a new preview.

### Check local success on either route

Verify exit 0, expected `phase` (`finish` or `upgrade`), `check: clean`, `codegraph.ready: true` and resulting `setup_version`. Check installed files and applicable Rules listed by `ruleEntry`. For initialization also require `source_mode: installed`, matching source evidence and successful cleanup.

## Complete OpenWiki and hand off <a id="9-complete-openwiki-and-hand-off"></a>

After local success in repository mode, publish the verified source scope through `smartkit:maintain-project-config`. Keep exact paths or accepted plan, remote result, applicable publication exception or recoverable commit. Report pending publication separately from local success.

Follow the [OpenWiki handoff](references/openwiki-handoff.md) at the Git root even after skipped migrations. Reuse a usable completed Wiki or have `smartkit:openwiki` complete its first generation. Full Setup requires the configuration gate, publication accounted for under maintenance, and verified Wiki and applicable backup handoff.

| Report | Include |
| --- | --- |
| Configuration | Target, binding and effective scope, implementation and external provenance, previous/resulting versions, applied or skipped migrations, enabled hosts, changed and preserved paths. |
| Verification | Reused outputs, writer and configuration results, Agent decisions, CodeGraph evidence, Git exclusions and tracked paths. Assess always-loaded direct Rules and identify substantial conditional policy suited to a rule-led Skill. |
| Delivery | Exact saved scope, publication evidence or exception, Wiki reuse or generation and backup result. For pending work identify the failed check, retained changes and evidence needed to resume. |
