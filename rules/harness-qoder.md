# Qoder Harness Adaptation

## Model capabilities and reasoning effort

The table lists SmartKit’s preferences from the Qoder CLI catalog in descending order of the capability each task requires. Available models depend on the account, client, and configured routing. [Qoder IDE model selector](https://docs.qoder.com/qoder/model-selector)

| Qoder display name | Capability tier | Starting reasoning effort | Best fit |
| --- | --- | --- | --- |
| `DeepSeek-V4-Pro` | High capability | `high` | Coordinate complex work, write or revise Rules and Skills, make cross-component design decisions, and diagnose problems with competing explanations. |
| `GLM-5.3` | General-purpose reasoning | `high` | Trace code and screenshots together to explain a behavior or assess a fix. |
| `Qwen3.8-Max` | General-purpose | `medium` | Everyday coding, drafting, and combining source material. |
| `DeepSeek-V4-Flash` | Lightweight | `low` | Run known checks, summarize diagnostics, and make edits with a clear expected result. |

In Qoder CLI, `/model` and `qoder --list-models` show the current account’s model IDs. `/model` also lists the selected model’s supported effort levels. [Qoder model selection](https://docs.qoder.com/cli/model)

Every Qoder subagent launch must explicitly select the model for its role. In Qoder CLI, set `model` in the subagent definition to the selected model ID or an alias that resolves to that model. An omitted value, `inherit`, or `auto` leaves the choice to the host. If the selected model cannot be specified, report the limitation and pause that assignment. `effort` remains optional. [Qoder subagent settings](https://docs.qoder.com/cli/subagent)
