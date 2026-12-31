# Choose or change a binding

Use local `inspect` evidence. If the choice is open, present all three modes together in the user’s language.

| Mode | Effect |
| --- | --- |
| `local` | Share through business Git. |
| `local-only` | Keep configuration in the project with local Git exclusions. |
| `repository` | Also back it up in a personally owned GitHub repository. |

```text
python "<maintain>" bind --target "<target>" --mode local
python "<maintain>" bind --target "<target>" --mode repository --repository "<repository>" --branch "<branch>" --entry-directory "<entry>"
```

For an accepted switch, resolve outstanding differences including any nested Git-root Wiki before adding `--replace-binding`. Preserve existing entries and work.

## Repository access

Accept `owner/repository` for github.com or credential-free HTTPS for GitHub or GitHub Enterprise. Ordinary binding and publication verify identity and ownership for any visibility.

Confirm the repository, branch and exact repository-relative `maintenance.entryDirectory` independently of project identity. Verify a regular `manifest.json` on that remote branch before a fresh clone or in the refreshed persistent checkout including accepted unpublished work. Backed-up `.agents/config.json` must match the binding. A missing manifest stops binding except for [initial import](backup.md).

Repository creation needs explicit permission. Default to private `bind --create-repository`. Creation alone imports nothing. For authorized public creation verify `gh api --hostname "<host>" user --jq .login` matches the owner. Run `gh repo create "<owner>/<repository>" --public` without pushing, setting `GH_HOST` for that command alone. Verify identity, owner and public visibility there before ordinary binding.

## Git treatment

Personal modes use a scoped `info/exclude` block including future files under selected directories. Switching to shared removes only that block. Preserve shared ignore files and tracked paths. Check and report tracked files and missing coverage even if synchronization is deferred.

```text
git -C "<target>" --literal-pathspecs ls-files -- "<path>"
git -C "<target>" check-ignore -v -- "<path>"
```

Linked worktrees share exclusions at matching relative paths. Commands check peers when changing them. Report conflicting scopes or explicit inclusions and leave peers intact. Success does not migrate links, records or copies.

## When the project owns its ignore rules

Use `--project-gitignore` on both `inspect` and `apply` for repository bindings. It checks only this target and leaves Git rules unchanged. This option is per command. Bare application and startup use normal exclusions. Rendering, full Setup and publication do not use it.

For a switch from `local-only`, first resolve any receipt and verify the existing entry, repository and branch in a previously verified local checkout. Add this option to the repository switch command. It checks backup and coverage before and during the transaction and changes only the local binding, leaving source, receipt and parent Git and Wiki state intact.

Only effective project-root `.gitignore` rules count. Keep that file outside the backup. With authority add missing whole directories or individual root files to their existing groups, then reinspect. Resolve tracked paths, negations and paths leaving the old scope without untracking, adding generated blocks or changing the parent. Application rechecks coverage and records the usual receipt.
