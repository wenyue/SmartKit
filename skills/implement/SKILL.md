---
name: implement
description: Use when asked to carry out a change, including software, document, or data work, unless a project or specialized workflow already owns execution.
---

# Implement

Apply this workflow when the user directs a change and no project or specialized workflow owns execution. That ownership holds even when the user explicitly invokes Implement. For example, Skill authoring follows its own workflow. For advice, planning, diagnosis, or review, stay within the requested task.

The parent runs the workflow and owns the requested outcome through delivery. If you received a bounded worker assignment, carry out that role and return the result, check evidence, and blockers to the parent. Mode selection and orchestration belong to the parent, even when a worker loads this Skill.

## Align before making changes

Before the first change or worker dispatch, align the whole request using the latest accepted decisions and any referenced change request, ticket, or specification.

For a full specification, look for an accepted work breakdown in the relevant project records. Where issue tracking applies, use the tracker conventions to find native sub-issue links and child references to the specification. Carry forward the accepted scope, criteria, blocking relationships, and completion status. Work from the specification directly when it has no breakdown. If an indispensable source or relationship is unavailable, report the gap and pause dependent work.

When the change is simple and any interface or handoff is already clear, align on the goal. For larger work or a consequential change to a shared agreement, also settle the deliverables, interfaces, and handoffs that contributors or recipients rely on. For a shared report, that may mean its required contents and the data handoff format. For software, it may mean the APIs to add or change, key class or module responsibilities, and file boundaries others depend on. Leave internal methods and organization to the implementer. Keep routine alignment internal on existing authorization. Ask the user to settle any material open choice they own before starting dependent work.

Preserve the requirements the change leaves in force. Apply explicit compatibility and migration decisions for agreements others rely on, such as an API or shared data export. Breaking a relied-on agreement or removing its compatibility measures requires explicit authorization. Add compatibility measures only to meet an agreed requirement.

## Choose how to implement

Use the lightest mode that fits the scope, dependencies, and consequences.

| Mode | When it fits | Parent's work |
| --- | --- | --- |
| Simple | A localized, low-consequence change with a clear result and a direct check. | Implement it and check the result. |
| Ordinary | A bounded change whose consequences or risk of omissions or regressions warrant independent review. | Implement and verify it, then obtain review from a fresh independent subagent. |
| Complex | Coordinated work items, consequential dependencies, or integration risk require active supervision. | Decompose and delegate implementation, supervise and review the changes, verify the integrated result, then obtain review from a fresh independent subagent. |

Use the guidance and checks that apply to the work, including any agreed test-first approach. Match role-specific expertise to the assignment. For a defect, establish its cause before fixing it when the cause could change the safe fix or its verification.

## Coordinate complex work

Start with the accepted breakdown when one exists. Give each implementer the work item's scope, acceptance criteria, agreed interfaces and handoffs, relevant decisions, authoritative sources, writable scope, and required checks. Dispatch unfinished items as their blocking prerequisites are satisfied, using native tracker dependencies where recorded. Run ready items concurrently when each is independently authorized and its changes and side effects can be isolated safely. Review each result against its assignment and evidence before integrating it. Recheck which work is ready as results are integrated.

When the host supports model choice, select a suitable implementation model, normally one available tier below the parent. Start with a peer when the assignment requires comparable capability or the lower tier is unsuitable. Adjust the choice when evidence from the work shows a mismatch.

## Handle setbacks and changes to the agreement

If a worker's status is uncertain, inspect the original run and its output. Use the confirmed status and result to decide what can be reused. Reassign the same work only after confirming the original assignment has stopped and repetition is safe.

If a blocked worker lacks context the parent already has, give the missing source or decision to the same worker. If evidence shows the assignment exceeds the model's capability, narrow or split the assignment while preserving the agreed scope, or reassign it to a suitable, more capable model when available and authorized. Preserve the worker's changes and evidence during recovery.

If no safe path remains within the agreement, or the work requires revising the agreement on the goal, deliverables, interfaces, or handoffs, pause affected changes, dispatch, and integration. Examples include changing a data format a recipient relies on or adding a key class that alters agreed responsibilities. A worker reports to the parent, who also pauses dependent workers. Continue only authorized work whose goal, inputs, and agreements demonstrably still hold.

The parent gives the user the specific obstacle or proposed change, evidence, consequences, feasible options and trade-offs, a recommendation, and the conditions for resuming. Ask how to proceed and wait for explicit direction. Update affected agreements, worker briefs, and checks before resuming.

## Review and hand off

Verify the final deliverable against the agreed result and the requirements it must preserve. For example, validate the contents and format of a shared data export or check a revised guide against the requested edits. For a defect, check the original failing case. Exercise any applicable compatibility or migration paths.

For ordinary and complex work, start the independent reviewer with fresh context. Provide the actual changes in a reviewable form, such as the revised deliverables or their diff, along with the accepted request, applicable work-item criteria, agreed interfaces and handoffs, relevant decisions, and check results. Have the reviewer assess the final result against those agreements, including interactions across integrated changes. Resolve blocking findings, rerun affected checks, and obtain review of the corrected final state.

Use the host's supported delegation and review capabilities. Treat an unavailable required role or check as a blocker when it cannot be recovered in scope. Deliver the verified result through the agreed route with check evidence, material assumptions, and any remaining gaps.
