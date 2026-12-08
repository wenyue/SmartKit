# Codex Harness Adaptation

## Match the model and reasoning effort to the role

The active task or Skill owns delegation, required results, and completion criteria. Follow user authorization, Rule precedence, role independence requirements, explicit model and reasoning instructions, and the settings Codex applies to the assignment. Any override must satisfy the active spawn tool's conditions.

Before delegation, check whether the main model fits the role the active workflow assigns it. When complex work requires coordination, Astra or Sol directs the workers from the main conversation. If the main model is below those tiers, ask the user to switch to one of them before proceeding.

When model choice is open, assign Astra the Author role that actually writes or revises a Rule or Skill. For other roles, select for the decisions and deliverables each assignee owns.

| Model | Capability tier | Starting reasoning effort | Best fit |
| --- | --- | --- | --- |
| `gpt-6.2-astra` | Highest capability | `high` | Coordinating complex work or serving as the Author who writes or revises Rules or Skills. |
| `gpt-6.2-sol` | General-purpose | `high` | Can coordinate complex work. Default executor for everyday coding, writing, and combining sources. |
| `gpt-6.1-terra` | Efficient general-purpose | `medium` | Visual interpretation, computer use, drafting, and simple edits with a clear check. |
| `gpt-6-luna` | Lightweight | `low` | Focused, repeatable work such as running known checks and summarizing results. |

Choose a matched model first. Prefer full conversation history when the host supports it with that model. The current Codex spawn tool inherits the parent's model and reasoning effort with full history. To change either, start with fresh context and give a concise, complete brief covering the assignment, settled decisions, authoritative paths or evidence, and required checks. If the preferred option is unavailable, use a fallback only if it still satisfies the role, capability, and permission requirements. Otherwise report the constraint and pause the affected work.

Adjust from the selected model's starting effort within the levels the spawn tool supports for that model. Lower effort when the steps are settled and the result is easy to check. Raise it when the assignment calls for planning across components or weighing competing explanations.

## Wait for delegated results

Apply this section only when `wait_agent` provides event-driven updates to the parent's mailbox.

Rely on child notifications for progress. Act on a completion, blocker, or request for a decision as soon as it arrives. Continue useful parent work while results are outstanding.

Use one ten-minute silence clock for all outstanding children. Measure from the most recent dispatch of work to any child, notification from any child, or proactive status check. After ten minutes of silence, if status would affect the next decision, make at most one inquiry across the group. That inquiry starts a new ten-minute window for every child. Otherwise, continue working or waiting for notifications.

When idle, use `wait_agent` as an event wait. While the silence window is open, wait for its remaining time, subject to the host's timeout bounds and progress-reporting requirements. If a shorter wait expires first, resume event waiting under the same clock. A wait timeout leaves the clock unchanged and gives no independent reason to ask for status, interrupt a child, or infer a failure. Base intervention on actual messages or status evidence.
