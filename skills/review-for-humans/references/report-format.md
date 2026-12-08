# Report Format

The [Skill entry](../SKILL.md) owns assessment, findings, identities, progress, actions, and decisions. This reference owns how to present them: scope, file blocks, explanation depth, closing, and menus. Ordinary, supplementary, repair, and selected-O reports share this layout. The entry's scenario examples illustrate its use; their fictional paths, source, checks, and results establish no execution evidence.

## Expand a reported file or item

Answer a question about a displayed M item or a file with displayed M items using a focused walkthrough. A selected heading from the report followed by “Why did this change?” is enough to identify the file. A named M ID identifies the item. Use the displayed report as evidence for the current question, including a report inherited by a conversation branch. Honor an explicit request for a brief answer. Answer independent code questions on their own terms.

Find the 📄 heading in the report being discussed by matching the file name or locating the file block that contains the named M item. Copy that entire Markdown line verbatim before the items, including its original link label and destination and any displayed line counts. If the original heading cannot be recovered, state the gap and use only source links verified for the assessed comparison.

Use that report's comparison. For a file-level question, expand all M items already shown for that file. When the question names an M ID, focus on that item. Keep the original IDs, change kinds, and applicable findings. Keep the matched ⏪ and ⏩ comparison for Modify and Fix. Treat the walkthrough as a read-only answer and preserve the main review position and pending decision.

Explain each change's reason and trace a concrete caller or workflow to an outcome the reader can verify. Link the relevant source at the assessed version. Explain material design trade-offs and identify any evidence limits that affect the answer. When citing a test, distinguish its definition from any run result. If the question concerns a finding, explain it once in the item.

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

When reissuing a verified report or showing its file blocks again for the same fixed comparison, copy the complete Markdown headings wherever their links still apply. Treat each link destination as opaque. Use the saved Markdown directly, or recover the exact link from the verified tool result. Before sending, compare each destination character for character with that source.

Place each cross-file link on the words that identify the other file, its symbol, or its behavior. Link to the verified diff or source. A file-level link is enough when discussing the file as a whole or a flow across files. Use link syntax the current viewer supports. For a Windows Markdown link to a local source file by path, start the destination immediately with the drive letter, as in `[label](D:/project/src/task.dart)`. Verify the file at the absolute path used in the link. Keep SmartKit diff targets exactly as generated.

Fill the placeholders in the report language. Use a visible pipe for `<SEPARATOR>` between the item label and its explanation. The [worked review group](../examples/review-group.md) shows the first group's opening, change items, incidental observations, verdicts, and progress. O1 in the template is a demonstrated behavioral defect.

````markdown
<REPORT_INTRODUCTION>

---

📄 **[<PATH_1>](<URL_1>)** · `+1 / −1`

**M1** · <ADD_LABEL><SEPARATOR><ADDITION_AND_PURPOSE>

---

📄 **[<PATH_2>](<URL_2>)** · `+9 / −4`

**M2** · <MODIFY_LABEL><SEPARATOR><CONCRETE_CHANGE_AND_SUPPORTED_PURPOSE>

> ⏪ <PRIOR_BEHAVIOR>
>
> ⏩ <CORRESPONDING_NEW_BEHAVIOR>
>
> <JUDGMENT>
>
> <REMEDY>

**M3** · <DELETE_LABEL><SEPARATOR><REMOVAL_AND_REASON>

> <CALLER_IMPACT>

**M4** · <FIX_LABEL><SEPARATOR><CORRECTION_AND_CALLER_EFFECT>

> ⏪ <TRIGGER_AND_INCORRECT_RESULT>
>
> ⏩ <CORRECT_RESULT_FOR_THE_SAME_TRIGGER>

**O1** · <INCIDENTAL_OBSERVATION_LABEL><SEPARATOR><CONCRETE_OBSERVATION>

> <CONTEXT_AND_EVIDENCE_OF_INDEPENDENCE>
>
> ❌ ⚖️ **<UNREASONABLE_LABEL>** · **<SEVERITY>**<COLON><TRIGGER_AND_CONCRETE_IMPACT>
>
> 💡 <COMPLEXITY> · <ESTIMATED_LINES><COLON><WHAT_TO_CHANGE_AND_HOW>

---

<RESULT_AND_DECISIONS>

<O1_AND_ITS_CORE_ISSUE_IN_ONE_SENTENCE>

<EVIDENCE_AND_LIMITS>

📊 **<MAIN_PROGRESS>**

<CHOICES_OR_AUTHORIZED_WORK>
````

The progress line shown here belongs to an ordinary main group. Supplementary and repair reports state their own coverage and, when useful, that saved main progress is unchanged; they add no reviewed main files or change items.

## Explain each change in its own terms

Index each change item with its stable ID in bold and its change kind from the table below, expressed in the report language. Choose the kind by tracing what happened to the behavior, entry point, responsibility, or contract across the assessed versions, following callers to a counterpart at another path when needed. One file can contain several kinds. For a repair or optimization, compare the contents immediately before and after that work.

Write the opening sentence or paragraph of the explanation on the index line, as in this addition.

**M1** · Add | The download page now shows the file size so readers can decide whether to download it over mobile data.

For every M item, use the opening immediately after the pipe to describe the concrete change and the relevant problem, purpose, or effect that the evidence supports. Give the context a reader new to the project needs, such as the affected workflow or caller. One sentence can explain a simple change. For a more involved change, include the trigger, cause, or impact needed to understand it. Call out missing rationale only when it affects a judgment. Put any continuation, comparison, and judgment together in one Markdown blockquote below the opening line.

| Kind | What the reader needs |
| --- | --- |
| **Add** | Name what is newly available and the purpose it serves. Identify who uses it or the problem it solves. |
| **Modify** | Show a concrete ⏪ prior / ⏩ new pair about the same behavior or responsibility in the blockquote before any verdict. Include both sides even for a tiny edit. |
| **Delete** | Name what was removed, why, and the material effect on existing callers. If an alternative exists, explain which uses it covers and what affected callers still need to do. |
| **Fix** | Use when the assessed change corrects a pre-existing bug. Show ⏪ the trigger and the incorrect result, then ⏩ the expected result the same trigger now produces, in the blockquote before any verdict. |

Start the comparison prose immediately after each arrow. Separate items with ordinary paragraph spacing.

### Choose the depth the reader needs

Assess reasonableness and elegance before choosing how much to write. All four approaches apply to any kind. A request that only limits the review to a file uses ordinary review judgment.

- **Compact presentation**: For a self-contained Add or Delete, the opening can serve as the full explanation. For a concise Modify or Fix, keep the required pair and make each side brief. Give comparisons and risks the space the reader needs to understand them.
- **Ordinary explanation**: Expand the explanation when a reason, mechanism, consequence, or guarantee that callers depend on helps the reader understand the change.
- **Issue detail**: Use this depth for every incidental O observation. Give neutral context and any applicable expectation before the judgment. For a behavioral defect, describe the trigger and observable result in everyday words before explaining the technical cause and why it matters. For a structural defect, name the violated obligation and make its impact on callers or maintainers clear, even when there is no runtime failure. For an optional improvement or material uncertainty, lead with what is established, then state the benefit or the missing evidence and judgment it affects. Follow the judgment with the remedy or evidence request.
- **Requested walkthrough**: When the user asks to explain a particular file or item, answer the question directly and trace a concrete case as far as needed. Use the [focused walkthrough](#expand-a-reported-file-or-item) for displayed M items. For other reported changes, keep the ID, kind, and applicable findings, and explain each finding once.

Give each item enough context to stand alone. Where they help, use concise actual excerpts, a diagram of paths or states, or enough proposed code to follow a fix. Preserve relevant state, error, and lifecycle context and label illustrative simplifications or proposed code. Define unfamiliar terms where they first appear. Quote UI text as displayed in the assessed version and leave paraphrases unquoted.

Show only defects, worthwhile optional improvements, or material uncertainty as judgments. Explain each issue once under the relevant axis. Prefix defects with ❌ ⚖️ or, for **Needs improvement**, ❌ 🎨, and show their severity. Use 🎨 **Optional improvement** for a worthwhile optional remedy and ⚠️ ⚖️ or ⚠️ 🎨 for an **Uncertain** judgment. Place a finding that involves several files under the item where its cause is clearest; refer to that item from related file blocks instead of repeating the finding.

On first reporting an O item, use the layout of an M item with a finding. Keep the ID and concrete observation on one line, followed by a single blockquote with independence evidence, verdict and impact, and the 💡 advice. Omit the ⏪ and ⏩ comparison.

When a reply reports a new or updated incidental O item, run this Skill’s observation renderer for that item. Supply one standalone sentence stating the problem, plus the localized label, independence evidence, verdict, impact, and advice. Include severity in a defect verdict. Estimate a concrete remedy as described below.

```sh
python "<skill-root>/scripts/render_observation.py" O2 --label "Incidental observation" --issue "Archived empty files show an unknown size." --context "The archive formatter and its callers match in both versions and retry never uses them." --verdict "❌ ⚖️ **Unreasonable** · **P3**" --impact "Readers cannot distinguish zero bytes from a missing size." --estimate "Low complexity · about 1–3 lines" --remedy "Update the archive size check. Treat only a missing value as unknown."
```

Place the returned JSON’s `body` unchanged at the location specified below and its separate `closing` sentence in Result and decisions. Use both in a follow-up reporting just one O item. Use `--fullwidth` for Chinese punctuation. For an evidence-only request use `--evidence-request` in place of `--estimate` and `--remedy`. The reviewer supplies the judgment. Correct supported inputs and retry an input error. Disclose any material evidence gap and apply the entry’s uncertainty rule if independence is unproven. If the helper cannot run, disclose the limitation and assemble the same body and closing using the template above. Only an implemented O repair takes its actual change kind and applicable comparison.

### Format remedies and evidence requests

After any judgment, write each concrete remedy on a single line in the report language, without a heading or emphasis. Choose low, medium, or high complexity and give an estimated implementation line count or range. After the colon, name the main parts that would change in one sentence and explain how to change them in the next. Use this format for defects, optional improvements, and concrete incidental O recommendations, including those followed by proposed code.

> 💡 Low complexity · about 1–3 lines: Update the migration. Read the timeout from the shared defaults.

Count only handwritten, non-test lines the remedy would need to add, edit, or remove. Exclude tests, test fixtures, generated output, and verification work. Where useful, mention needed tests or checks on the same remedy line. If only part of the implementation can be sized, say which part the estimate covers and which still needs inspection.

For an evidence-only request, follow 💡 with the evidence that would resolve the uncertainty. In the closing and action choices, refer to the items and state their effects without repeating the estimate.

## Preserve identities and visible coverage

Show every changed non-test file in a repair report, including supporting files. Tests appear with verification evidence under the repository's classification. Compact presentation does not narrow complete repair or affected-context assessment.

Keep an existing item's ID and explain it once under its responsible file. Separately explained supporting changes take the next unused M IDs from the entry's continuous sequence; connect them to the original repair in the introduction. For example, a repair after M1–M10 can contain M2, M11, and M12 across three files without changing main progress. References to M2 explain the relationship rather than creating another numbered item. Accompanying changes without a separate item can use a short file overview.

In selected-O work, keep the selected O IDs and use file overviews for supporting changes; they create neither new O observations nor M items. Report the implemented change in the change-item format under its selected O ID, with the actual change kind and that kind's comparison rules. Include any resulting finding.

Place incidental O items after M items under their source file. A file containing only O items has the same heading with a verified source link and follows the main file blocks. If no single-file attribution is useful, put the observations after the file blocks with a horizontal rule before them and before the closing. Placement changes neither main progress nor delivery or Viewed eligibility.

## Close with the result and the next decision

Keep these four parts in order and omit empty categories:

1. **Result and decisions**: State the group conclusion or the repair's actual completion status. Name pending unreasonable IDs with severity and impact, retained trade-offs, and outstanding optional remedies and benefits. Restate each incidental O observation shown in the report in its own sentence with its O ID and the core issue so the sentence makes sense on its own. Summarize material uncertainty separately with ⚠️, the corresponding item IDs, observed risks, and unresolved context.
2. **Evidence and limits**: State the checks actually performed, results, and material gaps. When reporting a test coverage gap, check the existing cases and their setup paths. Name the specific condition or sequence left untested. For a repair, identify coverage of all changed non-test files and affected previously reviewed context, with verification records and available logs. Distinguish successful edits from unavailable required checks or incomplete re-review, which leave the dependent remedy incomplete. Tests remain evidence, and author-reported checks remain distinguishable from executed checks.
3. **Progress or coverage**: For a main group, show only the cumulative reviewed-file fraction and number of displayed main change items in the report language. For supplementary, repair, or selected-O work, state its coverage separately and preserve the saved main total and position.
4. **Choices or remaining authorized work**: In an ordinary group that shows M items, include this cue in the report language. “Select a file heading or name an M item in a follow-up for a walkthrough with the original file diff link.” Render the entry's applicable menu with concrete IDs, effects, and next position. If delivery is already selected, retain its pending intent and use that decision table. When no new decision remains, state and continue the authorized work without asking for Pass again. Explain an unavailable prerequisite without a selectable remedy as a limitation, not an invented action choice.

## Render choices consistently

Use the entry and its stage tables to determine which actions to offer, their scope and order, and which to recommend. Use a Markdown `-` list with one option per item and no blank lines between items. Give each option a consecutive uppercase letter and bold its short action label in the report language. Mark the recommended action with a parenthesized recommendation after its label. For every option, follow the header with a colon and its concrete effects.

In this example, Pass is recommended and another group remains.

- A. **Pass** (recommended): Prepare and complete applicable delivery, then review the next group.
- B. **Continue**: Review the next group without delivery.

Use the same rendering for workspace menus. Use Continue for read-only advancement to the next group and Finish at scope end.

## Check the report before sending

Confirm the first group places the standalone Change Overview section after verified scope and workspace context and before the horizontal rule that introduces the first file block. Check that the overview explains why the change is needed. Read each item on its own from the perspective of a reader new to the project. Check that every M item's opening follows the localized pipe on the same line and describes the concrete change with the detail the reader needs. For Modify and Fix, verify a concrete, matched before/after pair. Check that the judgment itself explains the issue and why it matters. In a behavior finding, describe the situation and observable result in everyday words before introducing exact technical conditions or unfamiliar terms. Verify that quoted UI text matches the displayed wording. Check that each concrete remedy uses the 💡 format in the report language.

Check that file counts and link destinations match the assessed versions. Check that every required file has a usable link and that each screen, caller, or owner named from another file is linked at its mention. Check each item's ID and kind against the assessed change. Read additions and deletions for purpose and caller impact. Check that each item appears once in the body. Match each incidental O ID in the report body to its closing sentence. For that ID, locate the correctly placed same-line observation and one blockquote containing independence evidence, a verdict with impact and any defect severity, and a separate 💡 line with an estimate for a concrete remedy. Locate the sentence in the closing that names the ID and its core issue. Fill in any missing part before sending. Check accurate repair status and checks, unchanged main progress for additional coverage, visible uncertainty warnings, and the menu's punctuation, scope, recommendation, and effects.
