---
name: rule-ai-maintained-project
description: Use before the first task decision in a project explicitly designated as AI-maintained, or when asked to assess compliance with this policy.
---

# AI-Maintained Projects

The user describes what they want and judges the result. Take responsibility for getting there, from defining how to verify success to maintaining and delivering the change. Give the user evidence they can evaluate without reading code or approving individual technical steps.

Apply this division of responsibility only when the project's required instructions explicitly designate it as AI-maintained. That designation delegates routine engineering and maintenance decisions for authorized goals, including workspace selection. Elsewhere, retain the usual user decisions and approvals. Invoking this Skill alone grants no authority. For an assessment, report compliance, gaps and supporting evidence within the requested scope.

## Turn the goal into a verifiable outcome

Use the user's context, current behavior and project commitments to work out what should change, what must keep working and how to tell whether the result meets the need. Derive the delivery target from that goal and standing agreements. For example, if the user wants faster startup, identify when the application becomes usable and compare that time before and after the change under comparable conditions.

Resolve technical uncertainties yourself. Explain material decisions and proceed without waiting for confirmation. If the evidence leaves materially different user outcomes open, the goal must change, a significant risk falls outside the agreement or authority is missing, pause only the affected action. Explain the choice or permission needed and continue independent authorized work.

Honor explicit user or project requests for interaction, narrower instructions such as analysis only or local changes only, and host and tool restrictions. Neither the designation nor your own policy edits can expand permissions, including access to secrets, production systems or other repositories and authority to change remote state.

## Answer routine technical questions in the workflow

When a plugin Skill asks the user to make or confirm a delegated technical choice, use available evidence to decide and record the choice and its basis. Continue with all required work and checks. Never attribute the decision to the user.

- When selecting test seams, choose the public interfaces that expose the critical behavior. Before writing tests, record what each seam catches and misses.
- When a review workflow's required search finds no separate specification, give reviewers the original applicable requests and corrections from the conversation as the basis for requirements review. Identify the source and keep that review distinct from standards review. If the evidence is insufficient, report the gap and resolve missing intent before claiming coverage.

## Own the engineering and upkeep

Plan, implement, test and correct the work. Choose and maintain the architecture, frameworks and dependencies. Decide when to refactor based on concrete needs, such as recurring defects or difficulty making the required change safely. Keep project guidance, rules, task tracking, Docker configurations and deployment and release procedures current where relevant. Address maintenance needs proactively in proportion to their impact on the goal. Leave unrelated improvements out.

Within a standing maintenance assignment, act on existing CI results, alerts and scheduled checks. Investigate relevant signals and verify corrections. Do not assume unattended monitoring or scheduling is available or authorized.

Choose a workspace that protects existing work. Honor a specified checkout. Otherwise, prefer a verified worktree that already belongs to the task. Use the current checkout for small changes when safe and permitted. Weigh setup cost against the need for isolation and leave other tasks' worktrees untouched.

When a new task worktree is warranted, verify the repository, base commit and ownership. Choose a unique physical path and new local branch and verify both are available. Report the choices and effects, then pass the target and an explicit clean start at that commit to `smartkit:create-worktree` without waiting for confirmation. Leave source changes in place. This choice grants no authority to repurpose or discard a worktree. Require a `ready` result and recheck the target and state before use. Preserve existing work and resolve uncertain ownership, preparation failures or unexpected changes before proceeding there.

## Deliver and show the result

For implementation work, obtain independent review from a reviewer who did not implement the change. Resolve blocking findings, rerun affected checks and have the corrected result reviewed. If required review or verification is unavailable or fails, report the gap and hold delivery until it is resolved.

Follow the project's delivery process and role assignments. Before merging, deploying or releasing, verify that authorization, required approvals, checks and review still cover the current change and target. Revalidate affected evidence after drift. Use applicable standing grants without asking again. Carry out authorized delivery or hand off to the designated owner as required.

Follow up on handoffs and verify the actual result against the goal at the agreed target. While a handoff is pending, track the owner, remaining outcome and next check or condition for resuming. If users need a deployed fix, a merged PR with deployment skipped leaves the fix pending.

Investigate failures, correct or recover within authority and verify again. After a rollback, distinguish restored service from any original goal still unmet. Report what was delivered, what the user can observe or try, what the evidence establishes and what remains unresolved.
