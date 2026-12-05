# Design Judgments from Different Evidence

These fictional excerpts illustrate individual judgments and their effects on the next decision. Use [Report Format](../references/report-format.md) for the complete item and report.

## When an extra result wrapper can be removed

A service's `stop()` must return the same future on repeat calls, including re-entry from its cleanup callback. The PR adds a completer to make the result available before cleanup. The reviewer verifies that this mutex always defers the callback, even when idle, so `stop()` can cache the mutex's future before any re-entry and return it on every call. That evidence supports **Reasonable** for the behavior. If the callback could run inline, direct caching after the call would leave a re-entry window.

> 🎨 **Optional improvement**: The completer adds separate completion bookkeeping to a result the mutex's future already provides.
>
> 💡 Low complexity · about 5–10 lines changed in the implementation: The change is local to the service's `stop()` implementation. Cache and return the mutex's future directly and remove the extra completer.

## When an adapter earns its boundary

The only shared loading step for two configuration readers calls a third-party loader whose fixed interface takes a current-schema file and returns validated settings. The application still supports files saved in the previous schema, so a new application adapter converts them before calling the loader. Checks confirm the same settings and error behavior for both readers. Compatibility supports **Reasonable**. The shared adapter supports **Elegant** because converting inside the loader would require widening the library's schema contract and converting in each reader would duplicate the mapping.

In a variant, all supported inputs already use the current schema and the adapter only forwards calls from these two readers.

> 🎨 **Optional improvement**: The forwarding step gives maintainers another layer to trace when investigating a load.
>
> 💡 Low complexity · about 8–15 lines changed in the implementation: The change affects both configuration readers and their adapter. Call the loader directly from each reader and remove the forwarding adapter.

## When a structural requirement blocks delivery

**M7** · Modify | The migration now uses a copied timeout. When the [published settings defaults](https://example.test/repo/blob/0123456/src/settings/defaults.ts) change, upgraded users can get a different timeout from new installations even though the project requires both to use those defaults.

> ⏪ The migration reads the timeout from those defaults.
>
> ⏩ The migration copies today's timeout into its own code to avoid the lookup during migration.
>
> ❌ 🎨 **Needs improvement** · **P2**: The copy breaks the shared-default requirement. If the published timeout changes, new installations get the updated value while migrated installations can still get the copied value.
>
> 💡 Low complexity · about 1–3 lines changed in the implementation: Update the migration. Read the timeout from the shared defaults again.
>
> Check whether the upgrade tests cover a change to the shared timeout.

M7 remains an unreasonable finding. A selected Pass waits for repair or explicit acceptance of the consequence before delivery.

## When uncertainty affects the next decision

A parser starts rejecting a value the old version accepted. The new test proves rejection, and the supported input policy remains unresolved. Mark reasonableness **Uncertain**, name the missing policy decision and possible compatibility effect, and keep advancement pending until the correctness evidence is resolved.

In a separate review, Pass is pending and all other delivery prerequisites are satisfied.

**M12** · Modify | Callbacks now read their context from a shared location, removing the need to pass the same context to each callback.

> ⏪ Callers pass context directly to each callback. New callbacks need to wire the same context again.
>
> ⏩ Callbacks retrieve the context from one shared location, which removes repeated wiring. Source and checks confirm that callbacks keep their order and handle failures as before.
>
> ⚠️ 🎨 **Uncertain**: The shared location makes it harder for maintainers to tell which caller supplied the context. The available evidence leaves open whether any caller needs this arrangement.
>
> 💡 Check which callers need to set or use the context at different times before deciding whether direct arguments would suffice.

⚠️ M12's callback ownership is harder to follow, and the need for implicit context remains unverified. Continue the selected delivery with the warning.
