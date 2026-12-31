# Save verified configuration

Use the accepted [binding](binding.md). In either local mode finish with Git coverage checks. Repository saves include a scoped commit and normal push unless the user requests a local result. Keep the same binding, persistent checkout and accepted evidence through publication.

## Scope and initial import

`manifest.json` selects target-relative `files` and recursive `directories` under `files/` independently of rendering ownership and `ruleEntry`. Select complete directories and standalone root files. Separate shared and personal contents first. Review whole files, including native settings, MCP, `.agents/config.json` and machine paths. Store secrets in credential facilities. Exclude receipts and ownership locks from backups. Git omits empty directories.

For an authorized first import verify the complete selection before binding. Add `--initialize-entry` for a new empty entry and repeat `--file` or review the defaults. Selecting `.agents/` includes the resulting binding. A later `keep` choice cannot undo an import. Verify the result and retain imported paths and manifest for publication. Report any source work left by a failed bind.

## Existing entry

Refresh and use read-only `reconcile` or reuse current evidence. `update` can fast-forward past nonoverlapping edits. Stop on refresh failure. Compare `source_fingerprint` and `scope` with prior evidence. Save authorized verified files for uncontradicted `local_updates_only`. Resolve upstream changes or uncertain direction first. Skip adoption when scope and files match.

Check complete reviewed contents and staged, unstaged, untracked and outgoing work affecting backup paths and manifest. Preserve unrelated pending work. Obtain acceptance for scope changes, including deletion of declarations. Adoption can rewrite a manifest without changing selection.

```text
python "<maintain>" adopt --target "<target>" --file "<path>" --accept-existing "<fingerprint>" > "<plan.json>"
```

Use the current inspection fingerprint for selected differing files. Outside inspection, exact-path adoption without that guard needs accepted expansion, a stable reviewed file and verified destination. Excluded host settings stay outside adoption.

For all proven local changes, preview `reconcile --adopt-local` and repeat with `--accept-plan` and the reviewed plan fingerprint. Use `adopt --all` only for an authorized whole-scope refresh including removal of missing file declarations.

## Agreement and publication

When the effective scope matches, record agreement with `apply` without a difference token. Resolve remaining differences before publication.

Before every push or retry verify authority, checks, agreement, repository access and current visibility via `gh api --hostname "<host>" "repos/<owner>/<repository>"`. Binding alone grants no push authority. Defer on unknown visibility. For public repositories remind the user that complete files, history and included Wiki content can expose sensitive information.

```text
python "<maintain>" publish --target "<target>" --plan "<plan.json>" --message "Update project configuration"
```

Use accepted adoption JSON or repeated `--path` for exact repository-relative changes including imports, manifest and deletions. Use `wiki publish` for Wiki scope. The command verifies plan digests, scope, agreement and remote result. There may be nothing new to publish.

On failure preserve the commit and revalidate hook changes. Retry with `--commit` only when current source, target and remote evidence verify it. Pass any accepted `--plan` again with `--commit`.
