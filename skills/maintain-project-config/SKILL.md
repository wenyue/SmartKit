---
name: maintain-project-config
description: Maintain project Agent configuration. Use to inspect or change its maintenance binding, edit and verify local configuration, save or restore a backup, run enabled startup synchronization, or handle configuration work requested by Setup or OpenWiki.
---

# Maintain Project Config

Use the requested operation within the user’s or caller’s authority. Full Setup controls its own source-first sequence. Reuse settled choices and valid evidence. Before initializing over existing configuration, obtain the user’s replacement decision.

Resolve `<maintain>` to the loaded plugin’s `skills/maintain-project-config/scripts/maintain.py`. Use `python "<maintain>" --help` and subcommand help for options, and `setup-assets/catalog/project-config.schema.json` in that plugin for declarations. Hold exclusive access to source and target during writes.

Set `<target-root>` to the business project. Configuration prepared from the primary checkout is read-only in task worktrees. Only its authorized owner maintains it, targeting the same project path relative to the primary checkout. Links grant no authority and do not redirect commands.

Report findings, changed files, checks and outstanding prerequisites. Distinguish the backup, local receipt and publication results, including unknown or skipped effects. On failure or missing resources, preserve work on both sides, defer dependent steps and continue independent authorized work.

- [Inspect or choose a binding](#inspect-or-choose-a-binding) or [edit, render, or check local configuration](#edit-and-verify-in-the-project).
- [Save already verified configuration](#save-verified-configuration) or [publish an accepted scope or retry a verified commit](#publish-or-retry-the-verified-scope).
- [Restore an explicitly chosen backup](#restore-an-explicitly-chosen-backup) or [synchronize on enabled startup](#synchronize-on-enabled-startup).
- [Prepare or save the Git-root OpenWiki](#prepare-and-save-the-git-root-openwiki).

## Inspect or choose a binding

`inspect` reads local state without fetching. Reuse a valid binding unless switching or choosing a [restore source](#restore-an-explicitly-chosen-backup). When the mode is undecided, present all three choices in the user’s language. Legacy bindings or file-level backup scopes require Setup migration before ordinary maintenance.

```text
python "<maintain>" inspect --target "<target-root>"
```

| Mode | Stored value | Where configuration stays |
| --- | --- | --- |
| Project shared | `local` | In the project for sharing through business Git. |
| This machine only | `local-only` | In the project with local Git exclusions. |
| Separate configuration repository | `repository` | In the project with local exclusions, backed up in a personally owned GitHub repository. |

Use `--replace-binding` only for an accepted switch after resolving outstanding differences, including a nested project’s Git-root Wiki. Preserve existing entries and work. If the parent’s exclusions must stay unchanged, see [project-owned ignore rules](#use-the-projects-own-git-ignore-rules).

```text
python "<maintain>" bind --target "<target-root>" --mode local
python "<maintain>" bind --target "<target-root>" --mode local-only
python "<maintain>" bind --target "<target-root>" --mode repository --repository "<repository>" --branch "<branch>" --entry-directory "<relative-directory>"
```

For `repository`, establish access through Git and `gh` as the personal owner on the selected GitHub or GitHub Enterprise host. Use `owner/repository` for github.com or a credential-free HTTPS URL. Ordinary `bind`, `publish` and `wiki publish` verify identity and personal ownership for any visibility. `update` verifies checkout and fetch. Check ownership separately if uncertain.

Confirm the repository, branch and exact repository-relative `--entry-directory` (`maintenance.entryDirectory`). Never infer it from project identity. Verify the regular `manifest.json` on the selected remote branch for a fresh clone or in the refreshed persistent checkout including accepted unpublished work. A backed-up `.agents/config.json` must agree with the binding. A missing manifest stops ordinary binding. Only an authorized [initial import](#initial-import) uses `--initialize-entry` in a new empty directory.

Create a missing repository only with explicit permission. Use `bind --create-repository` for private creation by default. Creation alone does not import files. For explicitly authorized public creation, first check that `gh api --hostname "<host>" user --jq .login` matches the selected owner. Run `gh repo create "<owner>/<repository>" --public` with `GH_HOST` set to the selected host for that command only, without pushing. Verify the new repository's identity, owner and public visibility on that host before binding without `--create-repository`.

### Complete contents and Git treatment

`manifest.json` selects target-relative `files` and recursive `directories` under `files/`, independently of the lock and `ruleEntry`. Back up complete directories and standalone root files. Separate shared and personal content first. For example, select `.github/agents/` and `.github/instructions/` without workflows. Git snapshots omit empty directories. Exclude synchronization receipts and the SmartKit ownership lock.

Review complete contents, including native settings, MCP files, `.agents/config.json`, credentials and machine paths. Selected files are copied intact. Store secrets in credential facilities. A copied setup marker proves neither setup nor readiness. Preserve and report unreadable or unsupported state, including versioned manifests and receipts.

Personal modes use a scoped Git `info/exclude` block covering the same paths, including future files in selected directories. Switching to project shared retires only that block. Preserve shared ignore files and tracked paths. Even when synchronization is deferred, check the target and report tracked files or missing coverage. Inspection and `--check` leave exclusions unchanged.

Linked worktrees share exclusions at the same repository-relative path. Let the command check peers when it changes shared exclusions. No manual worktree survey is needed. A conflicting scope or explicit inclusion blocks the affected write. Report the conflict and leave other worktrees intact. A successful operation does not migrate their links, records or copies.

```text
git -C "<target-root>" --literal-pathspecs ls-files -- "<configuration-path>"
git -C "<target-root>" check-ignore -v -- "<configuration-path>"
```

### Use the project's own Git ignore rules

Use `--project-gitignore` explicitly on each applicable command. It checks only the target, leaves Git exclusions and `.gitignore` unchanged and is never stored in the binding. Bare `apply` and startup use normal exclusions. Rendering, full Setup and publication do not use this option.

To switch from `local-only`, resolve any existing receipt and confirm the repository, branch and existing entry in a previously verified local checkout. This bind checks the backup and effective rules before and during the transaction. It only changes the local binding, without fetching, creating, importing, restoring, writing the source or receipt, or changing the parent’s Git or Wiki state.

```text
python "<maintain>" bind --target "<target-root>" --mode repository --repository "<repository>" --branch "<branch>" --entry-directory "<relative-directory>" --replace-binding --project-gitignore
```

For an existing repository binding, use the same option for inspection and application.

```text
python "<maintain>" inspect --target "<target-root>" --project-gitignore
python "<maintain>" apply --target "<target-root>" --project-gitignore
```

Only effective rules in the project root `.gitignore` count. Keep it outside the backup. For missing coverage, review the file and, if authorized, add only missing whole-directory or individual root-file rules to their existing groups. Do not append a generated block or change the parent. Reinspect after edits. Resolve tracked paths, negations or paths leaving the old scope before applying, without untracking files to pass.

`apply` rechecks coverage and writes the normal receipt. For accepted differences also pass `--accept-existing` with the reviewed inspection fingerprint.

## Edit and verify in the project

Use actual project files and evidence. For Rule or Skill revisions, submit those files as the Candidate to `smartkit:write-rules-and-skills`. Run applicable checks. Choose `sync-project` for established local configuration or `sync-project-rules` for just the generated Project rules section in the `ruleEntry` file (`AGENTS.md` or `AGENTS.local.md`).

Both `--check` commands use local inputs and applicable ownership checks even when the repository backup differs or is unavailable. A clean result covers only the requested local scope.

```text
python "<maintain>" sync-project --target "<target-root>" --check
python "<maintain>" sync-project-rules --target "<target-root>" --check
```

Render only when needed and authorized. In repository mode both writes require a readable matching backup. Broad sync also retires the former plugin-owned Codex verifier when its recorded digest matches. Verify rendered outputs before saving. Preserve edits and defer saving when required generation or verification is blocked.

```text
python "<maintain>" sync-project --target "<target-root>"
python "<maintain>" sync-project-rules --target "<target-root>"
```

## Save verified configuration

After applicable verification, [establish or reuse the binding](#inspect-or-choose-a-binding). In either local mode finish by checking [Git treatment](#complete-contents-and-git-treatment). An authorized repository save includes a scoped commit and normal push unless the user requests a local result. Keep the same binding, persistent source checkout and evidence of accepted work through publication.

### Initial import

For ordinary maintenance, review and verify complete selected files before the first bind that imports them. Choose complete target-relative directories or standalone root files with repeated `--file`, or review the actual defaults. A selected `.agents/` includes the resulting binding in the backup. Verify the bound result. Retain the exact imported paths and manifest for publication with `--path`, then record agreement when the files match. A failed bind can leave work in the source checkout. Report that separately from the business project's state.

### Existing entry

With [repository access](#inspect-or-choose-a-binding), refresh and run read-only `reconcile`, or reuse current evidence for this binding. `update` can fast-forward past nonoverlapping local edits. If refresh fails, preserve conflicts and stop the backup.

```text
python "<maintain>" update --target "<target-root>"
python "<maintain>" reconcile --target "<target-root>"
```

Compare `source_fingerprint` and `scope` with reliable prior observations. When `local_updates_only` is true and no evidence contradicts it, save the authorized verified files. For upstream entry changes or uncertain direction, [resolve the differences](#choose-between-differing-copies) first. Skip adoption if files and scope already match.

Guard exact selected differing files with the current inspection `fingerprint`. Verify that their complete contents still match the reviewed version. Inspect staged, unstaged, untracked, and outgoing changes affecting the backup paths and manifest. Defer a save that would overwrite pending work outside the task. Obtain acceptance for actual scope changes, including deletions that remove manifest declarations. Adoption may rewrite the manifest without changing its selection. A path outside the inspection requires accepted expansion and a stable, reviewed local file and source destination before exact-path adoption without the guard.

Keep the `adopt` result for publication.

```text
python "<maintain>" adopt --target "<target-root>" --accept-existing "<inspect-fingerprint>" --file ".agents/rules/project.md" > "<adoption-result.json>"
```

When authorized to adopt **all** proven local-only changes, the caller can instead review and execute the full selection through a fingerprinted plan. An explicit `adopt --all` refreshes the entire declared scope and removes missing file declarations. Use it only with authority for that whole refresh.

```text
python "<maintain>" reconcile --target "<target-root>" --adopt-local
python "<maintain>" reconcile --target "<target-root>" --adopt-local --accept-plan "<plan-fingerprint>"
```

### Record agreement

Once the files match, `apply` without a difference token records agreement in the local `.agents/project-config-sync.json` receipt. It accepts no outstanding differences. If differences remain, preserve both sides and resolve them before publication. A backup write, a matching receipt, and a published commit are separate results.

```text
python "<maintain>" apply --target "<target-root>"
```

### Publish or retry the verified scope

Before `publish` or `wiki publish`, including retries, check the bound repository's current visibility with `gh api --hostname "<host>" "repos/<owner>/<repository>"`. Defer publication if visibility is unknown. For a public repository, remind the user that complete selected files, Git history and any included OpenWiki content can expose sensitive information. Binding alone grants no publication authority. Reuse authorization that covers this push.

When required checks, agreement, and repository access are established, use the accepted adoption JSON with `--plan` or name each accepted repository-relative path with `--path`. Include owned imports, manifest changes, and deletions. Leave unrelated Git work out of the request. A save can have nothing new to publish. The command checks plan digests, exact scope, convergence, and the remote result.

```text
python "<maintain>" publish --target "<target-root>" --plan "<adoption-result.json>" --message "Update project configuration"
python "<maintain>" publish --target "<target-root>" --path "<entry-directory>/files/.cursor/mcp.json" --message "Update project configuration"
python "<maintain>" publish --target "<target-root>" --commit "<verified-commit>"
```

On failure preserve the retained commit and revalidate hook-altered content. Retry only a verified commit supported by current source, target and remote evidence. Keep any accepted `--plan` with `--commit`. Use `wiki publish` for Wiki scope.

## Restore an explicitly chosen backup

Reuse a binding for explicit restoration only with a matching successful local receipt. Otherwise obtain the chosen repository, branch, and existing entry and verify it before binding. With repository access established, run `update` and inspect the exact additions, overwrites, and deletions. For an accepted differing restoration use the inspection fingerprint with `apply`. Check the restored files, Git treatment, and local prerequisites. Restore-only work ends with the accepted bytes in place. Rendering, full Setup, and saving local changes each require their own operation.

When restoring under project-owned ignore rules, use [the project .gitignore route](#use-the-projects-own-git-ignore-rules) for both inspection and application.

### Choose between differing copies

Show the exact differences, including binary differences. Offer to apply the reviewed backup when restoration is within scope, and offer to save the reviewed local changes only when saving is within scope and the route supports it. Keeping both copies and the receipt in place is always an option. If the effects change, show the new differences and obtain a fresh choice. Pending choices hold affected synchronization while independent authorized work can continue.

Use the guarded [save](#save-verified-configuration) or [Wiki](#prepare-and-save-the-git-root-openwiki) route for those choices. To restore differing project files, apply the accepted inspection fingerprint.

```text
python "<maintain>" apply --target "<target-root>" --accept-existing "<inspect-fingerprint>"
```

After application, agreement is recorded in the local receipt. If Git exclusions fail, check actual files, receipt, and exclusions separately. To deliberately set this checkout's startup preference, use `--auto-sync on` or `--auto-sync off` with `apply`, supplying the difference token when applying accepted differences.

## Synchronize on enabled startup

Startup synchronization is off by default. For an enabled checkout with a valid binding and matching receipt, run `update` and then read-only `reconcile`. Use the result to select the next action.

| Evidence after refresh | Action |
| --- | --- |
| `in-sync` | Run `apply` without a token to record agreement. |
| `source-updated` with proven repository-only changes | Apply the reviewed differences with the exact inspection fingerprint. A legacy receipt lacking the earlier manifest cannot prove this direction. |
| `needs-choice` with `local_updates_only` | Ask whether to save or defer. Follow an accepted save through exact backup and publication for the reviewed selection. |
| Other `needs-choice` | [Review the differences and obtain a choice](#choose-between-differing-copies). |

Report invalid enabled state. A failed refresh or deferral leaves the files and receipt in place.

## Prepare and save the Git-root OpenWiki

Use the bound project as `--target` and establish write authority at its Git root. An active Wiki must finish in its owner’s worktree before dependent preparation or saving. An independently bound root owns the Wiki. Stop a refused nested attempt, preserve the nested binding, files and backup, and identify the root and required authority.

In either local mode `wiki prepare` establishes Git treatment and completes maintenance. In repository mode ensure [access](#inspect-or-choose-a-binding) and a successful current `update` before preparing a new run or planning a save.

A project at its Git root uses its ordinary project snapshot. A nested project uses `<entry-directory>/wiki/` under the selected configuration entry and the Git root's separate `.agents/openwiki-config-sync.json` receipt. Before offering a nested save or saving a finished nested Wiki, establish the backup baseline and require a successful `wiki save` preview for the exact selection. For an existing snapshot, verify the receipt for the selected binding and source so the preview can check that the refreshed backup still matches the last agreement. `source_changed_since_sync` can be false when that receipt is absent. For a first save, verify that the nested snapshot is absent in the refreshed source.

If `wiki prepare` reports `needs-choice`, [review the exact differences](#choose-between-differing-copies). Restore-only work offers apply or keep. For other work, offer the choices supported by the observed direction and the operation's authority.

- If the bound project is the Git root, run or reuse ordinary `reconcile` for that snapshot. For `source-updated`, offer apply or keep. For `needs-choice` with `local_updates_only`, offer save or keep. If both sides changed or the direction is unknown, offer the supported writes within scope and the option to keep the current state. Use [ordinary guarded adoption](#existing-entry) for an accepted save.
- For a nested project, offer apply or keep. Add a save option only when the backup baseline and preview checks above pass.

Apply an accepted backup with `wiki prepare --accept-existing` and the reviewed inspection fingerprint. Keeping the current state leaves preparation pending. After a save chosen during preparation, confirm agreement and rerun `wiki prepare`.

To save a finished Wiki in repository mode, verify it and review the save plan for `openwiki/`, `.openwikiignore`, and any explicitly selected Git-root `AGENTS.md` or `CLAUDE.md`. Save with the same selections and the reviewed plan fingerprint. [Publish](#publish-or-retry-the-verified-scope) only this operation's verified scope.

```text
python "<maintain>" wiki prepare --target "<target-root>"
python "<maintain>" wiki prepare --target "<target-root>" --accept-existing "<inspect-fingerprint>"
python "<maintain>" wiki save --target "<target-root>" > "<wiki-plan.json>"
python "<maintain>" wiki save --target "<target-root>" --accept-plan "<plan-fingerprint>"
python "<maintain>" wiki publish --target "<target-root>" --plan "<wiki-plan.json>" --message "Back up OpenWiki"
```

Keep the Wiki and backup work when direction is unresolved or the save is refused. After interruption, compare saved contents with the plan and use `wiki prepare` to record agreement when needed. Report the actual Wiki save and publication results.
