# Codex Harness Adaptation

## Choose a model and reasoning effort for delegated work

The active task or Skill owns delegation, required results, and completion criteria. Follow user authorization and Rule precedence. Honor explicit model and reasoning instructions and the settings Codex applies to the assignment. Any override must satisfy the active spawn tool's conditions.

When the choice is open, use the Agent's described responsibilities and deliverables together with the actual assignment to select an available model. The table lists SmartKit's Codex preferences in descending capability order. Inherit the parent's model when the child needs the full parent conversation, the host does not permit an override, or the preferred model is unavailable.

| Model | Capability tier | Starting reasoning effort | Best fit |
| --- | --- | --- | --- |
| `gpt-6.2-astra` | Highest capability | `high` | Complex design decisions and diagnosis across systems. |
| `gpt-6.2-sol` | General-purpose | `high` | Default for everyday coding, writing, and combining sources. |
| `gpt-6.1-terra` | Efficient general-purpose | `medium` | Visual interpretation, computer use, drafting, and simple edits with a clear check. |
| `gpt-6-luna` | Lightweight | `low` | Focused, repeatable work such as running known checks and summarizing results. |

Adjust from the selected model's starting effort within the levels the spawn tool supports for that model. Lower effort when the steps are settled and the result is easy to check. Raise it when the assignment calls for planning across components or weighing competing explanations.

## Wait for delegated results

Apply this section only when `wait_agent` provides event-driven updates to the parent's mailbox.

Rely on child notifications for progress. Act on a completion, blocker, or request for a decision as soon as it arrives. Continue useful parent work while results are outstanding.

Use one ten-minute silence clock for all outstanding children. Measure from the most recent dispatch of work to any child, notification from any child, or proactive status check. After ten minutes of silence, if status would affect the next decision, make at most one inquiry across the group. That inquiry starts a new ten-minute window for every child. Otherwise, continue working or waiting for notifications.

When idle, use `wait_agent` as an event wait. While the silence window is open, wait for its remaining time, subject to the host's timeout bounds and progress-reporting requirements. If a shorter wait expires first, resume event waiting under the same clock. A wait timeout leaves the clock unchanged and gives no independent reason to ask for status, interrupt a child, or infer a failure. Base intervention on actual messages or status evidence.
