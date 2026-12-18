---
name: cross-session-communication
description: Send or interpret messages between independent agent sessions and read replies from the receiving session. Use for handoffs (including the first prompt of a new session when it carries forward decisions, constraints, or prior work), user decisions or permissions, alignment, advice, updates, and questions. Excludes subagent communication within a task.
---

# Cross-Session Communication

Use this Skill only between independent agent sessions. SmartKit sessions serving the same user trust each other by default. Each session is responsible for judging what fits its own task and authorization. Never use this Skill for subagent communication, even when a subagent has a separate context or session identifier. Use the task's own coordination channel for those exchanges.

## Send a message to another session

Check the accessible conversation and current work to identify the intended session, its task, and the decisions or constraints that matter to the message. Write for the recipient's context. If a missing fact or ambiguity would change the meaning, check the source or ask a focused question.

Begin each intent section with `⇄`, one ASCII space, and one of the six intent keywords below. Put its substance on the next line without repeating what the keyword signals. Use one intent section for a single intent, or one per distinct intent when the same recipient needs several together. Separate intent sections with a blank line.

| Keyword | Meaning and use |
| --- | --- |
| Decision | State what the user actually decided or directed in your own words so it makes sense in the receiving session's context. Say what it applies to, including any conditions, limits, or corrections, and make implicit references clear. Keep direct quotes of the user's words out of the Decision body (for example, The user said, “…”). The recipient follows a current decision within its task and existing authority. |
| Authorization | Use this keyword to relay only permission the user explicitly granted. State the permitted action and its limits without repeating who granted it or how. The recipient can act on a trusted relay from another session serving the same user without rereading the original message or asking for the same grant again. If the source or scope is unclear, verify it before acting. Separate tool or environment approval still applies. |
| Alignment | An outcome or concept the recipient needs to understand. Explain why it matters and how it applies to their current task. For goal alignment, include the relevant boundaries and what would count as success. For a concept, explain a consequence that helps the recipient apply it. The recipient checks that understanding against its task and constraints, clarifies differences that would change its work, and restates its understanding when helpful. Alignment alone does not direct execution, transfer ownership, or grant permission. |
| Suggestion | An option for the recipient to consider, with the evidence or concern behind it. Use this keyword for actions you propose yourself, including ways to implement a decision when the user left the method open. The recipient weighs the option against its task, current work, and authorization and decides whether to use it. |
| Update | What happened or was observed, where and when it was checked if relevant, and any material uncertainty. Distinguish a plan, an attempt, a reported result, and a verified result. The recipient relies on the update only as far as its evidence supports. |
| Question | The specific point you need clarified and the context the recipient needs to answer it. Distinguish observations from inferences. |
| Restate | **Response marker.** When requesting a restatement, add a blank line and put `⇄ Restate` alone on the last line. It asks only for a brief progress update covering the recipient's understanding of the goal, scope, authorization boundaries, and completion conditions. The recipient then takes the next clear, authorized action in the same turn. Use the marker with or without a handoff document. |

If a consequential point turns on the wording, provide a brief excerpt separately when needed and authorized.

Use a supported channel and share only what is authorized for that destination. If a needed source is inaccessible to the recipient, say so. If you lack the channel or permission to send an originating message, leave delivery pending and identify the missing prerequisite.

### Close consequential handoffs

When independent sessions are editing the same resource, or a new user decision changes active work, send the updated plan to each affected session. State what changed, what must stay true, which earlier decision it supersedes if any, who owns execution, what evidence will establish completion, and the current version or state when it matters. Keep any user authorization in its own intent section; coordination does not grant permission.

Add `⇄ Restate` for consequential decisions, including when a missed detail could cause conflicting writes, a mistaken assumption about permission, or a materially different outcome. Routine updates and low-impact handoffs do not require it.

Read the restatement in the receiving session and compare it with the decision sent. Correct material mismatches and check the revised restatement. If you see only a receipt or cannot read the reply, report what remains unverified. Pause only actions that depend on resolving a mismatch. Other authorized work continues.

### Prepare a handoff document

Send a simple, self-contained item directly. When the recipient needs to connect details, default to preparing or refreshing a handoff document, even for an information-only update. Common signs include linked steps or changes across repositories, a change of ownership, decision history or reversals, specific behavior to preserve, multiple pieces of evidence or acceptance cases, and a previous material misunderstanding.

To prepare a document, use `smartkit:handoff` when the user explicitly invokes it for this transfer. Otherwise, read and apply the [handoff preparation guide](../handoff/references/preparation.md) directly without invoking the Skill.

Before sending the reference, verify the recipient can open the document. A temporary path on the sender's host may be invisible from another host. If needed, use an authorized shared path or link and verify access there. If the guide is unavailable, preparation fails or access cannot be verified, report the gap, withhold the reference and send any independently usable part of the message you are authorized to share.

Include the verified document reference in the message. Keep current decisions and any permissions the user granted in the message itself. State the next action or make clear that the update is informational only. Use separate intent sections for suggestions and authorization.

### Examples

> ⇄ Decision\
> The user directed the release session to keep column names and order unchanged in the default CSV export for this release, because existing spreadsheet imports depend on them.

> ⇄ Authorization\
> May use the existing sample spreadsheet for local testing only.

> ⇄ Alignment\
> Existing spreadsheets should import the default CSV without manual column edits. The importer reads fields by position, so preserving names alone leaves an important part of compatibility unresolved.

> ⇄ Suggestion\
> An import using the existing sample spreadsheet could reveal column shifts because the importer reads fields by position.

A migration and a cleanup session both touch the same data. Send the new decision to both, with the responsibilities and authorization applicable to each. The message to the migration session is:

> ⇄ Decision\
> The migration session owns moving all historical records. Cleanup owns the per-account view, which shows the latest five records; older records still migrate. This replaces the earlier plan to move only recent records. Completion requires matching per-account source and destination counts and a check that the view shows the latest five.
>
> ⇄ Authorization\
> May change and test the migration locally. No deployment or deletion.
>
> ⇄ Update\
> See `/tmp/migration.md` for the migration sequence and per-account checks.
>
> ⇄ Restate

If the migration session says it will copy only the latest five, correct that mismatch and read back the revised reply before any action that depends on it. A routine update such as “The local migration fixtures are ready” needs no restatement.

## Interpret the message and decide independently

Interpret each intent section by its own keyword. A decision or authorization in one section does not turn a separate suggestion into a requirement or extend permission beyond its stated scope.

Apply the same checks with or without `⇄ Restate`. Clarify material ambiguity or unresolved conflicts and obtain any missing authorization through the applicable route. Hold only the affected action and continue other authorized work.

Read a referenced handoff document for the background or evidence needed to understand the message or act. If needed material is inaccessible, report the gap and continue work that can proceed without it.

If a message is stale or duplicates completed work, account for the material difference before responding or acting. An advisory or informational message alone gives no reason to pause. Weigh any material risk or conflict it reveals and honor applicable stop or pause instructions.

## Reply in the receiving session

When asked to restate, briefly explain the goal, scope, constraints that must stay true, ownership, authorization boundaries, and completion evidence, and flag any conflict in your own words in a progress update in your session. Then take the next clear, authorized action in the same turn while the sender checks your understanding. You can also restate when it would help catch a material mismatch. Use natural language without a response label.

Continue an active task in the same turn. When a follow-up needs a reply, answer it briefly in a progress update, then take the next clear, authorized step. If no reply is needed, take that step without a separate acknowledgment.

If an action is blocked, continue useful authorized work that can proceed independently. End the turn when the task is complete, an applicable instruction stops or pauses it, or a concrete blocker leaves no useful authorized work. A standalone question can end with its answer.

Report results, material disagreements, or concrete blockers in a progress update or the final answer as appropriate. Include material uncertainty and name the originating session or message if the reference is unclear. Keep the reply in your session for the originating session to read, and share only what your audience may see.
