# Complete the first OpenWiki

Use the business checkout’s absolute Git root. Setup owns the handoff and recovery note. `smartkit:openwiki` owns generation and pages. `smartkit:maintain-project-config` owns binding, backup and publication.

## Reuse or resume

Inspect pages, `openwiki/.last-update.json` and any active `openwiki/.run.json`. Reuse a completed usable baseline, including one proven by `previousLastUpdate` during independent refresh. Leave independent work with its operator. Preserve and report unattributed work.

Check both recovery locations. Use `smartkit-setup-openwiki` under the worktree’s Git directory (`git rev-parse --absolute-git-dir`). For protected Git metadata the fallback is `recovery` in the private system temporary directory `smartkit-setup-openwiki-<digest>`. Verify privacy. The digest is SHA-256 of the canonical absolute Git directory path encoded in UTF-8 without a trailing newline. Match worktree and binding and preserve conflicting notes.

Before preparatory writes, record target, Git root and write authority, binding or accepted transition and verified scope in the recovery note. Before first binding or import also record input digests and expected outputs. Afterwards verify the manifest, binding and digests. Keep accepted plans, source changes and pending publication in the note.

Finish recorded ordinary configuration work before returning an existing Wiki or starting generation. After skipped migrations, if Wiki work needs a first binding, follow the Setup entry’s repository and startup choices, resolve the [mode](choose-maintenance-mode.md), reconcile the source, apply accepted changes and close applicable publication. Keep plans and recoverable commits.

## Complete a missing baseline

1. For a new run ask maintenance for `wiki prepare` targeting the bound project. [Resolve differences](confirm-configuration-changes.md). Deferral leaves preparation pending. Recheck affected inputs and reuse any usable restored Wiki. After skipped configuration work without readiness evidence, verify usable configuration and run `python "<skill-root>/../../runtime/recommended-tools/codegraph_runtime.py" check --target "<target>"`. Use scoped CodeGraph preparation when needed.
2. Resume attributable work in its owner’s worktree before backup. Before first dispatch recheck baseline absence and record it with queue state, mode, language and dispatch time. Pass OpenWiki the target, root, binding, preparation evidence, local-result limits and Setup’s note ownership. Record the run ID when available.
3. Require durable completion and usable English pages for this worktree before backup. On resumption match run or dispatch evidence to the queue or final page manifest.
4. Local modes retain established Git treatment. In repository mode [settle the selection](confirm-wiki-backup.md) and record it and the `wiki save` plan before saving with `--accept-plan`. Verify receipt and `wiki publish --plan` result or applicable maintenance exception. Recover from retained plans and commits.

Clear the note after verified generation and maintenance handoffs or verified reuse and completion of recorded work. Otherwise report pending work, retained evidence and note location.
