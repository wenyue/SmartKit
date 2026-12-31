# Confirm configuration changes

Reuse acceptance covering the current effects. For open choices, identify the repository, branch and entry. Summarize the proposed direction and make the actual additions, overwrites and deletions available by path, including binary differences. Renew the choice if either side changes.

## Establish the scope

For initial import or expansion, show the exact paths and review full files and complete directory contents under the maintenance contract. Obtain acceptance before including them.

For an existing repository entry use the host-settings choice in `smartkit:maintain-project-config`. If the user wants local host settings preserved, inspect with `--host-settings keep` and show the three exclusions. To resume normal selection inspect with `--host-settings sync`. Use the same option on `apply`. Otherwise follow the receipt or default. A proposed choice takes effect only on successful application.

## Choose a direction

Use `inspect` with the proposed scope for the application decision. `reconcile` still describes the recorded scope, so even `in-sync` can hide differences when resuming host synchronization. If `changes` is empty, record the accepted scope with `apply` without a difference token. Otherwise use the following choices.

Each choice covers the entire reviewed scope. Always offer deferral. Deferring leaves the current files and remaining receipt in place, keeps accepted binding and Git changes and pauses dependent work. Preserving host settings still synchronizes the other selected files.

| Operation and evidence | Other choices to offer |
| --- | --- |
| Differing restoration or full Setup with `source_updates_only` | Apply the reviewed backup. The automatic startup exception does not apply here. |
| Full Setup, `local_updates_only` | Save the reviewed local changes. |
| Full Setup, neither flag set or direction uncertain | Explain both sets of effects. Offer saving local changes or applying the backup within authority. |

> I can restore `<paths>` from `<repository>` (`<branch>`, `<entry>`) and leave the three host files untouched. Should I apply those changes or defer?

Adoption still uses the recorded scope. Offer a save only for authorized paths supported by that scope, using its own inspection and fingerprint. After saving, inspect the proposed scope again before applying.

For saves show complete affected source files and explain whether validation leads to commit and push or only a local save with publication deferred. If the exact save plan still needs acceptance, show all source changes and retain the accepted plan and fingerprint before execution.

Apply differences only with the reviewed fingerprint for the proposed scope.

## Prepare the OpenWiki backup

For `wiki prepare` returning `needs-choice`, use ordinary `reconcile` and the corresponding choices above for a Git-root project. To save when both sides changed or direction is unknown, use `adopt --accept-existing` for the reviewed files. For plan-based saves use the accepted plan fingerprint. Record agreement after saving and rerun `wiki prepare`.

For a nested Wiki use the exact Git-root paths and `source_updates_only` evidence from preparation. Offer application or deferral. Offer saving only if the source is unchanged since synchronization and the nested `wiki save` plan passes maintenance checks.

In either case apply with `wiki prepare --accept-existing` and the reviewed inspection fingerprint. Deferral leaves preparation pending. Retain recovery evidence.
