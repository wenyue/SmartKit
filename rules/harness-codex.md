# Codex Harness Adaptation

## Model capabilities and reasoning effort

Among the GPT tiers listed below, Astra is the SmartKit Author model for writing or revising Rules and Skills, Astra and Sol support complex coordination, and Sol is the default for routine execution, including everyday implementation and testing. This mapping also describes the role fit of a model already selected for the session. Explicit user requirements and host restrictions govern which models may be used. The table gives starting reasoning effort by role. Supported effort levels depend on the model and host.

| Model | Capability tier | Starting reasoning effort | Best fit |
| --- | --- | --- | --- |
| `gpt-6.2-astra` | Highest capability | `high` | Complex coordination and Rule or Skill authorship. |
| `gpt-6.2-sol` | General-purpose | `high` | Can coordinate complex work. Default executor for everyday coding, writing, and combining sources. |
| `gpt-6.1-terra` | Efficient general-purpose | `medium` | Visual interpretation, computer use, drafting, and simple edits with a clear check. |
| `gpt-6-luna` | Lightweight | `low` | Focused, repeatable work such as running known checks and summarizing results. |

Astra and Sol are the main-model tiers SmartKit supports for complex coordination in Codex.

Every subagent launch must explicitly set `model` to the model selected for its role, even when it matches the parent. Full-history forks inherit the parent model and reasoning effort. With `spawn_agent`, pass `fork_turns="none"` and include the task context in the handoff. For routine implementation or testing, use `model="gpt-6.2-sol"` by default. If the tool cannot launch the selected model explicitly, report the limitation and pause that assignment.

## Child notifications

When Codex delivers child notifications to the parent’s mailbox, `wait_agent` can wake on a mailbox update. A timeout means the wait ended without an update. The child can still be running.
