---
name: maintain-project-config
description: Maintain project Agent configuration. Use to inspect or change its maintenance binding, edit and verify local configuration, save or restore a backup, run enabled startup synchronization, or handle configuration work requested by Setup or OpenWiki.
---

# Maintain Project Config

Perform only the requested operation within the user’s or caller’s authority. Reuse settled decisions and current evidence. Full Setup controls its source-first sequence and needs the user’s replacement decision before initializing over existing configuration.

Resolve `<maintain>` to the loaded plugin’s `skills/maintain-project-config/scripts/maintain.py`. Use `python "<maintain>" --help` and subcommand help for options, and `setup-assets/catalog/project-config.schema.json` in that plugin for declarations.

Set `<target-root>` to the business project. Configuration prepared from the primary checkout is read-only in task worktrees. Only its authorized owner may maintain it, at the same relative project path in the primary checkout. Links neither redirect commands nor grant authority. Hold exclusive access to source and target during writes.

| Task | Start here |
| --- | --- |
| Check or edit project files | [Local verification](#edit-and-verify-in-the-project), even without access to the backup. |
| Connect a project or switch sources | [Binding](#inspect-or-choose-a-binding) and [Git treatment](#complete-contents-and-git-treatment). |
| Bring a backup into this checkout | [Restore](#restore-an-explicitly-chosen-backup), including how to preserve host settings. |
| Back up verified changes | [Save](#save-verified-configuration) or [publish a verified scope](#publish-or-retry-the-verified-scope). |
| Enabled startup or Wiki request | [Startup](#synchronize-on-enabled-startup) or [Git-root OpenWiki](#prepare-and-save-the-git-root-openwiki). |

Report findings, files changed or excluded, checks and missing prerequisites. Distinguish backup, local receipt and publication results, including skipped or unknown effects. On failure or missing resources, preserve work on both sides and pause only dependent steps.

## Restore an explicitly chosen backup

1. Confirm the source. Reuse a [binding](#inspect-or-choose-a-binding) for explicit restoration only with a matching successful local receipt. Otherwise verify the user’s chosen repository, branch and existing entry before binding. With access established, refresh the source with `python "<maintain>" update --target "<target-root>"`.
2. [Select the scope](#host-settings-in-repository-mode) and inspect it. For [project-owned ignore rules](#use-the-projects-own-git-ignore-rules), include that option on both inspection and application.
3. [Resolve differences](#choose-between-differing-copies) and apply the accepted scope. Even when the files match, use `apply` to record agreement. To set startup synchronization for this checkout, include `--auto-sync on` or `--auto-sync off`.
4. Reinspect and verify the restored bytes, exclusions, receipt, [Git treatment](#complete-contents-and-git-treatment) and local prerequisites. If exclusions fail, check files, receipt and exclusions separately. Restore-only work ends here. Rendering, saving local changes and full Setup are separate operations. Full Setup must establish initial ownership even when a restored version marker is current.

### Host settings in repository mode

When the user chooses to preserve local settings, use `--host-settings keep` to leave these three files alone in both directions and during Setup rendering. Check `excluded_paths` for `.codex/config.toml`, `.codex/rules/setup-project-agents.rules` and `.cursor/cli.json`. Other selected files remain in scope. Resolve conflicting declarations or ownership before any dependent write.

Use `--host-settings sync` to include host settings under the normal selection. Apply the same choice you inspected. Only successful application records it in this checkout’s receipt. Omitting the option follows that receipt, defaulting to `sync`. A bare `apply` cannot switch scope. The choice leaves the source manifest intact. Report agreement only for the effective scope, including on later saves and startup.

```text
python "<maintain>" inspect --target "<target-root>" --host-settings keep
python "<maintain>" apply --target "<target-root>" --host-settings keep --accept-existing "<inspect-fingerprint>"
```

### Choose between differing copies

Show exact additions, overwrites and deletions, including binary differences. Offer only authorized, supported directions. Obtain a choice for the reviewed effects and renew it if they change.

- **Restore** with `apply --accept-existing` and the reviewed inspection fingerprint. Omit the token only when there are no differences in the selected scope.
- **Save** reviewed local changes through [guarded adoption](#existing-entry) or the [Wiki route](#prepare-and-save-the-git-root-openwiki). A proposed scope has no effect on adoption until applied.
- **Defer** at any time. Leave both copies and the receipt in place and hold affected synchronization until resolved.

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

Review complete contents in scope, including native settings, MCP files, `.agents/config.json`, credentials and machine paths. Copy files intact within the [effective scope](#host-settings-in-repository-mode). Store secrets in credential facilities. Preserve and report unreadable or unsupported state, including versioned manifests and receipts.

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

Use actual project files and evidence. For Rule or Skill revisions, submit those files as the Candidate to `smartkit:write-rules-and-skills`. Run applicable checks. Use `sync-project` for established configuration, or `sync-project-rules` for just the generated Project rules section in the `ruleEntry` file (`AGENTS.md` or `AGENTS.local.md`).

```text
python "<maintain>" sync-project --target "<target-root>" --check
python "<maintain>" sync-project-rules --target "<target-root>" --check
```

Both check local inputs and applicable ownership even if the backup differs or is unavailable. A clean result covers only that local scope. To render authorized drift, rerun the selected command without `--check`. Repository writes require a readable matching backup. Broad sync also retires the former plugin-owned Codex verifier when its recorded digest matches. Verify outputs before saving. If required rendering or verification is blocked, preserve edits and defer saving.

## Save verified configuration

After applicable verification, [establish or reuse the binding](#inspect-or-choose-a-binding). In either local mode finish by checking [Git treatment](#complete-contents-and-git-treatment). An authorized repository save includes a scoped commit and normal push unless the user requests a local result. Keep the same binding, persistent source checkout and evidence of accepted work through publication.

### Initial import

Review and verify complete selected files before the first importing bind. A later `keep` choice cannot undo an import. Choose complete target-relative directories or standalone root files with repeated `--file`, or review the actual defaults. A selected `.agents/` includes the resulting binding in the backup. Verify the bound result. Retain the exact imported paths and manifest for publication with `--path`, then record agreement when the files match. A failed bind can leave work in the source checkout. Report that separately from the business project's state.

### Existing entry

With [repository access](#inspect-or-choose-a-binding), refresh and run read-only `reconcile`, or reuse current evidence for this binding. `update` can fast-forward past nonoverlapping local edits. If refresh fails, preserve conflicts and stop the backup.

```text
python "<maintain>" update --target "<target-root>"
python "<maintain>" reconcile --target "<target-root>"
```

Compare `source_fingerprint` and `scope` with reliable prior observations. When `local_updates_only` is true and no evidence contradicts it, save the authorized verified files. For upstream entry changes or uncertain direction, [resolve the differences](#choose-between-differing-copies) first. Skip adoption if files and scope already match.

Guard exact selected differing files with the current inspection `fingerprint`. Verify that their complete contents still match the reviewed version. Inspect staged, unstaged, untracked, and outgoing changes affecting the backup paths and manifest. Defer a save that would overwrite pending work outside the task. Obtain acceptance for actual scope changes, including deletions that remove manifest declarations. Adoption may rewrite the manifest without changing its selection. Never expand into excluded host settings. Other paths outside the inspection require accepted expansion and a stable, reviewed local file and source destination before exact-path adoption without the guard.

Keep the `adopt` result for publication.

```text
python "<maintain>" adopt --target "<target-root>" --accept-existing "<inspect-fingerprint>" --file ".agents/rules/project.md" > "<adoption-result.json>"
```

When authorized to adopt **all** proven local-only changes, the caller can instead review and execute the full selection through a fingerprinted plan. An explicit `adopt --all` refreshes the entire effective scope and removes missing file declarations. Use it only with authority for that whole refresh.

```text
python "<maintain>" reconcile --target "<target-root>" --adopt-local
python "<maintain>" reconcile --target "<target-root>" --adopt-local --accept-plan "<plan-fingerprint>"
```

### Record agreement

Once the effective scope matches, record agreement in `.agents/project-config-sync.json` without a difference token. If differences remain, preserve both sides and resolve them before publication.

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

Target the bound project and establish Git-root write authority. Let an active Wiki finish in its owner’s worktree first. An independently bound root owns the Wiki. On a refused nested attempt, preserve the nested binding, files and backup and identify the root and required authority.

In either local mode `wiki prepare` establishes Git treatment and completes maintenance. In repository mode require [access](#inspect-or-choose-a-binding) and a current successful `update` before preparation or save planning.

If `wiki prepare` returns `needs-choice`, [review the exact differences](#choose-between-differing-copies). Always offer deferral, which leaves preparation pending. For restore-only work the only write option is application. Otherwise offer authorized writes by snapshot.

| Snapshot | Available writes |
| --- | --- |
| Git-root project, ordinary snapshot | Use current `reconcile`. For `source-updated` offer application. For `needs-choice` with `local_updates_only` offer [guarded adoption](#existing-entry). For changes on both sides or uncertain direction offer either supported write. |
| Nested project, `<entry-directory>/wiki/` | Offer application. Offer saving only after the nested checks below. |

Before offering or performing any nested save, require a successful `wiki save` preview for the exact selection. For an existing snapshot, verify the Git root’s `.agents/openwiki-config-sync.json` receipt for the binding and source so the preview can establish an unchanged backup. `source_changed_since_sync` can be false without a receipt. For a first save verify snapshot absence in the refreshed source.

Apply with the accepted inspection fingerprint. After a save chosen during preparation, confirm agreement and rerun `wiki prepare`. For a finished Wiki, verify it, review the plan for `openwiki/`, `.openwikiignore` and any explicitly selected Git-root `AGENTS.md` or `CLAUDE.md`, then save with the same selection and reviewed plan fingerprint. [Publish](#publish-or-retry-the-verified-scope) only the verified scope.

```text
python "<maintain>" wiki prepare --target "<target-root>"
python "<maintain>" wiki prepare --target "<target-root>" --accept-existing "<inspect-fingerprint>"
python "<maintain>" wiki save --target "<target-root>" > "<wiki-plan.json>"
python "<maintain>" wiki save --target "<target-root>" --accept-plan "<plan-fingerprint>"
python "<maintain>" wiki publish --target "<target-root>" --plan "<wiki-plan.json>" --message "Back up OpenWiki"
```

Keep the Wiki and backup work when direction is unresolved or the save is refused. After interruption, compare saved contents with the plan and use `wiki prepare` to record agreement when needed. Report the actual Wiki save and publication results.
