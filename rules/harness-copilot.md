# Copilot Harness Adaptation

## Match the model and reasoning effort to the role

Honor explicit user instructions and the model and reasoning settings Copilot applies to the Agent in the active CLI or IDE.

When complex work needs coordination, check that the main model can direct workers, verify their results, and integrate them. Among the GPT models below, use Astra or Sol to coordinate. If the main model cannot coordinate the work, ask the user to switch before proceeding. When model choice is open, assign Astra the Author role that writes or revises a Rule or Skill. Match other workers to the judgments and deliverables they own.

| Model | Capability tier | Starting reasoning effort | Best fit |
| --- | --- | --- | --- |
| `gpt-6.2-astra` | Highest capability | `high` | Complex coordination and Rule or Skill authorship. |
| `gpt-6.2-sol` | General-purpose | `high` | Can coordinate complex work. Default executor for everyday coding, writing, and combining sources. |
| `gpt-6.1-terra` | Efficient general-purpose | `medium` | Visual interpretation, computer use, drafting, and simple edits with a clear check. |
| `gpt-6-luna` | Lightweight | `low` | Focused, repeatable work such as running known checks and summarizing results. |

Choose an effort the active session supports. Lower it for settled steps with an easily checked result and raise it for cross-component planning or competing explanations.

Match role and capability first. Prefer inherited conversation history when the host supports it for that model and the role permits sharing it. For a separate context, brief the worker on the assignment, settled decisions it may see, authoritative sources, and required checks. If the preferred setting is unavailable, use a permitted alternative only when it still meets the role and independence requirements. Otherwise report the limitation and pause the affected work. A delegated Agent whose required model cannot run reports that restriction to its parent before pausing.
