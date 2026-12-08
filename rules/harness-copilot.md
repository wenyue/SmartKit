# Copilot Harness Adaptation

## Match the model and reasoning effort to the role

Follow user authorization, explicit model and reasoning instructions, and the settings the host applies to the assignment.

Use the model and reasoning settings available to the Agent in the active Copilot CLI or IDE.

When complex work needs coordination, check that the main model can direct workers, verify their results, and integrate them. If it cannot, ask the user to switch to a capable main model before proceeding.

Among the GPT models below, use Astra or Sol to coordinate. When model choice is open, assign Astra the Author role that writes or revises a Rule or Skill. Match other workers to the judgments and deliverables they own.

| Model | Capability tier | Starting reasoning effort | Best fit |
| --- | --- | --- | --- |
| `gpt-6.2-astra` | Highest capability | `high` | Complex coordination and Rule or Skill authorship. |
| `gpt-6.2-sol` | General-purpose | `high` | Can coordinate complex work. Default executor for everyday coding, writing, and combining sources. |
| `gpt-6.1-terra` | Efficient general-purpose | `medium` | Visual interpretation, computer use, drafting, and simple edits with a clear check. |
| `gpt-6-luna` | Lightweight | `low` | Focused, repeatable work such as running known checks and summarizing results. |

Adjust the starting reasoning effort within the levels the host supports for the selected model. Lower it for settled steps with an easily checked result and raise it for cross-component planning or competing explanations.

Choose the model for the role first. Prefer full conversation history when the host supports it for that model and the role permits sharing it. For a fresh context, give the worker the assignment, settled decisions it may see, authoritative paths or evidence, and required checks.

If the preferred setting is unavailable, use a permitted alternative that still meets the assigned role, capability, and independence requirements. If none qualifies, report the limitation and pause the affected work.

If a required model cannot run, a delegated Agent reports the restriction to its parent before pausing.
