# A Review Group with a Defect and Independent Observations

This fictional report shows the first and only main group of a PR review. Its paths, links, code excerpts, and evidence describe an invented file-upload application.

The PR #42 review compares `0123456` → `89abcde` and covers two production files eligible after excluding tests and previously Viewed files. A changed [test file](https://example.test/repo/blob/89abcde/tests/uploads/upload_controller.test.ts) provides evidence for per-file results and retrying one failed file. The selected worktree `/projects/uploader/.worktrees/pr-42` has its project dependencies installed and a clean Git status. The original checkout's branch, index, and local changes match their state before worktree creation.

## Change Overview

Suppose you upload three files and one fails. Until now, the application only told you that the batch had failed. Choosing Retry sent all three files again, including the two that had already succeeded.

This PR aims to show which files succeeded and which failed, then let you retry just the failed files. The files that already uploaded should stay in the results without being sent again.

---

📄 **[src/uploads/batch_upload.ts](http://127.0.0.1:47821/diff?example=upload-results)** · `+9 / −1`

**M1** · Modify | The batch upload now reports which files succeeded and which failed so the [upload screen](http://127.0.0.1:47821/diff?example=upload-controller) can tell users what to retry.

> ⏪ `uploadFiles` reports whether the whole batch succeeded.
>
> ⏩ `uploadFiles` returns one result per file, containing the file and its `uploaded` or `failed` status.

---

📄 **[src/uploads/upload_controller.ts](http://127.0.0.1:47821/diff?example=upload-controller)** · `+16 / −6`

**M2** · Modify | The upload screen now shows a result for each file, so users can see which uploads failed and still see earlier successes during a retry.

> ⏪ The screen shows one failure message for the entire batch.
>
> ⏩ The screen uses the [per-file outcomes](http://127.0.0.1:47821/diff?example=upload-results) to update individual rows and keep earlier successes visible during a retry.

**M3** · Modify | Retry now chooses files from individual upload results and keeps earlier successes visible. It resends only the first failed file, leaving later failures untouched.

> ⏪ Retry resends the entire original selection, including files that already uploaded.
>
> ⏩ Retry uses the [per-file results](http://127.0.0.1:47821/diff?example=upload-results) to send the first failed file. The screen keeps earlier successes visible.
>
> ❌ ⚖️ **Unreasonable** · **P2**: Suppose `cover.jpg` uploads and both `map.png` and `notes.txt` fail. Choosing Retry sends only `map.png`, so `notes.txt` stays failed without another attempt. The call to `find` stops at the first failed result.
>
> 💡 Low complexity · about 4–8 lines: Update the retry handler. Pass all failed files to `runUploads` together and add a regression test for retrying two failed files.

**M4** · Add | The file picker now has a label so screen-reader users can identify it.

**M5** · Delete | The upload screen removes the keyboard shortcut that resent the entire batch, avoiding repeat uploads of files already sent.

> Keyboard users can tab to Retry and press Enter to resend a failed file. M3 explains the limitation when several files fail.

**O1** · Incidental observation | The recent and pinned upload lists each implement the same ordering rules.

> The `recentUploads` and `pinnedUploads` getters each follow the ordering of [upload history](https://example.test/repo/blob/0123456/src/uploads/upload_history.ts). Both getters and their callers match in the pinned base and head. The result display and retry paths use neither getter.
>
> 🎨 **Optional improvement**: Future changes to the order have to be made in several places.
>
> 💡 Low complexity · about 4–8 lines: The change affects how recent and pinned uploads are sorted. Use the existing comparator for both lists.

---

📄 **[src/uploads/upload_history.ts](https://example.test/repo/blob/0123456/src/uploads/upload_history.ts#L25)**

**O2** · Incidental observation | Upload history shows the size of an archived empty file as “Unknown”.

> Upload history distinguishes a known size of zero from a missing size. The [shared size formatter](https://example.test/repo/blob/0123456/src/files/format_size.ts) displays zero bytes as `0 B`. The archive formatter and its caller match in the pinned base and head. Neither result display nor retry goes through this path.
>
> ❌ ⚖️ **Unreasonable** · **P3**: Opening the history entry for an archived empty file shows “Unknown”, so the reader cannot tell an empty file from one whose size was never recorded. `formatArchivedSize` treats zero as missing.
>
> 💡 Low complexity · about 1–3 lines: Update the size check for archived entries. Show “Unknown” only for missing sizes and pass zero to the shared formatter.

---

M3 remains unreasonable at P2 because one Retry action leaves some failed files unattempted when several failed.

O1 flags duplicated ordering in the recent and pinned lists, which could share the history comparator so future ordering changes go in one place.

O2 is a P3 defect in upload history: an archived empty file displays “Unknown”, so users cannot distinguish zero bytes from a missing size.

I inspected the retry handler and the changed test. The test sets up three files with one failure and checks that retrying sends only that file while retaining the successful rows. It does not cover two or more failures in the same batch. No tests or repair checks were run for this read-only review.

📊 **Reviewed 2 / 2 files, with 5 change items.**

Select a file or name an M item in a follow-up for a detailed explanation using the same file link, IDs, and change kinds.

- A. **Fix** (recommended): Make M3 retry every failed file, run required checks including the multiple-failure case, and show its dedicated re-review. To fix O2 as well, select it explicitly.
- B. **Optimize**: Apply O1 to share the comparator between recent and pinned uploads, then check and re-review that change.
- C. **Ignore**: Accept that one Retry action leaves other failed files unattempted under M3.

## Selecting Optimize while M3 is pending

Choosing B selects O1 alone. After its checks and re-review, M3 still requires repair or explicit retention. O2 remains available for separate selection, and main progress remains 2 / 2 files with 5 change items.

## When the user asks to explain M3

**User** · Walk me through M3. What would Retry send before and after this change, and what would the fix look like?

---

📄 **[src/uploads/upload_controller.ts](http://127.0.0.1:47821/diff?example=upload-controller)** · `+16 / −6`

**M3** · Modify | Suppose `cover.jpg` uploads and both `map.png` and `notes.txt` fail. The revised Retry sends only `map.png` and leaves `notes.txt` failed. One attempt is meant to send both failed files.

> ⏪ Choosing Retry sends all three files again because the old handler uses the original selection.
>
> ```typescript
> async function retryUploads() {
>   await runUploads(selectedFiles);
> }
> ```
>
> ⏩ The [revised handler](http://127.0.0.1:47821/diff?example=upload-controller) uses the [outcome for each file](http://127.0.0.1:47821/diff?example=upload-results) to send the first failed file. The screen keeps earlier successes visible.
>
> ❌ ⚖️ **Unreasonable** · **P2**: Choosing Retry sends only `map.png`, so `notes.txt` stays failed without another attempt. The call to `find` stops at the first failed result, so `notes.txt` never reaches `runUploads`.
>
> ```typescript
> async function retryUploads() {
>   const firstFailed = results.find(result => result.status === "failed");
>   if (firstFailed) await runUploads([firstFailed.file]);
> }
> ```
>
> 💡 Low complexity · about 4–8 lines: Update the retry handler. Collect every failed file, send them together when the list has entries, and test a retry with two failures.
>
> ```typescript
> async function retryUploads() {
>   const failedFiles = results
>     .filter(result => result.status === "failed")
>     .map(result => result.file);
>
>   if (failedFiles.length > 0) {
>     await runUploads(failedFiles);
>   }
> }
> ```
>
> For this batch, a regression check should expect one upload call containing `map.png` and `notes.txt`, with `cover.jpg` still shown as uploaded.

## When the user asks about the removed shortcut

**User** · I used the shortcut to resend all my files. If I tab to Retry and press Enter, will it send the whole batch?

---

📄 **[src/uploads/upload_controller.ts](http://127.0.0.1:47821/diff?example=upload-controller)** · `+16 / −6`

**M5** · Delete | The whole-batch shortcut was removed to avoid sending successful uploads again. Pressing Enter on Retry skips those files.

> If `cover.jpg` uploaded and `map.png` failed, pressing Enter sends only `map.png`. If several files failed, the M3 defect limits that attempt to the first failure.

## When an addition has a defect

This item comes from a separate fictional review of the upload application.

**M1** · Add | The upload screen adds a size check before sending files. It compares the combined size with the server's 10 MB limit for one file, so selecting several valid files can block the upload.

> ❌ ⚖️ **Unreasonable** · **P2**: Selecting an 8 MB file and a 5 MB file blocks the upload. The check adds the sizes and compares the 13 MB total with the limit for one file, so the user gets a size error even though both files meet the limit.
>
> 💡 Low complexity · about 2–5 lines: Update the upload screen's size check. Check the limit per file and add a regression test for two valid files whose combined size exceeds it.
