# Design Judgments from Different Evidence

These fictional excerpts illustrate individual judgments and their effects on the next decision. Use [Report Format](../references/report-format.md) for the complete item and report.

## When an initial load failure looks like an empty gallery

**M1** · Modify | When someone opens the gallery, it loads the first batch of albums to show their photos.

> ⏪ If the first request fails, the gallery shows the error and offers Retry.
>
> ⏩ The gallery now chooses what to show from the list and loading status supplied by the [album directory](https://example.test/repo/blob/89abcde/src/albums/directory.ts).
>
> ❌ ⚖️ **Unreasonable** · **P2** · A failure to load the first albums looks like an empty gallery
>
> If the first batch fails to load, the gallery receives only an empty list and a signal that loading has finished. That is also what it receives after a successful request with no albums. It shows the empty result and offers no way to retry the request.
>
> 💡 High confidence · Small change (album directory and gallery) · Pass the failure to the gallery so it can show Retry. Show an empty result only after a successful request.

## When an extra result wrapper can be removed

A service's `stop()` must return the same future on repeat calls, including re-entry from its cleanup callback. The PR adds a completer to make the result available before cleanup. The reviewer verifies that this mutex always defers the callback, even when idle, so `stop()` can cache the mutex's future before any re-entry and return it on every call. That evidence supports **Reasonable** for the behavior. If the callback could run inline, direct caching after the call would leave a re-entry window.

> 🎨 **Optional improvement** · The extra completer duplicates the mutex's result
>
> Cleanup now has to forward both success and failure from the mutex's future to the completer.
>
> 💡 High confidence · Small change (est. 1 file) · Cache and return the mutex's future directly and remove the extra completer.

## When an adapter earns its boundary

The only shared loading step for two configuration readers calls a third-party loader whose fixed interface takes a current-schema file and returns validated settings. The application still supports files saved in the previous schema, so a new application adapter converts them before calling the loader. Checks confirm the same settings and error behavior for both readers. Compatibility supports **Reasonable**. The shared adapter supports **Elegant** because converting inside the loader would require widening the library's schema contract and converting in each reader would duplicate the mapping.

In a variant, all supported inputs already use the current schema and the adapter only forwards calls from these two readers.

> 🎨 **Optional improvement** · The adapter only forwards the load
>
> To trace a settings load, a maintainer has to open the adapter to find the library call each reader could make directly.
>
> 💡 High confidence · Small change (both readers and their adapter) · Call the loader directly from both readers and remove the forwarding adapter.

## When a structural requirement blocks delivery

**M7** · Modify | The project's settings rule requires users who upgrade to get the timeout from the same [published settings defaults](https://example.test/repo/blob/0123456/src/settings/defaults.ts) as new installations.

> ⏪ The migration reads the timeout from those defaults.
>
> ⏩ The migration copies today's timeout into its own code to avoid the lookup during migration.
>
> ❌ 🎨 **Needs improvement** · **P2** · The copied timeout breaks the shared-default requirement
>
> If the published timeout changes, new installations get the updated value while migrated installations can still get the copied value.
>
> 💡 High confidence · Size uncertain (one migration file identified, affected upgrade tests still to identify) · Read the timeout from the shared defaults again.

M7 remains an unreasonable finding. A selected Pass waits for repair or explicit acceptance of the consequence before delivery.

## When uncertainty affects the next decision

A parser starts rejecting a value the old version accepted. The new test proves rejection, and the supported input policy remains unresolved. Mark reasonableness **Uncertain**, name the missing policy decision and possible compatibility effect, and keep advancement pending until the correctness evidence is resolved.

In a separate review, Pass is pending and all other delivery prerequisites are satisfied.

**M12** · Modify | Callers supply the context their callbacks need to run.

> ⏪ Callers pass context directly to each callback. New callbacks need to wire the same context again.
>
> ⏩ Callbacks retrieve the context from one shared location, which removes repeated wiring. Source and checks confirm that callbacks keep their order and handle failures as before.
>
> ⚠️ 🎨 **Uncertain** · The need for shared callback context is unclear
>
> A maintainer tracing a callback can no longer see its context at the call site. The available evidence leaves open whether any caller needs to supply context separately from the call.
>
> 💡 Check which callers need to set or use the context at different times before deciding whether direct arguments would suffice.

⚠️ M12's callback ownership is harder to follow, and the need for implicit context remains unverified. Continue the selected delivery with the warning.
