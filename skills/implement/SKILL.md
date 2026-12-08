---
name: implement
description: Carry out an authorized task when no more specific workflow or operating procedure governs it. Tasks include read-only checks, operations on existing systems, and changes to deliverables.
---

# Implement

Use this Skill when the user wants work carried out. “Which release is running?” calls for inspecting the target. “How can I check?” calls for an explanation and any lookup needed to give it. If a requested outcome has a dedicated workflow, follow it and apply Implement’s delegation guidance within it, even when the user names Implement. For substantive Rule or Skill revisions, even one line, use the applicable project authoring workflow or, if none applies, `smartkit:write-rules-and-skills`. For a mixed request, apply the appropriate workflow and existing authorization to each outcome.

## Establish the outcome

Start with the latest agreement and any referenced specification or tickets. For a full specification, look for an accepted breakdown, including linked child issues if the project uses a tracker. Carry forward completion status, dependencies, and acceptance criteria. If there is no breakdown, work from the specification itself.

Before making or assigning a change, compare the plan with the agreed requirements to identify any observable behavior or acceptance condition you have assumed on the user's behalf. Identify compatibility and migration commitments at this point and follow any agreed test-first approach. For a defect, establish its cause before choosing a fix when the cause could affect what is safe to change or how to verify it.

## Choose who does the work

On receiving a request, use [Delegating work](references/delegation.md) to determine who should execute it. Act directly when you match the execution role. When another Agent should execute, use the permitted delegation mechanism to assign it the whole task or its share, hand off the context it needs, and verify its returned work. If coordination is required and you cannot serve as coordinator, pause and follow the reference’s model-selection guidance.

## Execute the work

If a tool or worker could default to a different target, explicitly select the requested target where the work runs before inspecting it or taking action. For example, set the working directory on the command that performs the inspection. Before relying on the result, confirm from the actual invocation or returned evidence that the work ran against the requested target.

If an indispensable input, role, or check cannot be recovered within scope, pause the affected work and any dependent workers. Do the same if proceeding would change the agreed goal, deliverables, interfaces, or permissions. Explain the blocker and recommend a way forward. Obtain the user's decision before changing an agreement, update affected assignments, and continue work whose prerequisites and authorization still hold.

## Verify and deliver

Verify each requested outcome against its acceptance criteria using evidence from the actual target. If you delegated any work, verify the result as a whole, including how the delegated work fits with your own. Exercise applicable compatibility and migration paths for changes, and recheck the original failing case for a defect.

For an operation alone, verification completes the work. When the task creates, revises, or removes a deliverable, assess the need for independent review. Seek independent judgment when omissions, regressions, or integration problems pose a material risk. Direct verification suffices when it covers the material risks. Follow any explicit review requirement from the user, project, or governing workflow.

When review is needed, start the reviewer with fresh context. Supply the actual changes, accepted requirements, shared agreements, and verification evidence. Resolve blocking findings, rerun affected checks, and have the corrected final state reviewed.

Deliver through the agreed route with the result, supporting evidence, and material assumptions. Identify any unresolved blocker and the part of the outcome it prevents you from verifying.
