# Project Migrations

The `migrations/` directory beside this file is the sole source of migration versions. Each English `major_minor_patch.md` guide identifies one migration. For example, `1_2_35.md` identifies `1.2.35`. Its `1_2_35.zh-CN.md` mirror adds no migration. A matching `1_2_35.py` is optional. Discovery never runs it. Invoke it explicitly through Setup as directed by the guide, observing its preview and approval requirements.

## Select migrations by version

Inspection and in-place upgrades discover guides in the installed SmartKit release without consulting Git history. Baseline establishment follows the initialization session protocol.

Before authoring project content, read every guide after the project's successful `setupVersion` up to and including the selected source release. Apply them in version order in one full setup without installing intermediate releases. If no guide falls in that range, the project needs no migration.

## Establish the baseline without inventing history

An existing `.agents/smartkit.lock.json` without `setupVersion` needs a full setup to establish its baseline. Preserve the existing ownership record and project content; do not guess its prior version. A project without that initialization record is not blocked by the setup check.

Missing `maintenance` does not change this classification: ask once for its source choice during explicit full setup, save that choice, and preserve it on later upgrades. This choice requires neither guessing an old setup version nor inventing a release migration.

## Resolve conditional Rule declarations

Full setup and both local operations reject legacy conditional Rule declarations, including conditional rows in the selected Rule entry. Before retrying, obtain separate authorization to move the policy into a rule-led Skill and update or remove the old declaration.

## Retain necessary guides and apply them to the right source

Preserve published migration guides and their accompanying scripts. Each version file explains the change and required project action; shared Skill changes and wording-only edits do not belong here. Add new version guides to the directory without duplicating a release list in this entry.

In repository mode, assess each migration against the business project and its bound configuration entry. The entry owns the selected backup files. An ordinary migration retains that binding; a requested source switch requires a separate comparison of the two sources.
