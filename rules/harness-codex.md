# Codex Harness Adaptation

In Codex, the active task or Skill owns delegation, required results, and completion criteria. User authorization and Rule precedence govern both model selection and waiting. Apply the waiting and timeout guidance below only when `wait_agent` provides event-driven mailbox updates.

## Choose a model and reasoning effort for delegated work

Honor explicit model and reasoning instructions and the settings Codex applies to the assignment. Any override must satisfy the active spawn tool's conditions. When the choice is open, match the Agent's described responsibilities and deliverables to the work in this assignment. Inherit the parent's model when the child needs the full parent conversation, the host does not permit an override, or the preferred model is unavailable.

| Model | Capability tier | Starting reasoning effort | Best fit |
| --- | --- | --- | --- |
| `gpt-6.2-sol` | General-purpose | Codex-selected | Default for everyday coding, writing, and combining sources. |
| `gpt-6.2-astra` | Highest capability | Codex-selected | Complex design decisions and diagnosis across systems. |
| `gpt-6.1-terra` | Efficient general-purpose | `low` | Visual interpretation, computer use, drafting, and simple edits with a clear check. |
| `gpt-6-luna` | Lightweight | `high` | Focused, repeatable work such as running known checks and summarizing results. |

Adjust from the selected model's starting effort within the levels it supports. Lower effort when the steps are settled and the result is easy to check. Raise it when the assignment calls for planning across components or weighing competing explanations.

## Work while useful work remains; wait when idle

Continue useful parent work while it is available. When genuinely idle with child results outstanding, use `wait_agent` as an event wait. Mailbox activity can wake it early, so a longer bound need not delay receiving a result.

Choose a bound supported by the current tool and compatible with applicable waiting limits and progress-reporting requirements. Within those limits, prefer a duration that avoids busy polling. A timeout alone is no reason to shorten the next wait.

## Judge the child from evidence

A mailbox wait timeout establishes only that no mailbox update arrived during the interval. It does not establish child failure or blockage and does not justify interruption. Base intervention on actual child messages or status evidence.
