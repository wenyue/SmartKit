# Confirm configuration changes

Use maintenance’s scope and difference review. Identify the repository, branch and entry. For imports or expansion agree on exact roots and complete contents first.

For a host-settings change use the proposed `--host-settings keep` or `--host-settings sync` on both `inspect` and `apply`. Show exclusions. `keep` prevents synchronization and writes to those files. Inspection may still read them. Decide application from this inspection. `reconcile` and adoption still use the recorded scope, so `in-sync` there can hide newly included differences.

When `changes` is empty record the accepted scope without a difference token. Otherwise offer deferral and the applicable authorized options.

| Evidence | Options besides deferral |
| --- | --- |
| Restore only, or full Setup with `source_updates_only` | Apply reviewed backup. Automatic startup permission does not cover this decision. |
| Full Setup with `local_updates_only` | Save reviewed local changes where the recorded scope permits. |
| Full Setup with mixed or uncertain direction | Show both effects and offer saving or applying. |

When switching from `keep` to `sync`, a newly included file present only locally can yield `local_updates_only`. The recorded scope cannot save that file. Show every proposed deletion and obtain explicit acceptance of the reviewed restoration separately from the scope change. Otherwise defer.

> Restoring the proposed scope will delete `<paths>` because the backup lacks them. Apply the reviewed changes including these deletions, or defer?

Use the reviewed fingerprint for the actual write scope. Offer saving only for supported paths under the recorded scope. Show complete affected files, local or publishing effects and any plan still needing acceptance. Keep the accepted plan and fingerprint. Reinspect the proposed scope after saving. Renew choices on drift.

Deferral preserves files and remaining receipt, retains accepted binding and Git changes and pauses dependent work. For `wiki prepare` differences use maintenance’s Git-root or nested Wiki choices and guards.
