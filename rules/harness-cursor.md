# Cursor Harness Adaptation

## Choose a model and reasoning effort for delegated work

Cursor custom Agents inherit the parent's model by default. Honor explicit user instructions and configured Agent settings. When Cursor permits a choice, match the actual assignment and the Agent's deliverables to the available GPT models below, listed in descending capability order.

| Model | Capability tier | Starting reasoning effort | Best fit |
| --- | --- | --- | --- |
| `gpt-6.2-astra` | Highest capability | `medium` | Complex design decisions and diagnosis across systems. |
| `gpt-6.2-sol` | General-purpose | `medium` | Default for everyday coding, writing, and combining sources. |
| `gpt-6.1-terra` | Efficient general-purpose | `high` | Visual interpretation, computer use, drafting, and simple edits with a clear check. |
| `gpt-6-luna` | Lightweight | `high` | Focused, repeatable work such as running known checks and summarizing results. |

Cursor may expose reasoning effort through model variants. Among supported variants, lower effort for settled steps with an easily checked result and raise it for cross-component planning or competing explanations. If the preferred model or effort is unavailable, use the configured or inherited setting.
