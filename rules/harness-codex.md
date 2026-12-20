# Codex Harness Adaptation

## Model capabilities and reasoning effort

Among the GPT tiers listed below, use Astra 6.3 for coding, multi-agent coordination, and the SmartKit Author role. Astra is the default for routine execution, including everyday implementation and testing. This mapping also describes the role fit of a model already selected for the session. Explicit user requirements and host restrictions govern which models may be used. The table gives starting reasoning effort by role. Supported effort levels depend on the model and host.

| Model | Capability tier | Starting reasoning effort | Best fit |
| --- | --- | --- | --- |
| `gpt-6.3-astra` | Highest capability | `high` | Coding, multi-agent coordination, writing or revising Rules and Skills, and routine tasks such as writing and combining sources. |
| `gpt-6.1-terra` | Efficient general-purpose | `medium` | Visual interpretation, computer use, drafting, and simple edits with a clear check. |
| `gpt-6-luna` | Lightweight | `medium` (SmartKit minimum) | Focused, repeatable work such as running known checks and summarizing results. |

In Codex, SmartKit supports Astra as the main model for multi-agent coordination.

Before dispatching a subagent, select the model for its role. If the launch mode accepts a `model` argument, you must pass the selected model explicitly.

When calling `spawn_agent` with fresh context or overriding the model or reasoning effort, explicitly set `fork_turns="none"` and pass the selected `model`. Use `fork_turns="all"` only when the worker needs the full history and the selected model and reasoning effort both match the parent’s. This mode inherits both settings, so omit `model`.

## Child notifications

When Codex delivers child notifications to the parent’s mailbox, `wait_agent` can wake on a mailbox update. A timeout means the wait ended without an update. The child can still be running.
