# Report Format

The [Skill entry](../SKILL.md) owns assessment, findings, identities, progress, action labels, and decisions. This reference owns how to present them: scope, file blocks, explanation depth, closing, and menus. Ordinary, supplementary, repair, and selected-O reports share this layout. The entry's scenario examples illustrate its use; their fictional paths, source, checks, and results establish no execution evidence.

For Simplified Chinese reports and action menus, read the [fixed Simplified Chinese labels](zh-CN.json). Use the listed change kinds, action labels, and recommendation marker exactly as written.

## Establish the report's scope

Open the first ordinary group with the review target, the comparison, the eligible file count, and applicable exclusions. Mention relevant test files as behavior evidence. Identify the selected workspace or fixed snapshot mode. Include relevant facts already verified about environment readiness and Git state, including preservation of the original checkout when a separate workspace was prepared.

Before the first file block, add a standalone level-two Markdown section titled “Change Overview” in the report language. Explain the concrete problem, what changes, and the intended result for users or callers so a reader new to the project can follow. Use everyday language and enough context to connect those points. Choose paragraphs, bulleted lists, or numbered lists according to what makes the explanation clearest. Put the summary of review findings in the closing.

Use this structure for the first group's `<REPORT_INTRODUCTION>`.

```markdown
<REVIEW_SCOPE_AND_WORKSPACE>

## <CHANGE_OVERVIEW_HEADING>

<CHANGE_OVERVIEW>
```

Later ordinary introductions identify the group. A supplementary introduction identifies the additional delivery coverage. A repair introduction names the selected original M/O items and connects their supporting changes. Keep supplementary and repair coverage separate from unseen main groups.

Use one file block per assessed file, with a single horizontal rule before the first block, between blocks, and before the closing. For an assessed diff, start the heading with 📄 and the bold, full repository-relative filename link. Preserve the `local_web` Markdown unchanged when using that route. For the fixed Snapshot alternative in the entry, keep the same full filename label and link to the verified fixed file comparison. For text files, append a middle dot and `+N / −N`, the verified added and deleted line counts for the assessed versions. Binary diff and source-only headings omit the counts. A short overview may explain the file's role or accompanying changes.

Place each cross-file link on the words that identify the other file, its symbol, or its behavior. Link to the verified diff or source. A file-level link is enough when discussing the file as a whole or a flow across files. Use link syntax the current viewer supports. For a Windows Markdown link to a local source file by path, start the destination immediately with the drive letter, as in `[label](D:/project/src/task.dart)`. Verify the file at the absolute path used in the link. Keep SmartKit diff targets exactly as generated.

Fill the placeholders in the report language. Use a visible pipe for `<SEPARATOR>` between the change kind and its explanation. On either judgment axis, use a colon for `<TITLE_SEPARATOR>` after the verdict or its severity, following the report language’s punctuation and spacing conventions. Keep the spaced middle dot (` · `) between the verdict and severity. The [worked review group](../examples/review-group.md) shows the first group's opening, change items, verdicts, and progress.

````markdown
<REPORT_INTRODUCTION>

---

📄 **[<PATH_1>](<URL_1>)** · `+1 / −1`

**M1** · <ADD_LABEL><SEPARATOR><ONE_SENTENCE_EXPLAINING_THE_ADDITION_AND_PURPOSE>

---

📄 **[<PATH_2>](<URL_2>)** · `+9 / −4`

**M2** · <MODIFY_LABEL><SEPARATOR><CONCRETE_CHANGE_AND_ITS_EFFECT>

> ⏪ <PRIOR_BEHAVIOR>
>
> ⏩ <CORRESPONDING_NEW_BEHAVIOR>
>
> ❌ ⚖️ **<VERDICT>** · **P2**<TITLE_SEPARATOR><FINDING_TITLE>
>
> 💡 <SOLUTION_CONFIDENCE> · <ESTIMATED_CHANGE_SIZE> · <REMEDY>

**M3** · <DELETE_LABEL><SEPARATOR><REMOVAL_AND_REASON>

> <CALLER_IMPACT>

**M4** · <FIX_LABEL><SEPARATOR><BUG_AND_ITS_EFFECT_ON_CALLERS>

> ⏪ <TRIGGER_AND_INCORRECT_RESULT>
>
> ⏩ <CORRECT_RESULT_FOR_THE_SAME_TRIGGER>

---

<RESULT_AND_DECISIONS>

<EVIDENCE_AND_LIMITS>

📊 **<MAIN_PROGRESS>**

<CHOICES_OR_AUTHORIZED_WORK>
````

The progress line shown here belongs to an ordinary main group. Supplementary and repair reports state their own coverage and, when useful, that saved main progress is unchanged; they add no reviewed main files or change items.

## Explain each change in its own terms

Index each change item with the stable ID in bold and one of the fixed kind labels from the table below, in the report language. Choose the kind by tracing what happened to the behavior, entry point, responsibility, or contract across the assessed versions, following callers to a counterpart at another path when needed. One file can contain several kinds. For a repair or optimization, compare the contents immediately before and after that work.

Write the opening sentence or paragraph of the explanation on the index line, as in this addition.

**M1** · Add | The download page now shows the file size so readers can decide whether to download it over mobile data.

Open with the minimum context a reader new to the project needs. Identify the relevant screen, workflow, or contract, who uses it, and what they are doing. Explain the problem the change addresses when the requirements, callers, or diff establish it. When only the effect is established, report it. Call out missing rationale only when it affects a judgment. Put any continuation, comparison, and judgment together in one Markdown blockquote below the opening line.

| Kind | What the reader needs |
| --- | --- |
| **Add** | Name what is newly available and the purpose it serves. Identify who uses it or the problem it solves. |
| **Modify** | In the text immediately after the pipe on the Modify line, explain what changed for the user, caller, or maintainer and the concrete problem it addresses or introduces, when established. One sentence can cover a simple change. For a complex change, include only the trigger, cause, or consequence needed to understand its effect from that line alone. Show a concrete ⏪ prior / ⏩ new pair about the same behavior or responsibility in the blockquote before any verdict. Include both sides even for a tiny edit. |
| **Delete** | Name what was removed, why, and the material effect on existing callers. If an alternative exists, explain which uses it covers and what affected callers still need to do. |
| **Fix** | Use when the assessed change corrects a pre-existing bug. Show ⏪ the trigger and the incorrect result, then ⏩ the expected result the same trigger now produces, in the blockquote before any verdict. |

Start the comparison prose immediately after each arrow. Separate items with ordinary paragraph spacing.

### Choose the depth the reader needs

Assess reasonableness and elegance before choosing how much to write. All four approaches apply to any kind. A request that only limits the review to a file uses ordinary review judgment.

- **Compact presentation**: When the necessary context and effect of an Add or Delete fit in one sentence, use that sentence as the full explanation after the pipe. For a concise Modify or Fix, keep the required pair and make each side brief. Give comparisons and risks the space the reader needs to understand them.
- **Ordinary explanation**: Expand the explanation when a reason, mechanism, consequence, or guarantee that callers depend on helps the reader understand the change.
- **Issue detail**: Use this depth for every incidental O observation. Give the neutral context and expected behavior before the judgment. For a behavior defect, describe a concrete situation and what the user or caller observes, then connect that outcome to its cause. For a structural defect, identify the violated obligation and the consequence for callers or maintainers. For an optional improvement, explain the burden and the benefit of relieving it. For material uncertainty, distinguish established facts from the missing evidence and name the judgment it affects. Follow the judgment with the remedy or the evidence that would resolve the uncertainty.
- **Requested walkthrough**: When the user explicitly asks to explain a particular file or item, answer their question directly. Trace a concrete case as far as needed. When expanding a reported change, keep its ID and kind and carry forward any applicable finding. If the question concerns that finding, explain it once in the answer.

Give each item enough context to stand alone. Where they help, use concise actual excerpts, a diagram of paths or states, or enough proposed code to follow a fix. Preserve relevant state, error, and lifecycle context and label illustrative simplifications or proposed code. Define unfamiliar terms where they first appear. Quote UI text as displayed in the assessed version and leave paraphrases unquoted.

Show only defects, worthwhile optional improvements, or material uncertainty as judgments. Explain each issue once under the relevant axis. Prefix defects with ❌ ⚖️ or ❌ 🎨 and show their severity. A structural defect shown as ❌ 🎨 **Needs improvement** retains its classification as an unreasonable finding under the entry. Use 🎨 **Optional improvement** for a worthwhile optional remedy and ⚠️ ⚖️ or ⚠️ 🎨 for an **Uncertain** judgment. Place a finding that involves several files under the item where its cause is clearest; refer to that item from related file blocks instead of repeating the finding.

### Format remedies and evidence requests

Write each concrete remedy as `💡 <solution confidence> · <estimated change size> · <remedy>` in the report language, after any judgment. Apply this format to defects, worthwhile optional improvements, and concrete incidental O recommendations, including a remedy that introduces proposed code.

State how confident you are that the proposed change will solve the problem. The finding's verdict carries its P0–P3 severity where applicable. Estimate change size from the parts of the project the remedy would touch, including necessary supporting changes. Mark file and line counts as estimates when the evidence supports them. When the total scope is unclear, say what part is known and what still needs checking. If the evidence supports no estimate, say that the size is unknown.

For a note that only identifies evidence needed to resolve uncertainty, write `💡 <evidence needed>`. In the closing and action choices, refer to the items and state their effects without repeating the confidence and size fields.

## Preserve identities and visible coverage

Show every changed non-test file in a repair report, including supporting files. Tests appear with verification evidence under the repository's classification. Compact presentation does not narrow complete repair or affected-context assessment.

Keep an existing item's ID and explain it once under its responsible file. Separately explained supporting changes take the next unused M IDs from the entry's continuous sequence; connect them to the original repair in the introduction. For example, a repair after M1–M10 can contain M2, M11, and M12 across three files without changing main progress. References to M2 explain the relationship rather than creating another numbered item. Accompanying changes without a separate item can use a short file overview.

In selected-O work, keep the selected O IDs and use file overviews for supporting changes; they create neither new O observations nor M items. Use the change-item format for the implemented change under its selected O ID, with any resulting finding.

Keep the ID and title for an incidental O observation without a change label. Place these O items after M items under their source file. A file containing only O items has the same heading with a verified source link and follows the main file blocks. If no single-file attribution is useful, put the observations after the file blocks with a horizontal rule before them and before the closing. Include the entry's required evidence, impact, independence, and recommendation or benefit; any judgment lines follow the same icon and severity conventions. Placement changes neither main progress nor delivery or Viewed eligibility.

## Close with the result and the next decision

Keep these four parts in order and omit empty categories:

1. **Result and decisions**: State the group conclusion or the repair's actual completion status. Name pending unreasonable IDs with severity and impact, retained trade-offs, and outstanding optional remedies and benefits. Restate each incidental O observation shown in the report in its own sentence with its O ID and the core issue so the sentence makes sense on its own. Summarize material uncertainty separately with ⚠️, the corresponding item IDs, observed risks, and unresolved context.
2. **Evidence and limits**: State the checks actually performed, results, and material gaps. When reporting a test coverage gap, check the existing cases and their setup paths. Name the specific condition or sequence left untested. For a repair, identify coverage of all changed non-test files and affected previously reviewed context, with verification records and available logs. Distinguish successful edits from unavailable required checks or incomplete re-review, which leave the dependent remedy incomplete. Tests remain evidence, and author-reported checks remain distinguishable from executed checks.
3. **Progress or coverage**: For a main group, show only the cumulative reviewed-file fraction and number of displayed main change items in the report language. For supplementary, repair, or selected-O work, state its coverage separately and preserve the saved main total and position.
4. **Choices or remaining authorized work**: Render the entry's applicable menu with concrete IDs, effects, and next position. If delivery is already selected, retain its pending intent and use that decision table. When no new decision remains, state and continue the authorized work without asking for Pass again. Explain an unavailable prerequisite without a selectable remedy as a limitation, not an invented action choice.

## Render choices consistently

Selection, labels, recommendation, ordering, and scope come from the entry and its stage tables. Use a Markdown `-` list with one option per item and no blank lines between items. Give each option a consecutive uppercase letter and bold its short action label. Mark the recommended action with a parenthesized recommendation after its label. For every option, follow the header with a colon and its concrete effects. Use the entry's fixed labels for standard actions in the report language.

In this example, Pass is recommended and another group remains.

- A. **Pass** (recommended): Prepare and complete applicable delivery, then review the next group.
- B. **Continue**: Review the next group without delivery.

Use the same rendering for workspace menus. Use Continue for read-only advancement to the next group and Finish at scope end.

## Check the report before sending

Confirm the first group places the standalone Change Overview section after verified scope and workspace context and before the horizontal rule that introduces the first file block. Check that the overview explains why the change is needed. Read each item on its own from the perspective of a reader new to the project. Check that every change item begins its explanation after the localized pipe on the same line and that the opening gives the relevant context and supported purpose. Read the text after the pipe on each Modify line by itself. Can the reader tell what behaves differently and what problem that solves or causes, if one is known? For Modify and Fix, verify a concrete, matched before/after pair. Check the colon on each judgment title and that the judgment explains why the issue matters. In a behavior finding, describe the situation and observable result in everyday words before introducing exact technical conditions or unfamiliar terms. Verify that quoted UI text matches the displayed wording. Check that each concrete remedy uses the 💡 format in the report language.

Check that file counts and link destinations match the assessed versions. Check that every required file has a usable link and that each screen, caller, or owner named from another file is linked at its mention. Check each item's ID and kind against the assessed change. Read additions and deletions for purpose and caller impact. Check that each item appears once in the body. Check each incidental O observation for correct placement and Issue detail in the body and for its own closing sentence with its O ID and core issue. Check accurate repair status and checks, unchanged main progress for additional coverage, visible uncertainty warnings, and the menu's punctuation, scope, recommendation, and effects.
