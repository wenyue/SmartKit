# Project Migrations

Version-specific migration guides live in `migrations/`, beside this file, with one `<version>.md` file per release that requires migration. Read the applicable guides from the implementation performing this configuration operation before authoring project content. The machine-readable declarations in `setup-assets/catalog/migrations.json` identify releases that require project changes; a newer SmartKit release alone does not require migration. Apply every entry after the project's successful `setupVersion` through the selected source release, in order, in one full setup. No intermediate plugin installation is needed.

## Gate setup by declared migrations

If no migration guide is newer than the project's successful `setupVersion`, the project needs no migration.

Inspection and in-place upgrades use the loaded SmartKit release. Baseline establishment follows the initialization session protocol.

## Upgrade in place

Use the installed release's catalog, migration guides, complete blueprint resource directories and public writer. Before editing, inspect staged, unstaged and untracked files at the affected paths. Establish which edits already exist and how to preserve them. Use each migration guide to plan required changes outside the blueprint outputs, including retained Rules that refer to a retiring path. Have their owners complete authorized corrections before the definitive preview. An independently owned destination or an edit whose ownership cannot be established needs its owner's decision.

```text
python "<skill-root>/scripts/workflow.py" upgrade --target "<target-root>"
```

Preview the complete output selection and retain the returned `fingerprint` before authoring. The default keeps each current blueprint entry and its previously recorded supporting outputs. To add or retire a supporting output, pass one `--output` per path in the complete resulting set, across all blueprints, to both preview and finish. Omission of a recorded support file can retire it. Keep existing files available to read while deciding what each migration must preserve.

Read every applicable migration in order. Assess each current blueprint against existing content and project evidence. Give the installed `smartkit:write-rules-and-skills` one Candidate per blueprint, its complete resources including fixed-content declarations, the accepted output paths, project-specific obligations and the dependency order. Writers edit their authorized canonical paths directly. Retain unchanged valid files and independently owned content. The upgrade needs no private candidate directory, registration or SmartKit source fetch. When the project declares external Skill sources, finish fetches those sources into disposable acquisition storage. Reuse existing authority for that effect or settle it before finish; an offline-only request leaves this step pending.

In local modes, author in the project. In repository mode, start from a reconciled binding, author backed-up configuration in its selected source entry, and apply accepted differences with `smartkit:maintain-project-config` so source and target agree before finish. Resolve any required backup-scope change through that owner. Retain exact source changes for publication.

Require every writer's final `COMPLETE`, run each blueprint's required checks, and check the complete result together. Run the installed writer's `scripts/check_candidate.py` once on every surviving generated Markdown file together, resolving links from their final project paths. Inspect links, including relative paths and fragments, and active instructions against the preview's `retired_outputs`: a link resolving on disk to a file in that list fails the check. Return each affected Candidate to its writer for a fresh `COMPLETE`, and repeat the whole-set checks on the revised files. Review the actual edits against the pre-existing work, including new files. Then finish with the original preview fingerprint and identical output selection:

```text
python "<skill-root>/scripts/workflow.py" upgrade --target "<target-root>" --finish "<fingerprint>"
```

Finish checks the project, renders managed configuration and verifies convergence before recording `setupVersion`. Verify the resulting version, installed paths and Rule index, then complete publication and OpenWiki under the existing binding. On failure, compare the working files with their pre-upgrade state and report the failed check, actual edits and recorded version. Preserve the original fingerprint and authorized edits, including new files. Repair the cause, rerun the affected checks, and retry finish with that fingerprint when it remains valid.

If protected inputs changed, review the differences before a fresh preview. A new output authored since preview still lacks an ownership record and will trigger a collision. Preserve it and resolve the collision with its owner before retrying. Where relocation is authorized, preserve the proven new output at an agreed safe path, preview the now-vacant destination, restore the approved bytes and recheck before finish. In repository mode keep both copies and their receipt reconciled through the maintenance owner. If ownership or a safe recovery path is uncertain, leave the upgrade pending.

## Establish the baseline without inventing history

An existing `.agents/smartkit.lock.json` without `setupVersion` needs a full setup to establish its baseline. Preserve the existing ownership record and project content; do not guess its prior version. A project without that initialization record is not blocked by the setup check.

Missing `maintenance` does not change this classification: ask once for its source choice during explicit full setup, save that choice, and preserve it on later upgrades. This choice requires neither guessing an old setup version nor inventing a release migration.

## Resolve conditional Rule declarations

Full setup and both local operations reject legacy conditional Rule declarations, including conditional rows in the selected Rule entry. Before retrying, obtain separate authorization to move the policy into a rule-led Skill and update or remove the old declaration.

## Retain necessary guides and apply them to the right source

Keep historical necessary declarations and their guide files. Each version file explains the change and required project action; shared Skill changes and wording-only edits do not belong here. Add new version guides to the directory without duplicating a release list in this entry.

In repository mode, assess each applicable migration using the business project and its selected source entry. Revise portable inputs in the entry, apply them under existing ownership guards, and then perform the full setup that establishes the new local baseline. A user-requested source switch has its own comparison and preservation work; an ordinary migration retains the binding.
