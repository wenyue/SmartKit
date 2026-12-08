# Codex Harness Adaptation

## Match the model and reasoning effort to the role

Follow user authorization, explicit model and reasoning instructions, and the settings the host applies to the assignment.

The active task or Skill defines delegation, required results, and completion criteria. Follow Rule precedence and role independence requirements. Before each delegation, check that the main model fits the role the active workflow assigns it. Any override must satisfy the active spawn tool's conditions.

When complex work needs coordination, check that the main model can direct workers, verify their results, and integrate them. If it cannot, ask the user to switch to a capable main model before proceeding.

Among the GPT models below, use Astra or Sol to coordinate. When model choice is open, assign Astra the Author role that writes or revises a Rule or Skill. Match other workers to the judgments and deliverables they own.

For complex coordination in Codex, ask the user to switch to Astra or Sol if the main model is below those tiers.

| Model | Capability tier | Starting reasoning effort | Best fit |
| --- | --- | --- | --- |
| `gpt-6.2-astra` | Highest capability | `high` | Complex coordination and Rule or Skill authorship. |
| `gpt-6.2-sol` | General-purpose | `high` | Can coordinate complex work. Default executor for everyday coding, writing, and combining sources. |
| `gpt-6.1-terra` | Efficient general-purpose | `medium` | Visual interpretation, computer use, drafting, and simple edits with a clear check. |
| `gpt-6-luna` | Lightweight | `low` | Focused, repeatable work such as running known checks and summarizing results. |

Adjust the starting reasoning effort within the levels the host supports for the selected model. Lower it for settled steps with an easily checked result and raise it for cross-component planning or competing explanations.

Choose the model for the role first. Prefer full conversation history when the host supports it for that model and the role permits sharing it. For a fresh context, give the worker the assignment, settled decisions it may see, authoritative paths or evidence, and required checks.

With full conversation history, the current Codex spawn tool inherits the parent's model and reasoning effort. Start with fresh context to change either setting.

If the preferred setting is unavailable, use a permitted alternative that still meets the assigned role, capability, and independence requirements. If none qualifies, report the limitation and pause the affected work.

## Wait for delegated results

Apply this section only when `wait_agent` provides event-driven updates to the parent's mailbox.

Rely on child notifications for progress. Act on a completion, blocker, or request for a decision as soon as it arrives. Continue useful parent work while results are outstanding.

Use one ten-minute silence clock for all outstanding children. Measure from the most recent dispatch of work to any child, notification from any child, or proactive status check. After ten minutes of silence, if status would affect the next decision, make at most one inquiry across the group. That inquiry starts a new ten-minute window for every child. Otherwise, continue working or waiting for notifications.

When idle, use `wait_agent` as an event wait. While the silence window is open, wait for its remaining time, subject to the host's timeout bounds and progress-reporting requirements. If a shorter wait expires first, resume event waiting under the same clock. A wait timeout leaves the clock unchanged and gives no independent reason to ask for status, interrupt a child, or infer a failure. Base intervention on actual messages or status evidence.
