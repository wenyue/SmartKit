# Project Migrations

Version-specific migration guides live in `migrations/`, beside this file, with one guide such as `1_2_35.md` (replace version dots with underscores in the filename only) per release that requires migration. Read the applicable guides from the implementation performing this configuration operation before authoring project content. The machine-readable declarations in `setup-assets/catalog/migrations.json` identify releases that require project changes; a newer SmartKit release alone does not require migration. Apply every entry after the project's successful `setupVersion` through the selected source release, in order, in one full setup. No intermediate plugin installation is needed.

## Gate setup by declared migrations

If no migration guide is newer than the project's successful `setupVersion`, the project needs no migration.

Inspection and in-place upgrades use the loaded SmartKit release. Baseline establishment follows the initialization session protocol.

## Establish the baseline without inventing history

An existing `.agents/smartkit.lock.json` without `setupVersion` needs a full setup to establish its baseline. Preserve the existing ownership record and project content; do not guess its prior version. A project without that initialization record is not blocked by the setup check.

Missing `maintenance` does not change this classification: ask once for its source choice during explicit full setup, save that choice, and preserve it on later upgrades. This choice requires neither guessing an old setup version nor inventing a release migration.

## Resolve conditional Rule declarations

Full setup and both local operations reject legacy conditional Rule declarations, including conditional rows in the selected Rule entry. Before retrying, obtain separate authorization to move the policy into a rule-led Skill and update or remove the old declaration.

## Retain necessary guides and apply them to the right source

Keep historical necessary declarations and their guide files. Each version file explains the change and required project action; shared Skill changes and wording-only edits do not belong here. Add new version guides to the directory without duplicating a release list in this entry.

In repository mode, assess each migration against the business project and its bound configuration entry. The entry owns the selected backup files. An ordinary migration retains that binding; a requested source switch requires a separate comparison of the two sources.
