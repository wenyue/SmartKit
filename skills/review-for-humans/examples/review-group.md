# A Review Group with a Defect and Independent Observations

This fictional report shows the first and only main group of a PR review. Its paths, links, code excerpts, and evidence describe an invented file-upload application.

The PR #42 review compares `0123456` → `89abcde` and covers two production files eligible after excluding tests and previously Viewed files. A changed [test file](https://example.test/repo/blob/89abcde/tests/uploads/upload_controller.test.ts) provides evidence for per-file results and retrying one failed file. The selected worktree `/projects/uploader/.worktrees/pr-42` has its project dependencies installed and a clean Git status. The original checkout's branch, index, and local changes match their state before worktree creation.

## Change Overview

Suppose you upload three files and one fails. Until now, the application only told you that the batch had failed. Choosing Retry sent all three files again, including the two that had already succeeded.

This PR aims to show which files succeeded and which failed, then let you retry just the failed files. The files that already uploaded should stay in the results without being sent again.

---

📄 **[src/uploads/batch_upload.ts](http://127.0.0.1:47821/diff?example=upload-results)** · `+9 / −1`

**M1** · Modify | The [upload screen](http://127.0.0.1:47821/diff?example=upload-controller) sends the files the user selects and needs to tell them which uploads to retry.

> ⏪ `uploadFiles` reports whether the whole batch succeeded.
>
> ⏩ `uploadFiles` returns one result per file, containing the file and its `uploaded` or `failed` status.

---

📄 **[src/uploads/upload_controller.ts](http://127.0.0.1:47821/diff?example=upload-controller)** · `+16 / −6`

**M2** · Modify | Users look at the upload screen to find out what happened after sending several files.

> ⏪ The screen shows one failure message for the entire batch.
>
> ⏩ The screen uses the [per-file outcomes](http://127.0.0.1:47821/diff?example=upload-results) to update individual rows and keep earlier successes visible during a retry.

**M3** · Modify | Users choose Retry on the upload screen after a batch fails. One retry is meant to send every failed file while keeping earlier successes visible.

> ⏪ Retry resends the entire original selection, including files that already uploaded.
>
> ⏩ Retry uses the [per-file results](http://127.0.0.1:47821/diff?example=upload-results) to send the first failed file. The screen keeps earlier successes visible.
>
> ❌ ⚖️ **Unreasonable** · **P2** · Retry skips all but the first failed file
>
> Suppose `cover.jpg` uploads and both `map.png` and `notes.txt` fail. Choosing Retry sends only `map.png`, so `notes.txt` stays failed without another attempt. The call to `find` stops at the first failed result.
>
> 💡 High confidence · Small change (est. 2 files, 10–20 lines) · Collect all failed results, pass their files to `runUploads` together, and add a retry check for a batch with two failures.

**M4** · Add | The file picker now has a label so screen-reader users can identify it.

**M5** · Delete | The upload screen removes the keyboard shortcut that resent the entire batch, avoiding repeat uploads of files already sent.

> Keyboard users can tab to Retry and press Enter to resend a failed file. M3 explains the limitation when several files fail.

**O1** · Upload-history ordering

> The `recentUploads` and `pinnedUploads` getters sort the recent and pinned lists. Both lists should follow the same ordering as [upload history](https://example.test/repo/blob/0123456/src/uploads/upload_history.ts). Both getters and their callers match in the pinned base and head. The result display and retry paths use neither getter.
>
> 🎨 **Optional improvement** · The ordering rule has three owners
>
> Changing how upload history sorts files requires the same edit in both getters.
>
> 💡 High confidence · Small change (est. 1–2 files) · Reuse the history comparator in both getters to preserve the current order and keep future ordering changes in one place.

---

📄 **[src/uploads/upload_history.ts](https://example.test/repo/blob/0123456/src/uploads/upload_history.ts#L25)**

**O2** · File sizes in upload history

> `formatRecentSize` and `formatArchivedSize` produce the size labels in upload history. Both labels should use the units and rounding rules of the [existing file-size formatter](https://example.test/repo/blob/0123456/src/files/format_size.ts). Both functions, their callers, and the shared formatter match in the pinned base and head. Per-file upload results and retrying do not use these history labels.
>
> 🎨 **Optional improvement** · History labels can drift from the shared size format
>
> Changing the rounding rule in the shared formatter leaves both history functions displaying sizes with the old precision.
>
> 💡 High confidence · Small change (est. 1 file) · Use the same formatter for both history labels so future changes to size units or rounding have one owner.

---

M3 remains unreasonable at P2 because one Retry action leaves some failed files unattempted when several failed. O1 flags duplicated upload ordering in the recent and pinned lists, which could share the history comparator so future ordering changes go in one place. O2 flags duplicated file-size formatting in the upload history, where sharing the existing formatter would keep units and rounding consistent as the display rules change.

I inspected the retry handler and the changed test. The test sets up three files with one failure and checks that retrying sends only that file while retaining the successful rows. It does not cover two or more failures in the same batch. No tests or repair checks were run for this read-only review.

📊 **Reviewed 2 / 2 files, with 5 change items.**

- A. **Fix** (recommended): Make M3 retry every failed file, run required checks including the multiple-failure case, and show its dedicated re-review.
- B. **Optimize**: Apply O1 and O2 to reuse the comparator and file-size formatter, then check and re-review those changes.
- C. **Ignore**: Accept that one Retry action leaves other failed files unattempted under M3.

## Selecting Optimize while M3 is pending

Choosing B authorizes work on the two named observations. After their checks and re-review, M3 remains pending and main progress remains 2 / 2 files with 5 change items.

## When the user asks to explain M3

**User** · Walk me through M3. What would Retry send before and after this change, and what would the fix look like?

**M3** · Modify | Suppose you select `cover.jpg`, `map.png`, and `notes.txt` on the upload screen. Only `cover.jpg` uploads successfully. Retry is meant to send both failed files in one attempt.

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
> ❌ ⚖️ **Unreasonable** · **P2** · Retry skips all but the first failed file
>
> Choosing Retry sends only `map.png`, so `notes.txt` stays failed without another attempt. The call to `find` stops at the first failed result, so `notes.txt` never reaches `runUploads`.
>
> ```typescript
> async function retryUploads() {
>   const firstFailed = results.find(result => result.status === "failed");
>   if (firstFailed) await runUploads([firstFailed.file]);
> }
> ```
>
> 💡 High confidence · Small change (est. 2 files, 10–20 lines) · Collect every failed file and make one upload call when the list has entries, as in the proposed handler below. Add a retry check for two failed files.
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

**M5** · Delete | Pressing Enter on Retry skips successful uploads.

> If `cover.jpg` uploaded and `map.png` failed, pressing Enter sends only `map.png`. If several files failed, the M3 defect limits that attempt to the first failure.

## When an addition has a defect

This item comes from a separate fictional review of the upload application.

**M1** · Add | Users can select several files for one upload. The new size check runs after selection and before sending the files. It is meant to catch files above the server's limit of 10 MB per file.

> ❌ ⚖️ **Unreasonable** · **P2** · The size check blocks valid files uploaded together
>
> Selecting an 8 MB file and a 5 MB file blocks the upload. The check adds the sizes and compares the 13 MB total with the limit for one file, so the user gets a size error even though both files meet the limit.
>
> 💡 High confidence · Small change (est. 2 files) · Check the limit for each file and add a check for a selection with two valid files whose combined size exceeds the per-file limit.
