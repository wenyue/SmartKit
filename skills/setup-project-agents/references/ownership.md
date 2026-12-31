# Configuration ownership

## Establish project inputs

The catalog enables Codex, Cursor, Copilot and Qoder, installs declared shared Rules and Skills and requests every project blueprint. When `.agents/config.json` exists or nondefault inputs are needed, reconcile it before writing against `<skill-root>/../../setup-assets/catalog/project-config.schema.json`. The schema also governs local sync, external Skills, Agent mappings, MCP declarations and structured settings in `.codex/config.toml` and `.cursor/cli.json`. Omission uses shipped defaults.

Both local modes author in the business project. In repository mode use project evidence to edit the selected source entry and apply accepted changes through `smartkit:maintain-project-config`. Local edits need separate adoption to reach a backup. Respect `keep` exclusions during rendering. Resolve declarations or ownership that would write or retire protected files before proceeding.

## Reconcile custom Agents during full Setup

Use a current `agents` inventory or run the inspection below. Check other enabled discovery routes. Preserve behavior, model, reasoning, inheritance and host settings for every custom Agent, including undeclared and fileless roles. [Resolve conflicts or relocation](confirm-custom-agent-changes.md) with the owner. For first adoption build the manifest from inventory paths and digests per `apply --help`.

```text
python "<skill-root>/scripts/adopt_project_agents.py" inspect --target "<target>"
python "<skill-root>/scripts/adopt_project_agents.py" apply --target "<target>" --manifest "<manifest.json>"
```

For each harness choose either `native_source`, a complete document under `.agents/agents/` copied verbatim to its adapter, or structured settings with a shared prompt `source`. The native document owns its prompt and settings. Preserve undeclared host fields. Preserve recorded plugin defaults, independent sources and adapter digest protection. In repository mode adoption saves source and configuration before its guarded target transaction. Keep source evidence for recovery.

## Preserve loading behavior

Settle `ruleEntry` before authoring. It defaults to `AGENTS.md` and can select `AGENTS.local.md`. Setup and both sync operations use that choice. Initialization freezes it and the selected file. Changing the selection leaves the former file and section intact.

The selected `## Project rules` section lists every canonical English Markdown file directly under `.agents/rules/` as unconditionally required. Numeric prefixes confer no precedence. Conditional policy belongs in `.agents/skills/rule-<domain>/SKILL.md` with a matching name and nonempty discovery description. Skill discovery uses English entries. Chinese siblings are documentation. Preserve ordinary Skill and plugin discovery. Changing when a Rule loads needs separate authorization.

Replace that single section through the next level-one or level-two heading or end of file. Append if absent. Preserve a standalone opening marker such as `<!-- OPENWIKI:START -->` immediately before the next heading across blank lines. Ignore fenced examples, headings and markers. Stop on duplicate sections, ownership or digest conflicts.

## Respect ownership and retirement

Outside that section, rendering manages files and fields recorded in `.agents/smartkit.lock.json`. Preserve undeclared bytes, fields, directories and secrets. Native plugin Rules, Skills and MCP remain outside rendering even if backed up. Backup selection grants no ownership. Leave lock creation and updates to the workflow.

- **Project sources.** Agents, Rules, Skills and support remain project-owned. Each generated record names exact output paths and a fingerprint of the Rule blueprint file or whole Skill blueprint directory. Registration seals output bytes until finish. The lock carries no persistent generated-content digests.
- **Mirrors.** Include the exact Chinese sibling with each English entry, even for Rules. Earlier English-only records retain their scope. On initialization an existing unrecorded mirror needs a matching repository binding, successful local receipt, current backup and applied scope, with identical approved, source and local bytes. Preserve independent files even if identical. Revise a backed-up mirror separately through verified maintenance, apply and reinspect before a new session.
- **Retirement.** Removed blueprints retire recorded outputs. Renames retire recorded old paths and generate the new target. Omitting recorded support from a complete handoff retires it. Preserve unrecorded neighbors and resolve independent destination collisions first.
- **Local synchronization.** Preserve generated sources and blueprint records. Broad sync requires established separate ownership for project Agent adapters and MCP fields, retires recorded mappings on deletion or rename and protects shared assets and external provenance. Report missing or outdated ownership and changed external declarations as requiring full Setup. Retain digest checks for managed rendered, shared and external assets.

## Protect runtime inputs

MCP environment fields name environment variables. URLs, commands, arguments and overrides are project literals. If qualified evidence identifies a sensitive literal, stop before rendering and ask its owner to use supported indirection.

Validate and preserve MCP readiness declarations. Runtime owners check readiness. Plugin adapters and the registry own CodeGraph declarations. Use scoped preparation and require a usable index and responsive service again at finish. Preserve data and host settings, repair stale indexes separately and avoid broad installers. Hooks check readiness from durable setup state. Local sync installs nothing and prepares no runtime. Local processes, logs and indexes stay outside the setup version.
