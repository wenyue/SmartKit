# Codex Harness Adaptation

## Choose a model and reasoning effort for delegated work

The active task or Skill owns delegation, required results, and completion criteria. Follow user authorization and Rule precedence. Honor explicit model and reasoning instructions and the settings Codex applies to the assignment. Any override must satisfy the active spawn tool's conditions.

When the choice is open, use the [GPT model preferences](references/delegated-gpt-models.md) to match the Agent's described responsibilities and deliverables to the actual assignment. Select among the models and reasoning efforts available to the spawn tool. Inherit the parent's model when the child needs the full parent conversation, the host does not permit an override, or the preferred model is unavailable.

## Wait for delegated results

Apply the following waiting and timeout guidance when `wait_agent` provides event-driven mailbox updates.

Continue useful parent work while it is available. When genuinely idle with child results outstanding, use `wait_agent` as an event wait. Mailbox activity can wake it early, so a longer bound need not delay receiving a result.

Choose a bound supported by the current tool and compatible with applicable waiting limits and progress-reporting requirements. Within those limits, prefer a duration that avoids busy polling. A timeout alone is no reason to shorten the next wait.

### Interpret mailbox timeouts

A mailbox wait timeout establishes only that no mailbox update arrived during the interval. It does not establish child failure or blockage and does not justify interruption. Base intervention on actual child messages or status evidence.
