# Let blueprints guide refresh and declare necessary project migrations

These are the accepted design boundaries for project setup refresh and migration.
Rewrite both setup-project-agents and the project blueprint-authoring Skill from their intended
outcomes, preserving required behavior rather than their previous document structure. Setup uses
an ordered workflow with explicit work and completion conditions at each step.

Each Setup Authoring Blueprint carries its own refresh preferences, concrete authoring guidance,
focus, and relevant evidence. A blueprint collecting tools or code structure can warrant frequent
updates, while one establishing processes or durable context normally changes less often. Neither
blanket reauthoring nor blanket preservation serves both purposes. Blueprint guidance must equip
the Author with concrete reference directions while preserving judgment over formulation, consistent
with [ADR 0006](0006-preserve-agent-judgment-in-artifact-authoring.md).
The implementation scope includes updating
[the blueprint-authoring Skill](../../.agents/skills/write-setup-authoring-blueprints/SKILL.md)
to require these preferences and concrete guidance, as well as revising the existing blueprints.

Record only the SmartKit release version used by the latest successful project setup. A plugin
upgrade or failed setup does not advance that record. This reuses the plugin release identity from
[ADR 0004](0004-harness-adaptation-and-contract-versioning.md), rather than introducing an independent
configuration release version. Previously initialized projects without this record require a
successful setup to establish a known baseline; do not guess their historical version.
Projects that have never used setup are not blocked merely for lacking that record.
This adds a baseline-establishment path beyond ADR 0004's historical hard cut.

Require project migration only for relevant changes to project requirements, generated results, or
their reading contract, including blueprint, configuration-format, and AGENTS.md changes. Pure
wording corrections and shared Skill changes alone do not require migration. A maintainer-facing
Skill in the SmartKit repository owns version advancement and the assessment of migration needs;
the hook consumes the declared result instead of inferring necessity from unequal version numbers.
All readiness checks share the Daily Project Check Gate, run concurrently, and aggregate findings.
Detected Codex configuration-write mismatches are handled automatically by the existing maintenance
owner after rechecking the effective value; already-satisfied values are preserved. Other readiness
actions retain their shared consent request. A reported problem requiring a decision temporarily
pauses ordinary work; the user may explicitly decline or defer its action and continue the original task. This includes missing setup
baselines and Required Project Migrations. Deferral preserves unresolved findings and never advances
the Project Setup Version. Already authorized actions addressing the findings may continue without
another approval request. Keep host-native hook delivery and the shared daily-check behavior.
Migration guidance belongs in the setup Skill's references and briefly states the main changes
and required project actions; add migration
entries only when migration is necessary.

For a Git-tracked, project-shared configuration with a known local setup version, the startup
hook checks the cached default branch of `origin` before requesting a migration. If that branch
already covers the latest required migration, the hook stays silent. If the cache is missing
or behind, the hook resolves the remote default and fetches its branch once. A failed refresh
reports that the upstream version could not be verified. This check leaves the working tree,
its setup version and the daily check schedule intact.

Retain necessary migration entries across releases. When a project skips versions, setup gathers
all applicable requirements between its recorded version and the target and satisfies them in one
upgrade, respecting required ordering without requiring installation of every intermediate plugin
release. Advance the project's setup version only after the entire upgrade succeeds.

Every full setup discovers and brings all project-defined Agents under setup management, preserving
their instructions, permissions, tool settings, and host-specific behavior. Material conflicts name
both sources, differing fields and values, consequences of the alternatives, and the user decision
needed; preserve those files and do not declare full success until the conflict is resolved.

The project owns its Agents' model and reasoning settings, including the choice to inherit them.
Full setup adopts existing native Agent definitions verbatim. Maintenance renders project-owned
declarations and copies selected backup files with their settings intact. A new model release
alone does not require project migration. When a delegated task leaves model selection open,
the active Harness rule guides the parent Agent's choice for that task.
