---
name: implement
description: Carry out an authorized task when no more specific workflow or operating procedure governs it, including operations on existing systems and changes to deliverables.
---

# Implement

Use this Skill when the user asks you to carry out work. A request to check which release is running calls for execution. A question about how to check it calls for an explanation, including any lookup needed to answer. Follow a dedicated workflow for the outcome it governs, even when the user names Implement. For a mixed request, apply the appropriate route and existing authorization to each part.

Start from the latest agreed outcome and any referenced specification or tickets. For a full specification, look for its accepted breakdown, including linked child issues where the project uses a tracker. Carry forward completion status, dependencies, and acceptance criteria. Work from the specification itself if no breakdown exists. Before executing or delegating the work, check that you and the user share the understanding this task requires.

Before making or assigning a change, identify the compatibility and migration commitments it must preserve and apply any agreed test-first approach. For a defect, establish the cause before choosing a fix if it could affect what is safe to change or how to verify it.

For a quick, straightforward task, carry it out yourself, check the outcome, and report the result. For example, to identify a running release, inspect the live version on the requested target. If the task also changes a deliverable, decide whether the change needs independent review.

## Decide who should do the work

The parent owns the outcome through delivery. A subagent receiving a bounded assignment carries it out under the inherited workflow and returns its result, evidence, and blockers to the parent.

When a bounded assignment takes sustained work, identify the hardest judgment it requires. If a subagent can use a lighter model than the parent's and reliably make that judgment, delegate the assignment to it, even when the parent must wait. Keep dependent steps with the same agent when each decision rests on what the previous step reveals.

Delegate distinct results with clear acceptance criteria when the benefit of separate expertise or concurrent work justifies the handoffs. For example, one worker per environment can trace each running release to its deployment record, leaving the parent to reconcile discrepancies. A single command that checks them all may already settle the question.

Settle any consequential interfaces or handoffs others depend on and leave internal choices with the implementer.

## Coordinate delegated work

Give each worker its outcome, authoritative inputs, permitted actions, shared interfaces, dependencies, and required checks. Match expertise to the assignment.

Dispatch work as prerequisites are met. Run assignments concurrently only when each is authorized and their effects can be isolated. Check returned evidence before accepting a result, integrating changes, or releasing work that depends on it.

If a worker stalls, inspect its original run and preserve partial results. Supply missing context to the same worker. If the assignment is too broad, narrow it or split it into independently verifiable parts. Before repeating or reassigning work, establish that the original run has stopped and repetition is safe.

Pause affected actions and dependent workers if an indispensable input, role, or check cannot be recovered within scope, or the work requires a change to the agreed goal, deliverables, interfaces, or permissions. The parent explains the blocker and recommends a way forward. Obtain the user's decision before changing an agreement, update affected assignments, and continue work whose prerequisites and authorization still hold.

## Verify the outcome and review changes

Verify every requested outcome against its acceptance criteria, including the combined result of delegated work. Use evidence from the actual target. For changes, exercise applicable compatibility and migration paths. For a defect, recheck the original failing case.

Consider independent review when the task creates, revises, or removes a deliverable. Seek independent judgment when there is meaningful risk of omissions, regressions, or integration problems. Direct verification suffices when it covers the material risks. For example, when asked to run a check and update an inventory with its findings, verify the check on each target and assess the inventory change for review. An operation alone finishes with verification. Honor any explicit review requirement from the user, project, or governing workflow.

Start the independent reviewer with fresh context. Give them the actual changes, accepted requirements, shared agreements, and check evidence. Resolve blocking findings, rerun affected checks, and have the corrected final state reviewed. Deliver the verified result through the agreed route with its evidence and material assumptions. Report any unresolved blocker and the part of the outcome it prevents you from verifying.
