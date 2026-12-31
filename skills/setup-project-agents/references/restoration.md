# Restore Local Configuration

Invoke `smartkit:maintain-project-config` for the chosen target and restoration scope. Its binding, backup, Git and recovery rules apply. Restoration requires no full-session preflight, Matt context, custom Agent assessment or generated authoring. A required migration remains separate.

1. **Identify the backup.** Use current inspection evidence and honor the user’s explicit source choice. Otherwise reuse an existing binding only with a matching successful local receipt and no requested change. For open details use [Choose the configuration repository](choose-configuration-repository.md). A copied binding grants no restoration or automatic-sync authority.

   Before a necessary `bind`, verify the existing `manifest.json` on the chosen branch at the exact accepted repository-relative directory with authenticated read-only evidence. Stop if absent, ambiguous or unverifiable.

2. **Review the effects.** Update the source and inspect it. Stop on access or refresh failure.

   ```text
   python "<maintain>" update --target "<target-root>"
   python "<maintain>" inspect --target "<target-root>"
   ```

   For differences use [Confirm configuration changes](confirm-configuration-changes.md) for the whole snapshot. Renew the choice if either side changes. Keeping local ends application and preserves the current files and remaining receipt. Accepted binding and Git changes stand. Convergence remains pending and saving back requires separate adoption.

3. **Apply and verify.** Keep the recorded or chosen `--auto-sync` value for this checkout. Use [Choose startup synchronization](choose-startup-sync.md) only if still undecided. Pass `--accept-existing "<inspect-fingerprint>"` for accepted differences only.

   ```text
   python "<maintain>" apply --target "<target-root>" --auto-sync "<on-or-off>"
   python "<maintain>" inspect --target "<target-root>"
   ```

   Verify the exact snapshot bytes, local receipt and applicable exclusions using inspection and the maintenance Skill’s read-only Git checks.

4. **Check whether this machine can use the restored configuration.** Use the owners' supported read-only checks for local tools, credentials and services. Report missing or unverifiable prerequisites without installing tools, starting services or rewriting the snapshot as part of restoration.

   Report source, restored or preserved paths, startup preference, receipt, exclusions, prerequisite checks and recovery evidence. Distinguish restoration from readiness and state that full setup was not performed. Restoration does not render, record a new successful setup version, commit or publish.
