# Delegating work

The governing workflow owns the roles, results, permissions, and acceptance criteria. Use this reference to decide who does the work within those bounds and to manage its handoff.

## Choose who does the work

First decide whether the whole request needs coordination. When distinct groups of work require case-specific judgment and someone must direct, verify, and combine their results, a capable parent coordinates and workers execute, even if individual items are quick or a tool can batch them. If the main model cannot coordinate, ask the user to switch to a capable main model when one is available, or report the missing capability and pause the affected work when none is available. Where delegation is supported and permitted, assign groups as their prerequisites are met without waiting for a separate user prompt.

A batch governed by one fixed procedure can stay one assignment. Keep a sequence with one executor when each decision depends on the previous finding. For ordinary work that needs no coordinator, judge the role and capability by the hardest decision the executor must make. Execute directly when the parent fits. When another role or capability tier fits better, including when the parent is overqualified, assign the whole task to one matched worker even if the parent must wait. For a short task where a handoff would clearly be disproportionate, a capable parent acts directly. If the parent lacks the necessary capability, use one capable worker even for a short task.

Before each handoff, check that the main model can fulfill its own role. Match the executor to its hardest independent judgment and the host’s model-to-role assignments, including the Author who writes or revises a Rule or Skill. A parent may retain diagnosis and delegate evidence gathering to a lighter worker. Honor user authorization, Rule precedence, explicit model and reasoning instructions, host settings, and role independence. Where the choice is open, start with the recommended effort for that model. Lower it for settled steps with easily checked results and raise it for cross-component planning or competing explanations, within supported levels.

If delegation is unavailable or prohibited, or the preferred executor or setting is unavailable, use a permitted alternative that meets the role, capability, and independence requirements. The parent may do the work directly when it meets those requirements and the coordination arrangement allows it. If no permitted option fits, report the limitation and pause the affected work. If a worker cannot use a required model, it reports the restriction to its parent before pausing.

## Hand off the assignment

When one worker takes over the whole task, prefer full conversation history if the role may see it and the host can supply it with the matched executor and settings. Otherwise keep the matched executor when the host can start it in a fresh context, and give it one brief covering the goal, settled decisions, authoritative paths or evidence, and acceptance checks it may see. For a split task, give each worker only the materials it needs. For any handoff, if the host cannot provide the context the role requires within its authorized scope, use another authorized route that meets the role’s requirements or report the limitation and pause that assignment.

Independent review and evaluation, including non-blind evaluation, start with fresh context and only the materials the role may see. A reviewer may need acceptance criteria, the actual changes, and verification evidence. Withhold expected answers and authoring or review deliberations from a blind test worker.

The parent owns delivery. Before handing work off, settle consequential interfaces and handoffs that others depend on. Give each worker an outcome suited to its expertise, the authoritative inputs, permitted actions, dependencies, shared interfaces, and required checks. When a Skill can anticipate a recurring role, define those responsibilities in the Skill and reuse them at dispatch. Each worker chooses its internal approach, follows the inherited workflow, and returns its result, evidence, and any blockers.

Dispatch assignments as their prerequisites are met. Run them concurrently only when the host supports it, each assignment is authorized, and their effects can be isolated. Check the returned evidence before accepting a result, integrating changes, or starting work that depends on it.

## Wait for results and recover

For synchronous assignments, use the result returned by the host. For asynchronous work, act on completions, blockers, or requests for a decision as they become available. Continue useful work while results are pending. If the host does not deliver updates automatically or cannot wait for those updates, use its available result or status mechanism.

For asynchronous work with automatic updates and a way to wait for them, use one ten-minute silence window across all outstanding workers. Start it from the latest assignment sent, update received from any worker, or proactive status check. Once ten minutes pass, make at most one inquiry across the group, only if the host supports inquiries and the status would affect the next decision. An inquiry starts a new window for the group. Otherwise continue waiting for updates.

When idle within an open silence window, wait for the remaining time within the host’s limits and progress-reporting requirements. If a shorter wait expires, continue under the same clock. A timeout alone gives no reason to query, interrupt, or infer failure. Base intervention on actual updates or status evidence.

If a worker stalls, inspect the evidence available from its original assignment and preserve partial results. If follow-up is supported, give missing context to the same worker. Narrow or split overly broad work into verifiable parts. Before repeating or reassigning work, confirm the original run has ended and repetition is safe. If its state cannot be established, report that uncertainty and pause dependent work.

If either the parent or the worker recognizes that a required judgment exceeds the worker's capability, stop work on that judgment promptly. Hand the open question, evidence, and current state to a capable parent if the workflow permits the parent to decide. If the host offers a suitable model or reasoning setting and changing it is permitted, the assigned role can resume from that state with the needed capability. Preserve any required independence. If neither route is available, report the blocker. A failed attempt or elapsed time alone is insufficient evidence of a capability gap.
