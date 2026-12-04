# OpenWiki Handoff

Full setup delivers a usable Wiki at the absolute Git top-level of the business checkout. Setup owns the first-run handoff. `smartkit:openwiki` owns the generation queue and pages, and `smartkit:maintain-project-config` owns binding, backup and publication.

## Decide whether generation is needed

Inspect the actual pages, `openwiki/.last-update.json` and any active `openwiki/.run.json`. A usable completed baseline can be reused, including during an independent refresh whose `previousLastUpdate` establishes that baseline. Leave independent work with its operator. If a baseline is missing, complete a first run. If Setup already started that work, resume it from its recovery note. When prior work cannot be attributed, preserve it and report the unresolved state.

Look for `smartkit-setup-openwiki` in this worktree's Git directory (`git rev-parse --absolute-git-dir`). The fallback for protected Git metadata is `recovery` in the private system temporary directory `smartkit-setup-openwiki-<digest>`, where the digest is SHA-256 of the canonical absolute Git directory path encoded in UTF-8 without a trailing newline. Check both locations and the fallback's privacy. Use a matching note for this worktree and binding and preserve any conflicting note.

## Hand off the first run

| Handoff | Required evidence |
| --- | --- |
| Setup to configuration maintenance | The business target, Git root, accepted binding or binding transition, authority for Git-root writes and verified source scope. Record these before preparatory writes. For an initial binding/import, record selected input digests and expected outputs, then verify the resulting manifest, binding and digests. Retain accepted reconciliation plans, source changes and any pending publication in the note. |
| Setup to OpenWiki | The target, root, binding, preparation evidence, any accepted local-result limit and Setup's ownership of the note. Before dispatch record evidence of a missing baseline, prior queue state, intended mode, language and dispatch time. Record the run ID when available. |
| OpenWiki to Setup | Durable run completion and usable English pages for this worktree. OpenWiki returns the result before any backup write. Match the run or dispatch evidence to the queue or finalized page manifest when resuming. |
| Setup to maintenance | In repository mode retain the accepted file selection and `wiki save` plan in the note before saving with `--accept-plan`. Verify the receipt and required `wiki publish --plan` result or the maintenance owner's applicable exception. Both local modes use their established Git treatment. |

Finish pending ordinary configuration work under its accepted scope before returning a reused Wiki or starting generation. If Wiki work still needs a first binding after configuration migration was skipped, establish it through the Setup entry's maintenance choice, reconcile the ordinary source, apply accepted changes and close applicable publication. Preserve accepted plans or commits for retry.

For a new run, invoke maintenance's `wiki prepare` with the bound project as target. Resolve [configuration differences](confirm-configuration-changes.md) through maintenance. A decision to keep local leaves a differing preparation pending. Recheck any affected configuration inputs after preparation and reuse a usable restored Wiki. When the migration gate skipped setup and local finish has not established readiness, verify usable configuration and run `python "<skill-root>/../../runtime/recommended-tools/codegraph_runtime.py" check --target "<target-root>"` before generation. Use the Setup entry's scoped CodeGraph preparation when necessary.

Resume an attributable active queue in its own worktree before Wiki backup operations. If no dispatch occurred, check again for a usable baseline. Use `smartkit:openwiki` to run, resume and verify generation. Use [Confirm the OpenWiki backup](confirm-wiki-backup.md) for an unresolved backup selection. Recover from the recorded plan and retained commit when a save or publication is incomplete.

Clear the note only after the applicable generation and maintenance handoffs are verified, or after verifying the reused Wiki and completing recorded ordinary work. Report any pending operation, preserved evidence and note location.
