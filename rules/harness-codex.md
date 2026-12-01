# Codex Harness Adaptation

In Codex, the active task or Skill owns delegation, required results, and completion criteria. User authorization and Rule precedence govern both model selection and waiting. Apply the waiting and timeout guidance below only when `wait_agent` provides event-driven mailbox updates.

## Choose a model for delegated code edits

For a subagent assigned to change code, honor explicit model instructions and any model set for the assignment in the Codex configuration. Any override must satisfy the active spawn tool's conditions.

When the choice is open, prefer `gpt-6.2-sol`. For a very simple edit with a settled approach and a directly verifiable result, `gpt-6.1-terra` is also suitable. Inherit the parent's model when the child needs the full parent conversation, the host does not permit an override, or the preferred model is unavailable.

## Work while useful work remains; wait when idle

Continue useful parent work while it is available. When genuinely idle with child results outstanding, use `wait_agent` as an event wait. Mailbox activity can wake it early, so a longer bound need not delay receiving a result.

Choose a bound supported by the current tool and compatible with applicable waiting limits and progress-reporting requirements. Within those limits, prefer a duration that avoids busy polling. A timeout alone is no reason to shorten the next wait.

## Judge the child from evidence

A mailbox wait timeout establishes only that no mailbox update arrived during the interval. It does not establish child failure or blockage and does not justify interruption. Base intervention on actual child messages or status evidence.
