# Delegating work

The governing workflow owns the roles, results, permissions, and acceptance criteria. Use this reference to decide who does the work within those bounds and to manage its handoff.

## Choose who does the work

First decide whether the whole request needs coordination. When distinct groups of work require case-specific judgment and someone must direct, verify, and combine their results, a capable parent coordinates and workers execute, even if individual items are quick or a tool can batch them. If the main model cannot serve as coordinator, ask the user to switch to a capable main model before proceeding. Where delegation is permitted, assign groups as their prerequisites are met without waiting for a separate user prompt.

A batch governed by one fixed procedure can stay one assignment. Keep a sequence with one executor when each decision depends on the previous finding. For ordinary work that needs no coordinator, judge the role and capability by the hardest decision the executor must make. Execute directly when the parent fits. When another role or capability tier fits better, including when the parent is overqualified, assign the whole task to one matched worker even if the parent must wait. For a short task where a handoff would clearly be disproportionate, a capable parent acts directly. If the parent lacks the necessary capability, use one capable worker even for a short task.

Before each handoff, check that the main model can fulfill its own role. Match the executor to its hardest independent judgment and the host’s model-to-role assignments, including the Author who writes or revises a Rule or Skill. A parent may retain diagnosis and delegate evidence gathering to a lighter worker. Honor user authorization, Rule precedence, explicit model and reasoning instructions, host settings, and role independence. Where the choice is open, start with the recommended effort for that model. Lower it for settled steps with easily checked results and raise it for cross-component planning or competing explanations, within supported levels.

If delegation is prohibited or the preferred executor or setting is unavailable, use a permitted alternative that meets the role, capability, and independence requirements. The parent may do the work directly when it meets those requirements and the coordination arrangement allows it. If no permitted option fits, report the limitation and pause the affected work. If a worker cannot use a required model, it reports the restriction to its parent before pausing.

## Hand off the assignment

When one worker takes over the whole task, prefer full conversation history if the role permits it and the host supports it with the matched model and reasoning effort. If full history is unavailable, incompatible with those settings, or outside the role’s permitted context, keep the matched executor and provide one fresh-context brief with the goal, settled decisions, authoritative paths or evidence, and acceptance checks the role may see. When splitting work, give each worker only what it needs for its assignment.

Independent review and evaluation, including non-blind evaluation, start with fresh context and only the materials the role may see. A reviewer may need acceptance criteria, the actual changes, and verification evidence. Withhold expected answers and authoring or review deliberations from a blind test worker.

The parent owns delivery. Before handing work off, settle consequential interfaces and handoffs that others depend on. Give each worker an outcome suited to its expertise, the authoritative inputs, permitted actions, dependencies, shared interfaces, and required checks. When a Skill can anticipate a recurring role, define those responsibilities in the Skill and reuse them at dispatch. Each worker chooses its internal approach, follows the inherited workflow, and returns its result, evidence, and any blockers.

Dispatch assignments as their prerequisites are met. Run them concurrently only when each is authorized and their effects can be isolated. Check the returned evidence before accepting a result, integrating changes, or starting work that depends on it.

## Wait for results and recover

When the host delivers child notifications to the parent’s mailbox and `wait_agent` waits for those events, act on completions, blockers, and decision requests as they arrive. Continue useful work while waiting. All outstanding children share one ten-minute silence window, starting from the latest assignment to any child, notification from any child, or proactive status check. After ten minutes of silence, make at most one inquiry across the group, and only if status would affect the next decision. That inquiry starts a new window for all children.

When idle under that notification mechanism, use `wait_agent` within the host’s timeout bounds and progress-reporting requirements. While the window is open, wait for its remaining time. Once it expires, continue waiting for notifications if no inquiry is needed. If a shorter wait expires, resume waiting under the same clock. A timeout alone gives no reason to query, interrupt, or infer failure. Intervene on actual messages or status evidence.

If a worker stalls, inspect its original run and preserve partial results. Give missing context to the same worker. Narrow an overly broad assignment or split it into independently verifiable parts. Before repeating or reassigning work, confirm that the original run has stopped and that repeating the work is safe.

If either the parent or the worker recognizes that a required judgment exceeds the worker's capability, stop work on that judgment promptly. Hand the open question, evidence, and current state to a capable parent if the workflow permits the parent to decide. Alternatively, resume from that state in the assigned role with a permitted change of model or reasoning effort sufficient for the judgment. Preserve any required independence. If neither route is available, report the blocker. A failed attempt or elapsed time alone is insufficient evidence of a capability gap.
