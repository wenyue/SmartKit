# Design Judgments from Different Evidence

These fictional excerpts illustrate individual judgments and their effects on the next decision. Use [Report Format](../references/report-format.md) for the complete item and report.

## When a reachable path is a defect

The confirmed submission task requires a saved prompt to be sent once when the user retries the same submission after an interruption. In the old version, retry reused a pending entry by submission ID. The new path creates another entry for the same submission, and the sender dispatches each pending entry. An exercise of the requested flow with real persistence and delivery records an interruption after save and before send, then records two delivered copies after retry. The source locates the cause, and the task and observed result establish the mismatch.

**M7** · Modify | Retrying a saved submission now puts the prompt back in the queue as a new entry.

> ⏪ After an interruption between save and send, retry reused the existing entry and sent one copy.
>
> ⏩ After the same interruption, retry adds another entry, and the sender sends a copy from each entry.
>
> ❌ ⚖️ **Unreasonable** · **P2**: The recipient gets two copies of the same prompt, even though retry is required to send it once.
>
> 💡 Low complexity · about 3–6 lines: Update the retry path. Reuse the saved entry by submission ID and check the interrupted submission flow again.

In a separate cache change, the code now returns immediately on a hit, leaving any pending writes to the batch owner rather than flushing them on that path. The supported cache contract documents a hit as a no-op and assigns the flush to the batch owner. The early return is reachable, but neither the task nor caller contracts require a flush on a hit. The missing flush is not a defect. M18 can describe the change without a finding about the flush.

## When no caller is needed to show an API defect

A new public listing endpoint promises to accept page sizes from 1 through 100. No production caller uses it yet. The handler checks the upper bound with `>= 100`, so a conforming request at the documented limit is rejected. The public contract establishes a supported use and the source establishes the result without a runtime check.

**M21** · Add | The listing endpoint exposes a page-size option for clients that request a specific number of results.

> ❌ ⚖️ **Unreasonable** · **P3**: Clients requesting the supported page size of 100 receive an invalid-input error.
>
> 💡 Low complexity · about 1 line: Update the upper-bound check. Reject sizes above 100 and cover the accepted limit in a boundary test.

## When an extra result wrapper can be removed

A service's `stop()` must return the same future on repeat calls, including re-entry from its cleanup callback. The PR adds a completer to make the result available before cleanup. The reviewer verifies that this mutex always defers the callback, even when idle, so `stop()` can cache the mutex's future before any re-entry and return it on every call. That evidence supports **Reasonable** for the behavior. If the callback could run inline, direct caching after the call would leave a re-entry window.

> 🎨 **Optional improvement**: The completer adds separate completion bookkeeping to a result the mutex's future already provides.
>
> 💡 Low complexity · about 5–10 lines: The change is local to the service's `stop()` implementation. Cache and return the mutex's future directly and remove the extra completer.

## When an adapter earns its boundary

The only shared loading step for two configuration readers calls a third-party loader whose fixed interface takes a current-schema file and returns validated settings. The application still supports files saved in the previous schema, so a new application adapter converts them before calling the loader. Checks confirm the same settings and error behavior for both readers. Compatibility supports **Reasonable**. The shared adapter supports **Elegant** because converting inside the loader would require widening the library's schema contract and converting in each reader would duplicate the mapping.

In a variant, all supported inputs already use the current schema and the adapter only forwards calls from these two readers.

> 🎨 **Optional improvement**: The forwarding step gives maintainers another layer to trace when investigating a load.
>
> 💡 Low complexity · about 8–15 lines: The change affects both configuration readers and their adapter. Call the loader directly from each reader and remove the forwarding adapter.

## When a structural requirement blocks delivery

**M9** · Modify | The migration now uses a copied timeout instead of reading the [published settings defaults](https://example.test/repo/blob/0123456/src/settings/defaults.ts).

> ⏪ The migration reads the timeout from those defaults.
>
> ⏩ The migration copies today's timeout into its own code to avoid the lookup during migration.
>
> ❌ 🎨 **Needs improvement** · **P2**: The copy breaks the project's shared-default requirement. If the published timeout changes, new installations get the updated value while migrated installations can still get the copied value.
>
> 💡 Low complexity · about 1–3 lines: Update the migration. Read the timeout from the shared defaults again and check whether the upgrade tests cover a change to that default.

M9 remains an unreasonable finding. A selected Pass waits for repair or explicit acceptance of the consequence before delivery.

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
