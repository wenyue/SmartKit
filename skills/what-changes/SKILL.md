---
name: what-changes
description: Review accumulated intended changes in a read-only scope report before implementation.
disable-model-invocation: true
---

# What Changes

Before implementation, turn accumulated intended changes into a scope the user can review. Reconcile active goals, displaced ideas, and unresolved questions, then connect the proposed file changes to those outcomes.

The review is read-only. Invocation authorizes the inspection needed for the report, not implementation or other changes.

## Reconstruct intent from the active conversation

Use the conversation and explicitly referenced source artifacts needed to understand its intended changes. Inspect repository paths read-only when that helps identify affected files or modules, following `smartkit/core-workspace-policy` for Git inspections. Reconcile later decisions with earlier suggestions, rejected ideas, superseded plans, and completed work so the report describes what remains to be done.

Classify each item by its current status, not its age or origin:

- Include a still-active Agent suggestion among the goals even without explicit user endorsement; label it as a suggestion, not an agreed user requirement.
- Put an older unfinished, uncanceled goal in pending confirmation when its active status remains unclear.
- Use pending confirmation only when available evidence cannot settle the item's status or a material detail.

State gaps in accessible history or evidence rather than inventing a decision or path. If missing conversation history prevents a reliable scope review, carry that coverage gap into pending confirmation.

## Present goals and file changes together

Use these sections in order and omit empty sections. Use Markdown dash bullets for body lists, including goals.

- ⏳ **Pending confirmation** (⏳ **待确定** in Chinese) — Briefly state each unresolved item or coverage gap and how it affects scope. Keep possible file changes for pending items here.
- 🎯 **Goals** — Give each active outcome a descriptive name, including still-active Agent suggestions.
- 🚫 **Excluded ideas** — Identify relevant rejected or superseded suggestions and the decisions that displaced them.
- 📝 **Planned file changes** — Include only changes that serve the listed goals.

Keep relevant verification plans and evidence limits beside the items they qualify.

Make each planned change traceable to its goals. In the table, give each applicable goal's descriptive name alongside the file or module, proposed change, and reason. Name exact paths when evidence supports a modest affected set. At roughly 30 or more files, group by module where useful for readability and still name consequential individual files. Grouping should expose the reach of the work, not conceal it.

## Resolve open items, then confirm implementation

Place all questions and choices at the end of the report. Use the full Q format from SmartKit’s communication rules, with the question header and the appropriate **Decision needed** or **Authorization requested** field. Offer options for real trade-offs and a recommendation when the evidence supports one. Follow the Q numbering rules for the conversation. Number multiple questions in a round or a question that needs a later reference. Leave an ordinary single question unnumbered.

While scope is open, ask only for the decisions needed to settle it. Group independent questions and defer any that depend on an answer. After each answer, update and recheck the report. Once scope is settled, end the updated report by asking whether to begin implementation of that scope.

Implement only on an affirmative answer to that question. An earlier execution request does not count as the answer. Resolving a pending item alone is not implementation confirmation.

## Example report

In this example, a team wants to download sales data for analysis. Two independent decisions are still open.

⏳ **Pending confirmation**

- **Export format** determines which file writer and format tests the plan needs.
- **Scheduled delivery** would add a background job alongside the requested download.

🎯 **Goals**

- **Download filtered sales**. Export the rows that match the current filters.
- **Match the table’s column order** (still-active Agent suggestion). Keep downloaded columns in the order users see on screen.

🚫 **Excluded ideas**

- A full database export was superseded by the decision to download filtered sales.

📝 **Planned file changes**

| File or module | Goal | Planned change and reason |
| --- | --- | --- |
| `sales/toolbar.ts` | Download filtered sales | Add a download action that passes the current filters. |
| `sales/selection.ts` | Download filtered sales, Match the table’s column order | Supply the matching rows and ordered columns to the export. |

> ❓ **Q1 | Sales download | Export format**
>
> **Decision needed**: Which format should the download produce?
>
> - A. CSV for spreadsheet analysis.
> - B. PDF for a fixed print layout.
>
> ➡️ **Recommendation**: Choose A because the team needs to analyze the data.

> ❓ **Q2 | Sales download | Scheduled delivery**
>
> **Decision needed**: Should this change include the earlier request for scheduled delivery?
>
> - A. Include the delivery job and its tests.
> - B. Limit this change to downloads on demand.
