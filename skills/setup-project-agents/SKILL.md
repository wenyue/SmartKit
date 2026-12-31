---
name: setup-project-agents
description: Initialize or upgrade project Agent configuration and its first OpenWiki, restore a configuration backup, or synchronize existing local configuration.
disable-model-invocation: true
---

# Setup Project Agents

Use the business checkout selected by the user and the installed SmartKit release. Resolve `<skill-root>` to this Skill directory, `<target-root>` to the business project and `<maintain>` to the sibling `../maintain-project-config/scripts/maintain.py`. Consult each command’s `--help` for options.

## Choose the outcome

Follow the chosen operation. Reuse settled decisions and authority. For an open decision, explain its effect in the user’s language and wait for their answer. Use [Confirm setup effects](references/confirm-setup-effects.md) for missing authority. If prerequisites are missing or a step fails, preserve progress, report the gap and pause dependent work.

If the operation is open, inspect Setup and the maintenance binding locally before fetching or writing. Use [Choose the operation](references/choose-operation.md) to distinguish usable local configuration from a verified backup. Read [Ownership](references/ownership.md) before full setup, restoration or local synchronization.

When full setup or restoration needs a repository source, including for Wiki work after skipped migrations, treat a copied binding as a proposal unless a matching successful local receipt or the user’s explicit choice confirms it. Resolve any open [repository, branch and directory](references/choose-configuration-repository.md) before using that source. Before recording [startup synchronization](references/choose-startup-sync.md), reuse this checkout’s recorded preference or explicit choice. Ask if still undecided. Without a matching receipt, `automatic: false` is only a default.

| Requested outcome | Route and completion |
| --- | --- |
| Inspect only | Run the read-only inspections below. Report the version, applicable migrations, open decisions, available binding evidence and errors. Stop there. |
| Restore or update from a backup | Follow [Restoration](references/restoration.md) for accepted snapshot bytes and separate local readiness checks. |
| Synchronize locally | Invoke `smartkit:maintain-project-config` for `sync-project` on established configuration. For the Rule index alone use `sync-project-rules`, available even before full setup. Use `--check` locally. Render authorized drift only after any required backup agreement. Verify `check: clean` and preserve `setupVersion`. |
| Initialize or upgrade | Follow full setup below, including the first OpenWiki and any unfinished publication. |

## Determine what the project needs

Inspect Setup first for full setup. Reuse current findings, including the maintenance inspection when available. Run the second command when you still need binding evidence.

```text
python "<skill-root>/scripts/workflow.py" inspect --target "<target-root>"
python "<maintain>" inspect --target "<target-root>"
```

For full setup use [Project Migrations](references/migrations.md). Before ordinary maintenance or writes, read the applicable guides and follow their preview and approval steps.

| Setup inspection | Configuration result to establish |
| --- | --- |
| `skipped: true` | Keep the existing version. Recover evidenced pending publication and continue to the Wiki handoff. |
| `next_command: upgrade` | Read every `guide` in `migrations.entries` relative to `<skill-root>`. Upgrade the working configuration in place. |
| `next_command: start` | With an existing repository binding, backup or receipt, check the [repository migration guide](references/migrations/1_3_0.md) even with no listed migrations. Establish the first baseline under the [initialization session protocol](references/session-protocol.md). |

Resolve errors before the steps they affect. Repository migration previews and application can proceed without Matt project context. If `migration_decision: choose_repository_relative_directory` is reported, resolve it through the guide and reinspect to confirm it cleared before ordinary maintenance or upgrade.

## Establish inputs and ownership

1. **Configuration source.** Invoke `smartkit:maintain-project-config` to establish the authoritative files. Resolve an open [maintenance mode](references/choose-maintenance-mode.md) first. In repository mode refresh or reuse the current source, [resolve differences and scope](references/confirm-configuration-changes.md), then apply the accepted inputs. Carry accepted imports, plans and exact source changes through publication. Both local modes author in the business project.
2. **Project context.** Before `start` or ordinary `upgrade`, [complete missing project context](references/confirm-project-context.md) under that source. Reinspect after changes and require `matt.present: true`.
3. **Agents.** Reuse a current `agents` inventory or run `python "<skill-root>/scripts/adopt_project_agents.py" inspect --target "<target-root>"`. Check other enabled discovery mechanisms. Preserve every custom Agent’s behavior, model, reasoning, inheritance and host settings, including undeclared and fileless roles. [Resolve conflicts or relocation](references/confirm-custom-agent-changes.md) with the owner. For first adoption use the inventory paths and digests to build the manifest specified by `apply --help`, then run `python "<skill-root>/scripts/adopt_project_agents.py" apply --target "<target-root>" --manifest "<manifest.json>"` under Ownership.
4. **Runtime.** With authority for installation, indexing and startup, run `python "<skill-root>/scripts/workflow.py" setup-codegraph --target "<target-root>" --harness "<active-harness>" --approved`. Require exit 0 and `ready: true`.

## Author and verify the configuration

Use a successful current inspection and run `python "<skill-root>/scripts/workflow.py" <next_command> --target "<target-root>"`. Address `pending_assessment` in the plan and verification. Preserve existing staged, unstaged and untracked work and keep previous outputs available for comparison.

| Route | Handoff from preparation to authoring and finish |
| --- | --- |
| Upgrade | Retain the preview's `fingerprint`, `authoring_root`, `generation_requests`, `outputs` and `retired_outputs`. Settle owner corrections before the final preview. The default includes each current English entry, its required Simplified-Chinese mirror, and recorded supporting outputs belonging to the current blueprints. For a different selection, pass every final path with repeated `--output` at preview and finish. Writers edit the authorized files in place. Apply backed-up source edits to the target through maintenance before final checks. |
| Initialization | Use the session protocol to prepare writer inputs, register accepted outputs and finish or cancel once. |

Use [Generated Authoring](references/generated-authoring.md) for both routes. Proceed when every requested blueprint has a final writer handoff and Setup has verified the complete resulting set in its project context.

For an upgrade run `python "<skill-root>/scripts/workflow.py" upgrade --target "<target-root>" --finish "<fingerprint>"` with the accepted output selection. Ensure authority to acquire declared external Skills before this finish. For initialization finish the registered session.

Verify exit 0, the expected `phase` (`upgrade` or `finish`), `check: clean`, `codegraph.ready: true` and the resulting `setup_version`. Check installed files and the applicable Rules listed by `ruleEntry`. For initialization also verify `source_mode: installed`, matching source evidence and successful session cleanup.

On an incomplete upgrade, retain the working files, old version evidence and preview. Correct the cause and rerun the affected checks. Retry the same finish while its fingerprint is valid, or reconcile the changed inputs and ownership before obtaining a new preview. Initialization uses its session recovery protocol.

## Complete OpenWiki and hand off <a id="9-complete-openwiki-and-hand-off"></a>

After local finish, publish the verified source scope in repository mode through `smartkit:maintain-project-config`. Retain the exact paths or accepted plan, remote result, applicable publication exception or recoverable commit. A successful local configuration and a pending publication are separate outcomes.

Follow the [OpenWiki handoff](references/openwiki-handoff.md) at the Git root, including after a skipped migration. Reuse a completed usable Wiki or have `smartkit:openwiki` complete its first generation. Full setup is complete when the configuration gate is satisfied, applicable publication is accounted for under the maintenance contract, and the Wiki and its applicable backup handoff are verified.

| Report | Include |
| --- | --- |
| Configuration | Target, maintenance binding, implementation source and external provenance, previous/resulting versions, migrations applied or skipped, enabled hosts, changed and preserved paths. |
| Verification | Writer and configuration results, Agent decisions, CodeGraph evidence, Git exclusions and already tracked paths. Assess the always-loaded direct Rules and identify substantial conditional policy suited to a rule-led Skill. |
| Delivery | Exact saved source scope and publication evidence or applicable exception, Wiki reuse or generation and backup result. For pending work identify the failed check, retained changes and evidence needed to resume. |
