# Copilot Harness Adaptation

## Choose a model and reasoning effort for delegated work

Honor explicit user instructions and the model and reasoning settings Copilot applies to the Agent. When the active CLI or IDE permits a choice, match the actual assignment and the Agent's deliverables to the GPT models available in that session. The table lists them in descending capability order.

| Model | Capability tier | Starting reasoning effort | Best fit |
| --- | --- | --- | --- |
| `gpt-6.2-astra` | Highest capability | `medium` | Complex design decisions and diagnosis across systems. |
| `gpt-6.2-sol` | General-purpose | `medium` | Default for everyday coding, writing, and combining sources. |
| `gpt-6.1-terra` | Efficient general-purpose | `high` | Visual interpretation, computer use, drafting, and simple edits with a clear check. |
| `gpt-6-luna` | Lightweight | `high` | Focused, repeatable work such as running known checks and summarizing results. |

Choose an effort the active session supports. Lower it for settled steps with an easily checked result and raise it for cross-component planning or competing explanations. If a preference is unavailable, use the configured or inherited setting. If a required model cannot run, report the restriction to the parent.
