# Project Migrations

The adjacent `migrations/` directory is the sole source of migration versions. Each English `major_minor_0.md` identifies one migration. Its `major_minor_0.zh-CN.md` mirror and optional `major_minor_0.py` script add no migrations. Discovery never runs scripts. Use Setup to invoke them only as directed by their guides, respecting preview and approval requirements.

## Select migrations by version

Inspection and in-place upgrades discover guides in the installed SmartKit release without consulting Git history. Baseline establishment follows the initialization session protocol.

Compare the numeric major and minor components (`a.b`) only. Select every guide after the recorded `setupVersion` through the selected source release, inclusive of the source. Read them before affected operations and apply them in ascending order in one full Setup. Keep the original recorded value available for guide-specific decisions. When no guide applies to an initialized project, leave its version unchanged. Successful initialization or upgrade with `a.b.c` records `a.b.0`.

## Establish the baseline without inventing history

An existing `.agents/smartkit.lock.json` without `setupVersion` needs a full setup to establish its baseline. Preserve the existing ownership record and project content; do not guess its prior version. A project without that initialization record is not blocked by the setup check.

Missing `maintenance` does not change this classification: ask once for its source choice during explicit full setup, save that choice, and preserve it on later upgrades. This choice requires neither guessing an old setup version nor inventing a release migration.

## Resolve conditional Rule declarations

Full setup and both local operations reject legacy conditional Rule declarations, including conditional rows in the selected Rule entry. Before retrying, obtain separate authorization to move the policy into a rule-led Skill and update or remove the old declaration.

## Retain necessary guides and apply them to the right source

Keep each required guide and its accompanying script available for supported upgrades. Explain the affected project state, required actions and completion checks in the guide. Omit wording-only changes and shared Skill changes requiring no project action.

In repository mode, assess each migration against the business project and its bound configuration entry. The entry owns the selected backup files. An ordinary migration retains that binding; a requested source switch requires a separate comparison of the two sources.
