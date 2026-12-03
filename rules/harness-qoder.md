# Qoder Harness Adaptation

## Choose a model and reasoning effort for delegated work

Honor the user's explicit choice and Qoder's configured routing. When the active client permits selection, match the actual assignment and the Agent's deliverables to the available models. SmartKit orders these selections from Qoder's CLI catalog by the demands of the recommended tasks. In the IDE, check availability in the [Qoder model selector](https://docs.qoder.com/qoder/model-selector).

| Qoder display name | Capability tier | Starting reasoning effort | Best fit |
| --- | --- | --- | --- |
| `DeepSeek-V4-Pro` | High capability | `high` | Design decisions spanning components and diagnoses with competing explanations. |
| `GLM-5.3` | General-purpose reasoning | `high` | Trace code and screenshots together to explain a behavior or assess a fix. |
| `Qwen3.8-Max` | General-purpose | `medium` | Everyday coding, drafting, and combining source material. |
| `DeepSeek-V4-Flash` | Lightweight | `low` | Run known checks, summarize diagnostics, and make edits with a clear expected result. |

In Qoder CLI, check `/model` or `qoder --list-models` for the current account's model IDs. Use the selected model's supported effort levels in `/model` to adjust the starting point for harder or simpler work. [Qoder model selection](https://docs.qoder.com/cli/model)

CLI subagents accept a model name or alias and an optional `effort`. Omitting `model` inherits the current session's model. Where the client offers no choice or the preference is unavailable, use Qoder's configured routing or defaults. [Qoder subagent settings](https://docs.qoder.com/cli/subagent)
