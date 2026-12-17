---
name: setup-project-agents
description: Initialize or upgrade project Agent configuration and its first OpenWiki, restore a configuration backup, or synchronize existing local configuration.
disable-model-invocation: true
---

# Setup Project Agents

Work in the business checkout selected by the user. Full setup delivers usable project Agent configuration and a completed first OpenWiki. Restoration and local synchronization have narrower completion conditions.

## Choose the outcome

Use this Skill directory as `<skill-root>`, the business project root as `<target-root>` and the sibling `../maintain-project-config/scripts/maintain.py` as `<maintain>`. Read [Ownership](references/ownership.md) for the project's canonical inputs, managed outputs and replacement boundaries. Follow an operation the user has already chosen.

| Requested outcome | Route and completion |
| --- | --- |
| Initialize or upgrade, including an accepted full setup choice | Follow the full setup steps below. A project with current configuration can still need its first Wiki or an unfinished publication. |
| Inspect setup status only | Run the read-only inspections below and report the local setup version, applicable migrations and available binding evidence. End with those findings. |
| Restore or update configuration from a backup | Follow [Restoration](references/restoration.md). Report the applied snapshot and verified receipt, or the decision to keep local files. Check this machine's prerequisites separately. |
| Synchronize local configuration | Use `smartkit:maintain-project-config` with `sync-project` for established Rule/Skill discovery and declared Agent/MCP mappings. For the generated Rule index alone, use `sync-project-rules`, including before full setup. Check the requested scope with `--check`, apply authorized drift, then verify `check: clean`. Keep the existing `setupVersion`. |

If the outcome is open, inspect setup and the maintenance binding before any fetch or write. Judge local configuration usability and backup identity independently. A matching local receipt establishes a previously applied binding. A copied binding needs source confirmation. Use [Choose the operation](references/choose-operation.md) to present the applicable choices. Reuse settled answers. When a decision is missing, ask once in the user's language, explain the effect and wait for the actual reply. Use a question control that stays available until answered, or end the turn with the question.

## Determine what the project needs

```text
python "<skill-root>/scripts/workflow.py" inspect --target "<target-root>"
```

If Setup inspection returns `migration_decision: choose_repository_relative_directory`, handle it **before** ordinary maintenance or upgrade. Confirm the exact directory on the verified repository and branch with the user; if Matt context is missing, follow [project context](references/confirm-project-context.md) with its usual authority. Preview using `python "<skill-root>/scripts/workflow.py" upgrade --target "<target-root>" --migration-entry-directory "<confirmed-directory>"` without an acceptance flag. Review the proposed paths and fingerprint. Only with approval, repeat that exact command with `--accept-migration-plan "<fingerprint>"`. Run Setup inspection again and continue the normal route only when the decision is cleared. Otherwise, use maintenance inspection when the chosen operation needs it:

```text
python "<maintain>" inspect --target "<target-root>"
```

Use [Project Migrations](references/migrations.md) and the current inspection result to choose the configuration work. Reuse valid inspection evidence. For full setup, run setup inspection first and consult maintenance when the selected work needs it.

| Setup inspection | Configuration result to establish |
| --- | --- |
| `skipped: true` | Keep the existing version. Recover evidenced pending publication and continue to the Wiki handoff. |
| `next_command: upgrade` | Use the installed SmartKit release to apply all due migrations directly to the project's working configuration. |
| `next_command: start` | Establish the first successful baseline using the [initialization session protocol](references/session-protocol.md). Preserve any existing ownership record and project content. |

Resolve inspection errors affecting the selected work before acting. A successful preflight hands its `pending_assessment` to Setup for authoring and verification.

## Establish inputs and ownership

1. **Configuration source.** Invoke `smartkit:maintain-project-config` to establish the authoritative files. Reuse the binding and startup preference. Use [maintenance mode](references/choose-maintenance-mode.md), [configuration repository](references/choose-configuration-repository.md) and [startup synchronization](references/choose-startup-sync.md) only for open choices. In repository mode refresh or reuse the current source, [resolve differences and scope](references/confirm-configuration-changes.md), then apply the accepted inputs. Carry accepted imports, plans and exact source changes through publication. Both local modes author in the business project.
2. **Project context and Agents.** Once the source is settled, [complete missing project context](references/confirm-project-context.md) and reinspect for `matt.present: true`. Use `python "<skill-root>/scripts/adopt_project_agents.py" inspect --target "<target-root>"` and inspect any other enabled discovery mechanisms. Account for every custom Agent, including undeclared and fileless roles. Preserve its complete behavior, model and reasoning choices, inheritance and host settings. For first adoption use the inventory's paths and digests with `apply --manifest` under Ownership. [Resolve conflicts or relocation](references/confirm-custom-agent-changes.md) with the owner before proceeding.
3. **Runtime.** With authority for installation, indexing and startup, run `python "<skill-root>/scripts/workflow.py" setup-codegraph --target "<target-root>" --harness "<active-harness>" --approved`. Require exit 0 and `ready: true`. Use [Confirm setup effects](references/confirm-setup-effects.md) for a necessary effect that still lacks authority.

## Author and verify the configuration

Run `python "<skill-root>/scripts/workflow.py" <next_command> --target "<target-root>"` using the successful current inspection. Read the selected migration guides from the returned `source_root`. Plan the whole set against the actual project, including existing staged, unstaged and untracked work. Keep previous outputs available to assess what each migration must preserve.

| Route | Handoff from preparation to authoring and finish |
| --- | --- |
| Upgrade | Retain the preview's `fingerprint`, `authoring_root`, `generation_requests`, `outputs` and `retired_outputs`. Settle owner corrections before the final preview. The default includes each current English entry, its required Simplified-Chinese mirror, and recorded supporting outputs belonging to the current blueprints. For a different selection, pass every final path with repeated `--output` at preview and finish. Writers edit the authorized files in place. Apply backed-up source edits to the target through maintenance before final checks. |
| Initialization | Retain the selected source, request, private session and generated directory. The session protocol owns preparation of writer inputs, registration of accepted outputs and terminal finish or cancellation. |

Use [Generated Authoring](references/generated-authoring.md) for both routes. Proceed when every requested blueprint has a final writer handoff and Setup has verified the complete resulting set in its project context.

For an upgrade, run `python "<skill-root>/scripts/workflow.py" upgrade --target "<target-root>" --finish "<fingerprint>"` with the accepted output selection. Declared external Skill sources require authorized acquisition at finish. For initialization, finish the registered session. Verify successful exit, the expected `phase` (`upgrade` or `finish`), `check: clean`, `codegraph.ready: true` and the resulting `setup_version`, plus session cleanup for initialization. Confirm the declared files are installed and the `ruleEntry` index lists the applicable Rules. The workflow records `setupVersion` after local verification.

On an incomplete upgrade, retain the working files, old version evidence and preview. Correct the cause and rerun the affected checks. Retry the same finish while its fingerprint is valid, or reconcile the changed inputs and ownership before obtaining a new preview. Initialization uses its session recovery protocol.

## Complete OpenWiki and hand off <a id="9-complete-openwiki-and-hand-off"></a>

After local finish, publish the verified source scope in repository mode through `smartkit:maintain-project-config`. Retain the exact paths or accepted plan, remote result, applicable publication exception or recoverable commit. A successful local configuration and a pending publication are separate outcomes.

Follow the [OpenWiki handoff](references/openwiki-handoff.md) at the Git root, including after a skipped migration. Reuse a completed usable Wiki or have `smartkit:openwiki` complete its first generation. Full setup is complete when the configuration gate is satisfied, applicable publication is accounted for under the maintenance contract, and the Wiki and its applicable backup handoff are verified.

| Report | Include |
| --- | --- |
| Configuration | Target, maintenance binding, implementation source and external provenance, previous/resulting versions, migrations applied or skipped, enabled hosts, changed and preserved paths. |
| Verification | Writer and configuration results, Agent decisions, CodeGraph evidence, Git exclusions and already tracked paths. Assess the always-loaded direct Rules and identify substantial conditional policy suited to a rule-led Skill. |
| Delivery | Exact saved source scope and publication evidence or applicable exception, Wiki reuse or generation and backup result. For pending work identify the failed check, retained changes and evidence needed to resume. |
