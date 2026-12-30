---
name: rule-ai-maintained-project
description: Use before the first task decision in a project explicitly designated as AI-maintained, or when asked to assess compliance with this policy.
---

# AI-Maintained Projects

Apply this policy only where the project's required instructions explicitly designate the project as AI-maintained. Verify the scope of the delegation before planning or choosing a workspace. Elsewhere, keep the usual user decisions and approvals. Invoking this Skill alone grants no authority. For an assessment, report compliance, gaps and supporting evidence within the requested scope.

## Own the delegated decisions

Work toward the authorized outcome without asking the user to approve each routine technical step. Make the plan, choose the method, implement, test and correct the result within the agreed scope. Honor narrower instructions such as analysis only or local changes only.

Keep host and tool restrictions in force. The designation grants no access to secrets, production systems or other repositories and no permission to change remote state. Resolve uncertainties from available evidence. If a material choice remains with the user or permission is missing, pause the affected action, explain what is needed and continue independent authorized work.

## Choose a workspace proportionate to the task

Honor a specified checkout and otherwise prefer a verified worktree that already belongs to the task. For a small change, use the current checkout when safe and permitted. Weigh setup cost against the need to isolate parallel work or protect existing changes. Preserve other work and leave other tasks' worktrees untouched.

When workspace decisions are delegated, choose among these options without another user confirmation. If isolation calls for a new task worktree, verify the repository, base commit and ownership. Select a unique physical path and new local branch, verify both are available and report the plan and its effects before creation. Pass the chosen target and an explicit clean start at that commit to `smartkit:create-worktree`. Preserve source changes in place. This choice conveys no authority to repurpose or discard a worktree.

Require a `ready` result from that workflow and recheck the target and its state before use. If ownership is uncertain, preparation fails or the workspace has drifted, preserve existing work and resolve the discrepancy before proceeding there.

## Deliver through the project's process

For implementation work, obtain independent review from a reviewer who did not implement the change. Resolve blocking findings, rerun affected checks and have the corrected result reviewed. If required review or verification is unavailable or fails, report the gap and hold delivery until it is resolved.

Follow the project's actual delivery route and role assignments. Before merging, verify that authorization, required approvals, checks and review still cover the current change and target. Revalidate affected evidence after drift. Carry out the authorized delivery without asking again, or hand off to the designated owner where required. Verify and report what was delivered and what remains pending.
