---
name: implement
description: Use when the user asks to implement a change from prior discussion, a change request, a ticket, or a full specification.
---

# Implement

Apply this workflow when the user directs implementation. For advice, planning, diagnosis, or review, follow the requested task until the user directs a change.

The parent runs the workflow and owns the requested outcome through delivery. If you received a bounded worker assignment, carry out that role and return the result, check evidence, and blockers to the parent. Mode selection and orchestration belong to the parent, even when a worker loads this Skill.

## Align before making changes

Before the first edit or worker dispatch, apply the current pre-change alignment once to the whole request. Recover the latest agreed intent, decisions, constraints, and success criteria. Read the referenced ticket or specification.

For a full specification, use the project's records and tracker conventions to find associated work items. Where applicable, check native sub-issue links and look for child tickets that reference the specification. Carry forward their accepted scope, acceptance criteria, recorded blocking relationships, and current completion status. Use the specification directly when it has no ticket breakdown. If an indispensable source or relationship is unavailable, report the specific gap and pause dependent work.

When the change is simple and its interface is evident, align on the goal. For larger work or a consequential interface change, also align on the interfaces that callers or implementers will rely on. Settle which APIs to add or change, which key classes or modules are needed and what they own, and any file boundaries that form part of a contract or coordinate work. Leave algorithms, private helpers, and ordinary file layout to the implementer.

Check that the approach serves the goal. Identify what it must preserve, what could go wrong, and how to verify the result. Keep routine alignment internal and proceed on settled decisions and existing authorization. Ask the user to resolve an open material interface choice or other decision they own before editing or dispatching the dependent work.

## Choose how to implement

Use the lightest mode that fits the scope, dependencies, and consequences.

| Mode | When it fits | Parent's work |
| --- | --- | --- |
| Simple | A localized, low-consequence change with clear behavior and a direct check. | Implement it and check the result. |
| Ordinary | A bounded change whose consequences or regression risk warrant independent review. | Implement and verify it, then obtain review from a fresh independent subagent. |
| Complex | Coordinated work items, consequential dependencies, or integration risk require active supervision. | Decompose and delegate implementation, supervise and review the changes, verify the integrated result, then obtain review from a fresh independent subagent. |

Follow the project's required checks and any agreed test-first approach. Use applicable project guidance and match role-specific expertise to the assignment. For a defect, establish the cause before fixing it when the cause could change the safe fix or its verification. Apply the user's explicit compatibility and migration decisions for affected contracts, such as APIs or schemas, and preserve behavior the agreed change leaves in force. If a material compatibility decision is still open, pause dependent work and use the escalation below.

## Coordinate complex work

Start with the accepted breakdown when one exists. Give each implementer the work item's boundaries, acceptance criteria, agreed interfaces, relevant decisions, authoritative sources, writable scope, and required checks. Dispatch unfinished items as their blocking prerequisites are satisfied, using native tracker dependencies where recorded. Run ready items concurrently when their changes and side effects can be isolated safely. Review each returned change against its assignment and evidence before integrating it. Recheck readiness as work is integrated. Verify that the integrated result delivers the agreed outcome and honors the shared interfaces.

When the host supports model choice, select a suitable implementation model, normally one available tier below the parent. Start with a peer when the assignment requires comparable capability or the lower tier is unsuitable. Adjust the choice when evidence from the work shows a mismatch.

## Handle setbacks and changes to the agreement

Adjust private implementation details and recover from ordinary setbacks within the agreed goal, interfaces, and permissions. After a failed attempt, retry only when new evidence or a reasoned change in approach supports it. If a command times out or a worker's status is uncertain, inspect the original operation and its output. Use its confirmed final status and result as completion evidence. Before retrying, confirm it ended and repetition is safe.

If a blocked worker lacks context the parent already has, give the missing source or decision to the same worker. If evidence shows the assignment exceeds the model's capability, narrow or split the assignment while preserving the agreed scope, or reassign it to a suitable, more capable model when available and authorized. Preserve the worker's changes and evidence during recovery, and apply the retry checks above before repeating work.

If no safe path remains within the agreement, or implementation reveals a need to revise the agreed goal or interfaces, pause affected edits, dispatch, and integration. Adding an unplanned key class that changes the agreed division of responsibilities is an interface change. A worker reports to the parent, who also pauses dependent workers. Continue only authorized work whose goal, inputs, and interfaces demonstrably still hold.

The parent gives the user the specific obstacle or proposed change, evidence, consequences, feasible options and trade-offs, a recommendation, and the conditions for resuming. Ask how to proceed and wait for explicit direction. Update affected agreements, worker briefs, and verification plans as needed, then recheck readiness and permission before resuming.

## Review and hand off

Verify the actual final result after integration or recovery. Exercise changed and retained behavior across the affected contracts, including applicable compatibility or migration paths. For a defect, check the original failing case.

For ordinary and complex work, start the independent reviewer with fresh context. Supply the actual diff, accepted request or specification, applicable work-item criteria, agreed interfaces, relevant decisions, and check results. Have the reviewer assess the implementation and its evidence against the requested behavior and interface agreements, including interactions across the integrated changes. Resolve blocking findings, rerun affected checks, and obtain review of the corrected final state.

Use the host's supported delegation and review capabilities. Treat an unavailable required role or check as a blocker when it cannot be recovered in scope. Completion requires the requested outcome, applicable checks, and the review required by the chosen mode. Deliver through the agreed route and report the verified result, assumptions that matter, and any remaining gaps.
