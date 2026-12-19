---
name: upgrade-smartkit
description: Assess how an automated SmartKit upgrade affects existing projects and prepare any required Setup migration.
disable-model-invocation: true
---

# Upgrade SmartKit

Decide whether existing projects need to migrate and prepare the release inputs for GitHub Actions. A version change alone does not require projects to run Setup again.

This project-local Skill maintains the SmartKit repository. An assessment ends with a proposal; an authorized upgrade follows the sequence below. Publication, installation, commit, and push retain their own authorization.

## 1. Establish the baseline, target, and release scope

Inspect the working tree, index, root [VERSION](../../../VERSION), and existing version edits. Preserve unrelated work and an already accepted target. Resolve material uncertainty about the requested version before changing release inputs.

Establish the preceding published release from repository release records or a verified release tag, and resolve its commit. Compare that release with the complete intended new release, including its staged and unstaged changes. Current `HEAD`, a local version edit, or the newest-looking tag alone does not establish what projects already use. If the baseline is unknown, report the missing evidence before deciding that migration is unnecessary.

Retain the known baseline and target identities, complete release scope, and existing-work record so later checks can distinguish this task's changes.

## 2. Decide what existing projects need

Trace the complete release delta through [setup ownership](../../../skills/setup-project-agents/references/ownership.md), catalogs, blueprints, project configuration schema, entry templates, and setup behavior. Discover related project decisions through the repository's documentation conventions when they explain the contract. A changed filename or blueprint fingerprint is a reason to investigate, not a migration decision.

Require migration when a change affects existing setup's requirements, generated results, or reading contract. Identify what an initialized project would retain and why that state would fail the new contract.

| Change | How to assess it |
| --- | --- |
| Substantive blueprint requirement, incompatible configuration format, required `AGENTS.md` loading, or incompatible project-defined Agent configuration | Determine the required change to existing project state. |
| Blueprint typo | Valid existing outputs can remain usable; a textual delta alone does not require migration. |
| New shared Skill or newly available model | Neither change alone requires a migration. |

Account for every relevant release change as requiring migration or remaining usable without it, with its concrete project consequence. Resolve uncertain compatibility through the owning source or a targeted check. Complete this decision only when it covers the whole release; a version mismatch is not enough evidence.

## 3. Maintain necessary migration instructions

Before editing records, read [the migration guide](../../../skills/setup-project-agents/references/migrations.md) and [catalog](../../../setup-assets/catalog/migrations.json). Read applicable version guides before deciding their actions. The overview owns applicability and discovery; the catalog associates each necessary migration version with its independent guide.

When migration is necessary, add an English guide for the next minor version under `skills/setup-project-agents/references/migrations/`. For example, to advance from `1.2.38` to `1.3.0`, add `1_3_0.md` and `1_3_0.zh-CN.md`, plus `1_3_0.py` if a script is required. GitHub Actions generates the migration declaration from the new guide. Keep the overview free of version entries.

Write for the Agent upgrading an affected project: which project state is affected, what must change, and how to recognize completion. Include prerequisites, ordering constraints, or manual source changes only when they matter to successful upgrade. Refer to owning instructions for execution details already supplied by setup or an invoked writer. Exclude internal-only changes and changes needing no attention from that Agent. A changelog alone cannot make the required action executable or expose the missing project decision.

### Preserve history while reconciling an unpublished release

Retain necessary published migration identities and history so projects can skip releases and satisfy all applicable requirements in one setup. Read earlier applicable entries; explain dependencies and superseded actions without requiring installation of every intermediate plugin version.

Before editing a draft, confirm it belongs to the same unpublished release. If it conflicts with a published migration, resolve the release decision first and preserve the published record. Update the guide and related files if migration remains necessary. Otherwise explain why and remove only obsolete drafts for this release within authorized scope, preserving independent edits. If ownership or removal authority is unclear, retain the files and report the issue before continuing.

## 4. Verify the automated upgrade and hand off

Leave `VERSION`, synchronized version fields and `setup-assets/catalog/migrations.json` unchanged in the PR. Check existing version agreement from the repository root. If the check fails, identify and report the drift before proceeding.

```bash
python scripts/sync_plugin_version.py --check
```

Once new or changed first-party English Skill references in this release are final, or an unpublished guide has been retired, use the mirror-only route of `smartkit:write-rules-and-skills` for their Chinese companions. Supply the authorized source-to-mirror mappings, including any moves or deletions, and preserve published guide history.

Run applicable checks from [CI](../../../.github/workflows/test.yml) and review the PR's upgrade preview. Confirm that an ordinary change increments only the patch version and that a new migration guide increments the minor version and resets the patch to zero. Verify generated declarations resolve to matching guides and required scripts and preserve migration history. If another migration lands first, recheck the target version and draft filenames. Report any verification gaps if the preview is unavailable or checks fail.

Review the complete diff against the published baseline and existing-work record. Run `git diff <comparison-point> --check`, covering new files too. Report the baseline, expected version, changed paths, migration decision and reasons, applicable guides and verification results. GitHub Actions commits the generated files only after CI passes on `master`. The PR preview establishes neither publication nor advancement of any project's recorded Setup version.
