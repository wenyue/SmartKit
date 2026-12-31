# Restore local configuration

Confirm the [repository](choose-configuration-repository.md). Before a necessary bind, verify the regular `manifest.json` at the chosen branch and directory with authenticated read-only evidence. Stop if uncertain. Keep the selected files intact apart from reviewed snapshot changes.

Invoke `smartkit:maintain-project-config` for restoration. Apply [scope and difference choices](confirm-configuration-changes.md) and the checkout’s [startup preference](choose-startup-sync.md). Keep any required migration separate.

Report source, restored and preserved paths, startup preference, receipt, Git coverage and recovery evidence. Check tools, credentials and services through read-only owner checks. Report readiness gaps separately. Restoration preserves snapshot bytes and ends without installation, service startup, generation, version advancement, commits or publication. State that full Setup was not performed.
