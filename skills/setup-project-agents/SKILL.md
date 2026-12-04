---
name: setup-project-agents
description: Set up project agents and the initial OpenWiki, or update or restore local configuration from a configuration repository.
disable-model-invocation: true
---

# Setup Project Agents

Choose the requested outcome first: full setup, restoration from a configuration repository, or limited local synchronization. Each route owns different effects and completion conditions.

When the migration gate requires configuration work, full setup reassesses every declared blueprint, including unchanged fingerprints, reconciles the project's custom Agent sources, and prepares CodeGraph for the target. Full setup also reuses the repository's existing OpenWiki or generates the first one. Restoration copies the accepted backup's bytes into the current project and checks this machine's prerequisites.

## Ask and wait

Read the question reference at the step that needs a decision. Reuse clear answers and still-current findings from this conversation. Give the user the decision, its immediate effect, and an easy way to reply in their language. Recommend an option when the project evidence supports it. Accept a clear answer in the user's own words.

Present the question once and wait for the answer. A blocking choice control can collect the reply in the current turn. Use an asynchronous choice control only when its pending options are known to stay available after the turn ends, and end the turn without repeating the choices. Otherwise put the question in the final reply and end the turn with the decision pending. Resume from the actual answer before running more setup work. If the reply settles only part of the decision, ask only for the missing part.

## 1. Choose the requested operation

Resolve this directory as `<skill-root>`, its sibling maintenance entry `<skill-root>/../maintain-project-config/scripts/maintain.py` as `<maintain>`, and the root of the selected existing business project as `<target-root>`. Run configuration setup directly against this checkout from inspection through finish. For a nested project, use its own root. Read [Ownership](references/ownership.md) before the selected operation to establish canonical inputs and replacement boundaries. The catalog and schema define supported inputs; scripts validate and apply them. Setup chooses the operation, resolves project decisions, coordinates authors and checks that the resulting configuration works as a whole.

When the user has named an operation, follow it directly:

| Requested work | Follow this route | Result to establish |
| --- | --- | --- |
| Initialize, upgrade or migrate project configuration | Start at [step 2](#2-establish-project-state-and-its-maintenance-mode), then complete [step 9](#9-complete-openwiki-and-hand-off). | Establish a missing baseline or upgrade an initialized project in place when migrations are due; satisfy applicable publication and the OpenWiki handoff. Step 9 also handles Wiki-only continuation. |
| Update or restore local configuration from a configuration repository | Read and follow [Restoration](references/restoration.md). | Apply the accepted backup and verify its local receipt, or explicitly preserve local files. Report this machine's prerequisites separately; restoration does not perform full setup. |
| Synchronize local Rule/Skill discovery and declared Agent/MCP mappings only | Follow [Local synchronization](#local-synchronization). | Render established local inputs and verify convergence without advancing `setupVersion`. |
| Update only the `AGENTS.md` Rule index | Use the Rule-index branch under [Local synchronization](#local-synchronization). | Update only the generated Rule list without advancing `setupVersion`. |

Keep an operation already chosen in the conversation and any stated scope limit. Ask the user to choose an operation only when their request leaves that choice open.

### When the user has not chosen an operation

Establish local state before recommending one. Use `smartkit:maintain-project-config` for binding, snapshot and local-receipt evidence, then run these read-only inspections before fetching sources or changing project inputs:

```text
python "<skill-root>/scripts/workflow.py" inspect --help
python "<skill-root>/scripts/workflow.py" inspect --target "<target-root>"
python "<maintain>" inspect --target "<target-root>"
```

Use the findings, existing managed content, and, where needed, `.agents/config.json`, `.agents/smartkit.lock.json`, and `.agents/project-config-sync.json` to answer two independent questions:

1. **Is the local managed configuration usable?** A fresh checkout may already have usable configuration. Checkout age, copied setup records and runtime readiness do not answer this question. If usability is uncertain, resolve only the facts needed to classify it.
2. **Is the backup source established?** Check that the binding has a matching local receipt recording successful application under the maintenance contract. A copied binding without that receipt is a source proposal to confirm with the user. It does not make otherwise usable local configuration unusable.

A lock or copied `setupVersion` alone does not prove successful setup on this checkout. Likewise, `automatic: false` alone does not establish whether a successful receipt exists. Report unavailable source evidence and leave only source-dependent work pending. Ask for missing source details after the user chooses a route that needs them.

Use [Choose the operation](references/choose-operation.md) to ask from these findings. Wait for the answer before following the selected route.

Inspection failures block only decisions that need the missing evidence. Report those gaps; restoration does not require entering full setup, Matt initialization or CodeGraph preparation. Session hooks neither discover missing configuration nor ask to restore it; configuration startup handling serves only an explicitly enabled, valid existing checkout binding. Other readiness checks retain their owners.

## 2. Establish project state and its maintenance mode

The selected initialization, upgrade or migration route starts here with a read-only migration gate. Read [Project Migrations](references/migrations.md) to distinguish an upgrade from baseline establishment. For initialization or a missing successful baseline, read [Full Session Protocol](references/session-protocol.md) for session effects, source selection and recovery. Apply `smartkit:maintain-project-config` to the selected configuration operation within Setup's accepted scope and order. It covers configuration-source binding, private repository access, application, publication and Wiki maintenance.

Run setup inspection first. Reuse still-current results from operation selection, and refresh affected findings after inputs change. Command help explains the reported checks and exits:

```text
python "<skill-root>/scripts/workflow.py" inspect --help
python "<skill-root>/scripts/workflow.py" inspect --target "<target-root>"
```

If inspection reports `skipped: true`, report that no configuration migration is due and go to [step 9](#9-complete-openwiki-and-hand-off). Recover any evidenced pending configuration publication through step 8 first. Keep the recorded `setupVersion` and use the existing configuration instead of opening another configuration session.

When the gate requires full setup, reuse the maintenance inspection from operation selection if still current. Otherwise obtain it:

```text
python "<maintain>" inspect --target "<target-root>"
```

Read the findings alongside complete project configuration, ownership, existing generated content and decision records reached through the project's documentation conventions. Resolve prerequisite errors before their dependent step. For a full run, exit 0 from setup inspection still leaves its `pending_assessment` to Setup; it is not a completed assessment. Missing Matt context is completed below, within this invocation after the maintenance source is settled.

If an active OpenWiki queue blocks inspection or application of a backup that selects `openwiki/`, preserve the queue and defer the overlapping configuration work until the Wiki owner resolves it. Report the blocked operation and resume configuration through this gate once the backup can be reconciled.

### Choose where configuration will be maintained

Use [Choose the maintenance mode](references/choose-maintenance-mode.md) when inspection reports `selection_required` and the user has not chosen a mode, or when the user requests a mode switch without naming the new mode. Retain the recorded mode, repository, branch and entry unless the user requests a change. Once the mode and any required repository details and initial backup scope are accepted, record the choice through the maintenance command's `bind` route. For a requested switch, compare and preserve old source and target work first. Follow the maintenance Skill for Git exclusions and already tracked files.

### Establish the source and account for existing work

For first setup, identify existing project instructions, personal configuration and independent owners before deciding what setup will manage. For an upgrade, establish the last successful setup version and collect every applicable migration without guessing missing history. An initialized project with no successful version keeps its ownership record and content while this full setup establishes the baseline.

Both local modes use the project's canonical inputs. After repository mode is selected, use [Choose the configuration repository](references/choose-configuration-repository.md) for any unresolved source decision, including the Git address, branch, project entry, a requested source change, or authority to create a named repository. Import only identified and accepted existing personal files and preserve tracked business-project content and independently owned configuration. Use [Confirm configuration changes](references/confirm-configuration-changes.md) when accepting a new backup scope or before applying a differing existing entry.

Update the persistent repository source before editing it. If binding or earlier maintenance already refreshed it and produced accepted pending changes, verify and retain that evidence, then continue from those changes. Another clean-checkout update would interrupt that accepted work. Assess migrations against both the business project and the selected source entry.

After refreshing the backup, use `reconcile --adopt-local` to plan a save for proven local updates. When Setup covers saving the complete differing files, review their content. Use [Confirm configuration changes](references/confirm-configuration-changes.md) if an acceptance is still needed. Retain the accepted `planned` JSON and execute it with `--accept-plan`. Carry the returned `source_changes` into step 8.

```text
python "<maintain>" reconcile --target "<target-root>" --adopt-local
python "<maintain>" reconcile --target "<target-root>" --adopt-local --accept-plan "<plan-fingerprint>"
```

For `needs-choice` or a differing application, use [Confirm configuration changes](references/confirm-configuration-changes.md) under the maintenance contract. Keeping local without reconciling the backup leaves dependent full setup pending. Make repository-mode configuration corrections in the selected source entry and reinspect after edits. Apply the accepted result before authoring, using the current fingerprint for a differing restore.

### Choose automatic startup synchronization separately

Only repository mode has this preference. Use [Choose startup synchronization](references/choose-startup-sync.md) when neither an applicable recorded preference nor a clear answer for this checkout settles it, or when a requested change remains unclear.

After source refresh, inspection and resolution of differences, record a new or deliberately changed preference through the maintenance command's `apply --auto-sync on|off` route. Retain an existing preference during routine setup or upgrade; use an explicit flag only to establish or deliberately change it. Startup synchronization requires a valid existing checkout binding and matching successful local receipt as well as this opt-in.

### Complete missing Matt context

Once the maintenance choice, source and initial collisions are settled and accepted source changes are applied, rerun setup inspection and read its current `matt` result:

| Finding | Action | Reason |
| --- | --- | --- |
| Context is present | Preserve it and continue. | This prerequisite is already met. |
| Context is incomplete | Read [Complete project context](references/confirm-project-context.md) to link verified existing documents or ask about a missing decision before authoring. | Writers need that project context before authoring. |
| A required resource is unavailable, a material choice is unresolved, or a required write is declined or fails | Report the gap and leave dependent full setup incomplete. | The prerequisite has not been met. |

Reinspect after application and continue this same invocation once `matt.present` is true. Other findings keep their own readiness requirements. Restoration, local synchronization and Rule-index-only operations do not enter this prerequisite.

### Prepare the final inputs for the full run

Reconcile configuration under the schema identified in Ownership and preserve unrelated work. Edit the selected canonical inputs and apply accepted repository-source changes before authoring. Carry accepted initial imports and preparatory source changes, with their provenance, into final publication. On an unborn branch this includes the full accepted import, not only the later generated delta.

The project configuration source above is separate from the SmartKit implementation source. For a project with a successful baseline, the loaded plugin supplies the migration guides, blueprints and execution code. Initial setup selects its source in step 4. Continue when project state, source choice, input decisions, migration requirements and prerequisite gaps are accounted for.

## 3. Discover and reconcile every project custom Agent

Use the preflight inventory; refresh it after project input changes:

```text
python "<skill-root>/scripts/adopt_project_agents.py" inspect --target "<target-root>"
```

Automatic discovery covers the four supported native Agent directories and project `.codex/config.toml` role `config_file` references, resolved relative to the declaring config. The inventory deduplicates matching discoveries and reports conflicting identities, unsafe paths, and unavailable files; it never reads outside the target.

Fileless Codex roles appear in `role_declarations`: retain their declarations and inheritance without requiring file-backed conversion. Explicit invalid references remain issues. See the [Codex configuration reference](https://learn.chatgpt.com/docs/config-file/config-reference) for native role semantics.

Inspect other enabled host discovery mechanisms manually. User configuration and unsupported layouts are outside automatic coverage; unsupported layouts need host-owner correction or a source-preserving relocation.

Read each custom Agent's complete definition, including undeclared Agents, and identify recorded plugin defaults under Ownership. Match identities by responsibility and references. Preserve tools, permissions, sandbox boundaries and host metadata. The project owns its Agents' model and reasoning effort. Carry explicit values, inheritance and omissions through setup as declared, without assessing availability or asking the user to choose replacements.

Use Ownership's `native_source` route when retaining a complete native document. An inventory item marked `requires_relocation` needs an explicit source-preserving relocation before adoption: resolve the active host reference and keep relative prompt/config references meaningful at the installed location. Copying a file alone does not redirect the host.

For first adoption, build the manifest from the inventoried native paths and captured digests using the format in `apply --help`. The guarded import copies the inspected native document verbatim in every maintenance mode.

```text
python "<skill-root>/scripts/adopt_project_agents.py" apply --help
python "<skill-root>/scripts/adopt_project_agents.py" apply --target "<target-root>" --manifest "<adoption-plan.json>"
```

In repository mode, the guarded import first saves accepted source and configuration changes in the selected source entry, then applies its existing protected target transaction and records the applied source. Its inventory, hash and ownership guards remain required. Preserve saved source work and report target recovery independently if that transaction fails.

Once a native source is registered, its contents, including pending project edits, are authoritative. For authorized changes to a managed Agent, edit the owning native source or structured declaration. Establish ownership of both the prompt and settings before converting a structured declaration. Full setup renders the managed adapter under existing digest protection.

Use [Confirm custom Agent sources](references/confirm-custom-agent-changes.md) if a source conflict or relocation needs a user decision. Preserve conflicting inputs while resolving them. Continue to step 4 when every custom Agent is accounted for and the reported source and ownership issues are resolved.

## 4. Prepare CodeGraph and select the configuration workflow

After target, active harness and input decisions are settled, establish authority to install CodeGraph if missing, prepare its local index and start its service. Use [Confirm setup effects](references/confirm-setup-effects.md) if authority is still missing. Prepare and verify the runtime:

```text
python "<skill-root>/scripts/workflow.py" setup-codegraph --target "<target-root>" --harness "<active-harness>" --approved
```

Require exit 0, `phase: setup-codegraph` and `ready: true`. Run the `next_command` from the successful inspection with this target:

```text
python "<skill-root>/scripts/workflow.py" <next_command> --target "<target-root>"
```

| Command | Inputs for authoring |
| --- | --- |
| `upgrade` | The installed plugin returns a preview with the blueprint requests, `authoring_root`, `outputs`, `retired_outputs` and a `fingerprint`. |
| `start` | Initialization pins a source and returns a request, private session and generated directory. Keep these through finish under the [Full Session Protocol](references/session-protocol.md). |

Read the selected migration guides from the returned `source_root`. Confirm the requested blueprints against the accepted project decisions. Before upgrades, identify existing staged, unstaged and untracked changes at affected paths, including the selected configuration entry in repository mode.

## 5. Plan the complete generated set

Follow [Generated Authoring](references/generated-authoring.md) to plan coverage, loading and writer order across all requested blueprints and retained project guidance. Keep files scheduled for retirement readable as evidence until finish. Have independent owners resolve any changes the migration needs outside the writer outputs.

For upgrades, the default preview retains every current blueprint entry and its recorded supporting outputs. To change that selection, repeat `--output <path>` for **every** final path across all blueprints. Check the resulting retirements. After any preparatory owner corrections, obtain the final preview and retain its fingerprint and exact output selection before writers edit. In an initialization session, a necessary correction to frozen inputs requires cancellation and a fresh start.

## 6. Author and reconcile the outputs

Follow Generated Authoring for each writer handoff and the combined checks. On upgrades, writers edit the approved canonical paths directly. In repository mode, author backed-up files in the selected entry, handle any backup-scope change through `smartkit:maintain-project-config`, and apply the accepted differences so the target and source agree for final verification. Keep the exact source changes for publication. For initialization, use the session protocol to prepare writer inputs and retain the accepted outputs through registration.

## 7. Finish and verify the installation

After all writer and whole-set checks pass, confirm CodeGraph is ready. If its daemon idle-exited, repeat the authorized preparation from step 4 for the same target and harness.

- **Upgrade.** Run `python "<skill-root>/scripts/workflow.py" upgrade --target "<target-root>" --finish "<fingerprint>"` with the final preview's output selection. If external Skill sources are declared, finish needs authority and connectivity to fetch them into disposable download storage. Verify exit 0, `phase: upgrade`, `check: clean`, `codegraph.ready: true` and the expected `setup_version`.
- **Initialization.** Register the accepted handoffs and finish the session as specified in the session protocol. Verify its successful result, including cleanup and the final version record.

Verify the installed project Rules, Skills and supporting files at their declared paths under `<target-root>`, and the applicable Rules in the `Project rules` section selected by `ruleEntry`. Proceed to publication only after successful local finish.

If an upgrade fails, report the failed check, actual changes since inspection and recorded version. Preserve existing work, authored files and the original fingerprint. Correct the cause, repeat affected checks and retry with that fingerprint while it remains valid. If protected inputs changed, review them and preview again before finishing. A newly authored file without an ownership record can block that preview. Preserve it and resolve the collision with its owner before resuming. Initialization failures follow the session's recovery rules.

## 8. Publish the configuration result

After successful local finish, publish the exact verified scope in repository mode. Follow the maintenance Skill for the accepted scope, required checks, publication exceptions, normal push verification and retained-commit recovery. Neither local maintenance mode has a configuration-repository push. Use the supported command directly:

```text
python "<maintain>" publish --help
python "<maintain>" publish --target "<target-root>" --path "projects/<entry>/manifest.json" --path "projects/<entry>/files/.agents/rules/example.md" --message "Set up project configuration"
```

Replace the example paths with the complete exact accepted source-file scope retained through this setup; repeat `--path` for each file. A verified retained commit uses the command's `--commit` route and the shared recovery contract instead. Continue to step 9 when configuration publication is verified or the maintenance contract's applicable exception is established. On publication failure, report the successful local configuration finish and incomplete remote synchronization, and preserve the version, source scope and any retained commit for recovery.

## 9. Complete OpenWiki and hand off

Use the absolute Git top-level as `<wiki-root>`. Find its worktree Git directory with `git -C "<wiki-root>" rev-parse --absolute-git-dir`. Keep the Setup recovery note `smartkit-setup-openwiki` there. If Git metadata is protected, use `recovery` in the private OS temporary directory `smartkit-setup-openwiki-<digest>`, where `<digest>` is the SHA-256 of the canonical absolute Git directory path encoded in UTF-8 without a trailing newline. Check both locations and verify the fallback directory is private to the current user. Keep the verified location for the attempt and preserve conflicting notes for resolution.

| Local evidence | Action |
| --- | --- |
| Matching Setup recovery note | Finish pending ordinary configuration work first. Resume the recorded first run or finish its backup handoff if the English baseline is already verified. |
| Usable Wiki from a completed baseline | Reuse it and preserve any independent refresh. |
| Missing Wiki or an attributable unfinished first run | Complete the first Wiki in this worktree. |
| Unclear ownership, an unusable Wiki from an independent run, or a nonmatching recovery note | Preserve existing output and report the pending work. |

Check the actual pages and completion evidence together. OpenWiki records `status: complete` in `openwiki/.last-update.json`. An active `openwiki/.run.json` carries its `previousLastUpdate`. When an independent refresh is interrupted, reuse existing pages only if earlier completion can still be established.

Match recovery notes to the worktree, accepted project binding or binding transition, and authorized effects. Reconcile ordinary configuration using the retained source evidence before reusing the Wiki or continuing generation. If dispatch never started, recheck for a usable baseline and reuse it if one appeared. Match an active queue to the recorded run ID or, after interruption during dispatch, to the recorded dispatch and prior queue state. For an already finalized run, use `openwiki/.page-manifest.json` to verify page versions and run attribution before continuing the recorded handoff.

### Prepare a new run

The selected project's binding governs Wiki maintenance. Establish authority to write at the Git root, using [Confirm setup effects](references/confirm-setup-effects.md) if needed. Then follow the maintenance Skill's Wiki commands with `<target-root>` as the project target. If the Git root has an independent binding, leave affected Wiki writes pending for that owner.

Record the accepted binding or transition and source scope in the recovery note before any ordinary configuration write. If the migration gate was skipped and Wiki work requires the first project binding, use [the project choice in step 2](#choose-where-configuration-will-be-maintained). Before binding or importing, record selected input digests and expected generated files. Verify the generated manifest and binding and retain their actual digests. Complete the applicable source, adoption and startup preference steps, then return here with the existing setup baseline.

For proven local updates, retain the accepted `reconcile --adopt-local` plan in the note and execute it with `--accept-plan`. Apply and finish ordinary configuration publication under the maintenance contract before generation or returning a reused Wiki. Use `publish --plan` if the retained plan covers the complete accepted scope. Preserve any retained commit or accepted local-result evidence for recovery.

Use `wiki prepare` under the inherited binding after refreshing the backup or reusing current evidence for that binding. When project and Wiki roots match, reconcile the ordinary project snapshot through the same recoverable adoption route if approved Setup scope covers proven local updates. If `wiki prepare` reports `needs-choice`, use [Confirm configuration changes](references/confirm-configuration-changes.md) for the Wiki backup decision and retain the exact inspection fingerprint. A decision to keep local leaves preparation and the recovery note pending. When `wiki prepare` reports `ready`, rerun the configuration gate and reestablish affected readiness if preparation changed Setup inputs. Then reuse any restored usable Wiki.

On the skipped-migration route without verified local finish evidence, establish usable project configuration from step 1 and run `python "<skill-root>/../../runtime/recommended-tools/codegraph_runtime.py" check --target "<target-root>"`. Use the scoped preparation command in step 4 if readiness is missing.

### Generate or finish the handoff

Before dispatch, save the recovery note with the Setup target, Wiki root and worktree Git directory, evidence that a usable baseline was absent, binding and authorized effects, and the prior queue state, intended mode, language and dispatch time. Pass the project target, Wiki root, binding, current maintenance evidence, any local-result limit and Setup ownership of the note to `smartkit:openwiki`. OpenWiki returns verified generation to Setup before any backup write. Record the run ID when OpenWiki starts or resumes. Resume an attributable active queue in its worktree before any Wiki backup operations. Wait for an existing operator. Verify durable completion and usable English output, including any required English follow-up.

In repository mode, use [Confirm the OpenWiki backup](references/confirm-wiki-backup.md) for any unresolved file-selection decision. Retain the `wiki save` plan JSON and the accepted file selection in the note before saving with `--accept-plan`. On retry, use the original plan to identify already saved bytes and pending receipt or publication work. Publish the verified result with `wiki publish --plan` when required. Carry forward a retained commit or accepted local-result exception. Clear the recovery note only after verifying the applicable handoff, or after completing the recorded ordinary work and verifying a reused Wiki.

If a prerequisite or operation fails, report the pending work and preserve completed configuration, Wiki state and the recovery note. Include the fallback note path when used.

Assess the complete direct project Rule set's always-loaded context cost. Recommend native `rule-<domain>` Skills only for substantial policy conditional on identifiable cases; size alone does not justify moving unconditional policy.

Make the handoff easy to inspect across these concerns:

| Concern | Report |
| --- | --- |
| Source and scope | Maintenance mode and repository entry when applicable, SmartKit source provenance, previous/resulting setup versions, migrations, enabled hosts, changed/preserved paths, and external provenance. |
| Decisions | Custom Agent source conflicts or relocations resolved during setup and the direct Rule set's context assessment. |
| Verification and limitations | Actual configuration checks, Git exclusions and already tracked paths, CodeGraph installation/index/runtime results, incomplete verification, and recovery evidence. |
| OpenWiki | The reused baseline or completed initial generation, applicable backup and remote results, or the pending step and evidence for recovery. |

Report full Setup complete when the configuration work required by the gate, applicable publication and the OpenWiki step are satisfied. For `skipped: true`, report that configuration migration was skipped and report the Wiki outcome. Include the exact saved source scope and evidence for work performed, including verified remote results or the applicable publication exception.

## Local synchronization

For the selected synchronization operation, use `smartkit:maintain-project-config` with `<maintain>` from the loaded plugin. These commands use the maintenance-owned engine; setup's `project-config`, `sync-project` and `sync-project-rules` workflow phases remain forwarding entry points to that same owner. This route performs no fetch, generation, blueprint/shared/external refresh or CodeGraph preparation. Ownership defines the prerequisites and retained boundaries; `clean` establishes configuration convergence only.

1. Check the requested scope:

   ```text
   python "<maintain>" sync-project --target "<target-root>" --check
   ```

   Broad sync requires established project-mapping ownership and unchanged external Skill declarations. Report a full-setup dependency without widening the request. For the Rule index alone, use `sync-project-rules --check`; it is available before full setup.

2. Apply the authorized scope by omitting `--check`. The Rule-index route is:

   ```text
   python "<maintain>" sync-project-rules --target "<target-root>" --check
   python "<maintain>" sync-project-rules --target "<target-root>"
   ```

   Keep exclusive access through apply and rollback. Exit 0 with `check: clean` establishes convergence; exit 1 with `check: drift` lists proposed changes; exit 2 is refusal or failure. Resolve reported causes before retrying.

3. Report operation, result, changed/preserved paths and any refusal or recovery evidence. Neither local route advances `setupVersion`.
