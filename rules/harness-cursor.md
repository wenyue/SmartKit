# Cursor Harness Adaptation

## Model capabilities and reasoning effort

Among the GPT tiers listed below, Astra is the SmartKit Author model for writing or revising Rules and Skills, Astra and Sol support complex coordination, and Sol is the default for routine execution, including everyday implementation and testing. This mapping also describes the role fit of a model already selected for the session. Explicit user requirements and host restrictions govern which models may be used. The table gives starting reasoning effort by role. Supported effort levels depend on the model and host.

| Model | Capability tier | Starting reasoning effort | Best fit |
| --- | --- | --- | --- |
| `gpt-6.2-astra` | Highest capability | `high` | Complex coordination and Rule or Skill authorship. |
| `gpt-6.2-sol` | General-purpose | `high` | Can coordinate complex work. Default executor for everyday coding, writing, and combining sources. |
| `gpt-6.1-terra` | Efficient general-purpose | `medium` | Visual interpretation, computer use, drafting, and simple edits with a clear check. |
| `gpt-6-luna` | Lightweight | `low` | Focused, repeatable work such as running known checks and summarizing results. |

Before dispatching a subagent, select the model for its role. If the launch mode accepts a `model` argument, you must pass the selected model explicitly.

When the client selects the model through a custom agent profile, use a profile whose `model` field specifies the selected model. Cursor may expose reasoning effort through model variants.
