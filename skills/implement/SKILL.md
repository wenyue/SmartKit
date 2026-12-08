---
name: implement
description: Carry out an authorized task when no more specific workflow or operating procedure governs it. Tasks include read-only checks, operations on existing systems, and changes to deliverables.
---

# Implement

Use this Skill when the user wants work carried out. “Which release is running?” calls for inspecting the target. “How can I check?” calls for an explanation and any lookup needed to give it. If a requested outcome has a dedicated workflow, follow it even when the user names Implement. For a mixed request, apply the appropriate workflow and existing authorization to each outcome.

## Establish the outcome

Start with the latest agreement and any referenced specification or tickets. For a full specification, look for an accepted breakdown, including linked child issues if the project uses a tracker. Carry forward completion status, dependencies, and acceptance criteria. If there is no breakdown, work from the specification itself.

Before making or assigning a change, compare the plan with the agreed requirements to identify any observable behavior or acceptance condition you have assumed on the user's behalf. Identify compatibility and migration commitments at this point and follow any agreed test-first approach. For a defect, establish its cause before choosing a fix when the cause could affect what is safe to change or how to verify it.

## Choose who does the work

First decide whether the whole request needs coordination. When distinct groups of work require case-specific judgment and someone must direct, verify, and combine their results, a capable parent coordinates and workers execute, even if individual items are quick or a tool can batch them. If the main model cannot serve as coordinator, ask the user to switch to a capable main model before proceeding. Where delegation is permitted, assign groups as their prerequisites are met without waiting for a separate user prompt.

A batch governed by one fixed procedure can stay one assignment. Keep a sequence with one executor when each decision depends on the previous finding. For ordinary work that needs no coordinator, judge the role and capability by the hardest decision the executor must make. Execute directly when the parent fits. When another role or capability tier fits better, including when the parent is overqualified, assign the whole task to one matched worker even if the parent must wait. For a short task where a handoff would clearly be disproportionate, a capable parent acts directly. If the parent lacks the necessary capability, use one capable worker even for a short task.

Choose the worker for the role and capability first. Prefer full context when the host supports it with that model and the role permits it. When fresh context is needed, include settled decisions, relevant paths or evidence, and required checks in the assignment. If the preferred worker is unavailable or delegation is prohibited, a capable, authorized parent can execute directly when coordination and role independence requirements allow it. Otherwise use another permitted executor who meets the requirements, or report the constraint and pause the affected work.

## Execute and coordinate

If a tool or worker could default to a different target, explicitly select the requested target where the work runs before inspecting it or taking action. For example, set the working directory on the command that performs the inspection. Before relying on the result, confirm from the actual invocation or returned evidence that the work ran against the requested target.

The parent owns delivery. Before handing work off, settle consequential interfaces and handoffs that others depend on. Give each worker an outcome suited to its expertise, the authoritative inputs, permitted actions, dependencies, shared interfaces, and required checks. Each worker chooses its internal approach, follows the inherited workflow, and returns its result, evidence, and any blockers.

Dispatch assignments as their prerequisites are met. Run them concurrently only when each is authorized and their effects can be isolated. Check the returned evidence before accepting a result, integrating changes, or starting work that depends on it.

If a worker stalls, inspect its original run and preserve partial results. Give missing context to the same worker. Narrow an overly broad assignment or split it into independently verifiable parts. Before repeating or reassigning work, confirm that the original run has stopped and that repeating the work is safe.

If an indispensable input, role, or check cannot be recovered within scope, pause the affected work and any dependent workers. Do the same if proceeding would change the agreed goal, deliverables, interfaces, or permissions. Explain the blocker and recommend a way forward. Obtain the user's decision before changing an agreement, update affected assignments, and continue work whose prerequisites and authorization still hold.

## Verify and deliver

Verify each requested outcome against its acceptance criteria using evidence from the actual target. If you delegated any work, verify the result as a whole, including how the delegated work fits with your own. Exercise applicable compatibility and migration paths for changes, and recheck the original failing case for a defect.

For an operation alone, verification completes the work. When the task creates, revises, or removes a deliverable, assess the need for independent review. Seek independent judgment when omissions, regressions, or integration problems pose a material risk. Direct verification suffices when it covers the material risks. Follow any explicit review requirement from the user, project, or governing workflow.

When review is needed, start the reviewer with fresh context. Supply the actual changes, accepted requirements, shared agreements, and verification evidence. Resolve blocking findings, rerun affected checks, and have the corrected final state reviewed.

Deliver through the agreed route with the result, supporting evidence, and material assumptions. Identify any unresolved blocker and the part of the outcome it prevents you from verifying.
