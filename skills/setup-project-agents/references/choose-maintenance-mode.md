# Choose the maintenance mode

For unresolved `selection_required` or a switch without a destination, offer all three maintenance modes together. Explain concrete effects on the source, target and any tracked paths, which stay tracked.

- `local` shares through project Git.
- `local-only` keeps files here with local Git exclusions.
- `repository` adds a personal GitHub backup to those exclusions. After local success the agreed scope is committed and pushed unless a local result was requested.

Resolve the [repository](choose-configuration-repository.md) when that mode is selected.
