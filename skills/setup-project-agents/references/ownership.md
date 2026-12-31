# Ownership

The catalog and project schema define supported inputs. Recorded ownership limits what rendering can replace or retire. Preserve independent content. Restoration follows the accepted backup scope.

## Establish project inputs

The shipped catalog enables Codex, Cursor, Copilot and Qoder. It installs declared shared Rules and Skills and every catalog-declared project blueprint. Optional project configuration adds external Skills, project Agents, MCP servers and supported project-level host settings.

When `.agents/config.json` exists or accepted intent needs non-default inputs, reconcile or create that project-owned file before authoring using the loaded plugin's schema: `<skill-root>/../../setup-assets/catalog/project-config.schema.json`. Absence means shipped defaults; a missing `maintenance` choice remains readable and is resolved during explicit full setup. The same schema governs local synchronization and defines external Skill sources, project Agent mappings, MCP declarations and supported host settings. Settings currently address structured fields in `.codex/config.toml` and `.cursor/cli.json`; their renderer preserves undeclared fields.

The schema's optional `ruleEntry` selects the file containing the generated `Project rules` section. Omission retains `AGENTS.md`; select `AGENTS.local.md` when project policy requires a local entry. Settle this choice with the other canonical inputs before authoring.

### Configuration sources and restoration

Use `smartkit:maintain-project-config` for source selection, binding, backup scope, restoration, local synchronization, Git exclusions and publication. In `local` and `local-only` modes author in the business project. In `repository` mode use evidence from that project to edit the selected source entry and apply accepted changes through maintenance.

Restore files in the effective scope intact, including selected native configuration, generated files and the Rule entry. The rendering lock neither filters nor regenerates them. Under the maintenance receipt’s `keep` choice, exclude the same host files from rendering. Stop if declarations or previous ownership would write or retire them. Resolve the conflict with the owner before proceeding.

A restored `.agents/config.json` may carry a binding and `setupVersion`. Only a matching successful local receipt establishes prior application. It grants no rendering ownership. A copied version cannot establish a local baseline or runtime readiness.

Session hooks do not discover missing configuration or prompt for restoration. Repository startup synchronization defaults off and requires a valid binding and explicit local opt-in. Preserve the recorded preference.

### Setup completion and source validation

On successful local configuration finish with SmartKit `a.b.c`, Setup records the migration baseline `a.b.0` in `setupVersion`. Leave updates to the public workflow, which writes it only after CodeGraph readiness and configuration convergence (and session cleanup when establishing a baseline) while preserving other project configuration values. The [Setup entry](../SKILL.md#9-complete-openwiki-and-hand-off) governs overall completion, including the OpenWiki result and any applicable publication. Session hooks use the durable project record to require a fresh local CodeGraph check.

For initialization use [Preflight](session-protocol.md#preflight) before `start` freezes the validated installation and project inputs.

### Project artifacts and native Agent adoption

Project Agents, Rules and Skills remain project-owned, including generated sources, supporting files and additional discoveries under `.agents/rules/` and `.agents/skills/`. A target edit needs separate adoption to reach a backup.

Native plugin Rules, Skills and MCP stay outside setup rendering even when selected for full-file backup.

Project custom Agents discovered in native host directories must be reconciled during full setup, including undeclared ones. The `native_source` harness branch preserves a complete native document under `.agents/agents/` and copies it verbatim to its adapter; that source alone owns its prompt and settings. It is exclusive with structured settings for that harness. A shared prompt `source` is required only for harnesses using the structured branch. Existing recorded plugin defaults retain their owner. The adoption helper's guarded import preserves independent canonical content and existing adapter digest protection; it does not authorize rewriting an ownership record. In repository mode, it saves accepted source and configuration changes to the entry before its guarded target transaction under the maintenance Skill's backup contract, retaining source evidence when target recovery is needed.

## Preserve the policy's loading meaning

Each canonical English Markdown file directly under `.agents/rules/` is an unconditional required Rule. The owned section in the selected Rule entry lists these paths in one required list. A sibling `<stem>.zh-CN.md` is documentation and stays out of that list. Numeric filename prefixes carry no category or precedence.

Conditional policy belongs in a native `.agents/skills/rule-<domain>/SKILL.md`. Its frontmatter name matches its folder, and its nonempty model-facing description supports discovery. Skill discovery uses the English `SKILL.md` entry. Its `SKILL.zh-CN.md` sibling is documentation. Ordinary project Skills keep their existing discovery behavior. Harness-native plugin Rules retain their own loading policy.

Changes to when a Rule loads require separate authorization. Fenced examples are not operative index rows.

## Distinguish reauthoring from recorded retirement

For each generated Rule or Skill, `.agents/smartkit.lock.json` records its blueprint fingerprint and exact output paths, including supporting files. It stores no persistent digests of their contents. Every full session requests the complete current blueprint set; use existing content and current project evidence to preserve qualified intent during assessment and any necessary revision. An unchanged complete handoff preserves exact bytes.

Record the English entry and its Chinese sibling together, including the Rule mirror as a supporting output. Earlier English-only records retain their scope.

During first initialization, an existing unrecorded mirror can stay in place only when the repository binding, local receipt, current source and applied scope agree and the accepted output matches the backed-up and local bytes exactly. Preserve independent files, even identical ones without that evidence. If a backed-up mirror needs revision, resolve it separately through verified configuration maintenance, apply the accepted revision and reinspect before a new session. Leave unresolved collisions pending.

A Skill blueprint's fingerprint covers its complete source directory; a Rule blueprint's covers its entry file. Private-session registration separately seals output bytes until finish. This temporary seal protects the accepted handoff during application without preventing project-owned edits between sessions.

Blueprint removal retires its recorded outputs. A renamed catalog target retires old recorded paths and generates the current destination. A supporting output omitted from a new complete handoff is retired; unrecorded supporting files remain project-owned. Exact records bound retirement, so nearby or apparently obsolete files do not acquire removal authority by association. An existing independently owned file at a new target remains a collision to resolve under the ordinary preservation rules.

The maintenance-owned project synchronization preserves generated sources and blueprint records. Full setup separately records project Agent adapters and MCP fields from shared/default ownership. Broad local sync needs that established record; an older or absent record requires full setup first. It retires recorded project mappings on declaration deletion or rename. Recorded ownership protects shared assets and preserves external provenance. Changed external Skill declarations require full setup; a local synchronization refusal reports that prerequisite without invoking it.

Setup rendering and deliberate local synchronization retain digest protection for managed rendered, shared and external assets. Within a frozen session, setup-relevant target drift is governed by the [Full Session Protocol](session-protocol.md).

## Preserve unowned bytes and structured fields

During setup rendering and deliberate local synchronization, setup owns only files and structured fields recorded in `.agents/smartkit.lock.json`, plus one `## Project rules` section in the file selected by `ruleEntry`. Full setup, broad local synchronization and Rule-index-only synchronization use the same selection; baseline establishment freezes that selection and the selected entry as session evidence. A backup selection grants no additional rendering ownership. Rendering replaces the section through the next level-one or level-two heading, or file end, and appends it when absent. A standalone managed-block opening marker such as `<!-- OPENWIKI:START -->` immediately before that next heading, with only blank lines between, stays with the following section. Fenced headings and markers do not define section boundaries. Duplicate Project rules sections in the selected entry, ownership conflicts or digest conflicts stop setup before replacement.

Preserve the unselected entry and every byte outside the selected owned section, as well as every undeclared file, field, directory and secret value. Changing `ruleEntry` selects a new destination; it does not move or remove an existing section or delete the former entry. MCP environment fields name environment variables; URL, command, argument and override literals remain project input. An arbitrary string is not evidence of a secret. When qualified repository evidence identifies a real sensitive literal, stop before rendering and ask its project owner to replace it with supported indirection.

Preserve and validate MCP readiness declarations. Their runtime owners execute checks. For full setup, use the scoped `setup-codegraph` command and verify readiness again at finish. `--approved` records existing authority to install CodeGraph, index the target and start its runtime. Require a usable index and a responsive service. Preserve existing data and independent host settings. Repair stale or incomplete indexes separately and avoid broad host installers. Plugin MCP adapters and registry own the CodeGraph declaration. Hooks only check readiness.

Local synchronization installs no dependencies and prepares no runtime. A `clean` local check covers the requested rendering scope only. CodeGraph databases, processes and logs are local runtime evidence outside the project setup version.
