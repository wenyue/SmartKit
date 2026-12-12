# A Repair that Changes the Lookup and Its Callers

In this fictional PR review, the user selected Fix M2 without delivery in `/work/catalog`. Main progress was 4 / 9 files with M1–M10 displayed.

M2 restores access to a category's saved list when its translated name changes. M11 and M12 update [category selection](http://127.0.0.1:47821/diff?example=repair-editor) and [gallery updates](http://127.0.0.1:47821/diff?example=repair-gallery) to pass the same stable category ID.

---

📄 **[src/catalog/category_index.ts](http://127.0.0.1:47821/diff?example=repair-index)** · `+2 / −2`

**M2** · Fix | After a category rename, the name-based lookup could return an empty list even when the saved items were still there. The lookup now uses the category ID, so those items stay accessible.

> ⏪ The lookup compares names. After a rename, the caller sends the new name while the saved list still carries the old one, so the lookup returns an empty list even though the saved items are still there.
>
> ```typescript
> function itemsFor(name: string) {
>   return lists.find(list => list.name === name)?.items ?? [];
> }
> ```
>
> ⏩ The lookup uses the stable ID already stored on each list. It finds the same items after a name change.
>
> ```typescript
> function itemsFor(categoryId: string) {
>   return lists.find(list => list.categoryId === categoryId)?.items ?? [];
> }
> ```

---

📄 **[src/catalog/editor_controller.ts](http://127.0.0.1:47821/diff?example=repair-editor)** · `+1 / −1`

**M11** · Fix | The editor now passes the category ID to the lookup, so renaming a category keeps its list selected.

> ⏪ The editor passes the displayed category name to the lookup, so a rename loses the selection.
>
> ⏩ The editor passes the category ID to the [lookup](http://127.0.0.1:47821/diff?example=repair-index) so a rename keeps the same list selected.

---

📄 **[src/catalog/gallery_controller.ts](http://127.0.0.1:47821/diff?example=repair-gallery)** · `+2 / −2`

**M12** · Modify | Opening or refreshing the gallery now uses a shared lookup by category ID, so a rename still shows the same saved items.

> ⏪ Both actions search the saved lists by category ID in the gallery controller. They show the same items after a category rename.
>
> ⏩ Both actions pass that ID to the [shared lookup](http://127.0.0.1:47821/diff?example=repair-index). A rename still shows the same items.

---

M2's repair is complete, with no new findings or outstanding optional improvements.

Required project checks passed on the repaired contents. Independent re-review covered all three changed non-test files and the affected previously reviewed category-selection paths. The [category lookup test](https://example.test/repo/blob/0123456/tests/catalog/category_lookup.test.ts) supplies evidence for renamed and missing categories. [Verification evidence](http://127.0.0.1:47821/evidence?example=repair-checks) records the procedures, results, and available logs. For an optional rehearsal before delivery, the team can run the repaired checkout against a staging catalog imported from the previous release.

Repair coverage is three non-test files. Main progress remains 4 / 9 files with 10 change items. Commit, publication, and Viewed recording have not occurred.

- A. **Pass** (recommended): Prepare and commit outstanding changes in `/work/catalog`, publish the complete outgoing scope to the PR source, and record eligible Viewed paths. Once only Viewed remains, review the next group read-only under the delivery guide.
- B. **Continue**: Review the next group without delivery, keeping the local repair.
- C. **Try a rename in staging**: With your permission to edit the staging catalog, rename a category, check that its saved list still opens, then return to this delivery decision.

If the user asks “Would C change the published catalog?”, answer “The rename would affect only the staging copy imported from the previous release.” The same A–C choices remain open.

## A required check cannot run

If all three files were re-reviewed but the required application check could not run, keep the three file blocks and report M2 as incomplete. Name the missing check and the unavailable runner in the evidence paragraph. With no selectable workaround, close by explaining that the runner must be restored to finish the repair.

## A delivery scope decision is still open

In this variation, `/work/catalog` also contains a separate gallery layout change that the user asked to preserve. The M2 repair is complete.

> **Pass** is pending the decision on whether to publish the gallery layout change with M2.
>
> - A. **Continue** (recommended): Review the next group read-only, keeping both changes in the worktree.

## The selected item was an independent observation

Suppose the user selects Optimize O1 to give the same save action a consistent label in the draft menu and toolbar. Under `draft_menu.ts`, show the change once.

**O1** · Modify | The draft menu now labels its save command “Save draft”, matching the [toolbar button](http://127.0.0.1:47821/diff?example=draft-toolbar) for the same action.

> ⏪ The menu labels the command “Save”.
>
> ⏩ The same command reads “Save draft”.

In the overview for `draft_toolbar.ts`, explain that the toolbar button changed from “Keep draft” to “Save draft”. Report the label test with the verification evidence. Main counts stay unchanged.
