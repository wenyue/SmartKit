# Qoder Harness Adaptation

## Match the model and reasoning effort to the role

Honor the user's explicit choice and Qoder's configured routing. When the active client permits selection, match the actual assignment and the Agent's deliverables to the available models. SmartKit orders these selections from Qoder's CLI catalog by the demands of the recommended tasks. In the IDE, check availability in the [Qoder model selector](https://docs.qoder.com/qoder/model-selector).

When complex work needs coordination, check that the current main model can direct workers, verify their results, and integrate them. If it cannot, ask the user to switch to a capable main model before proceeding. When model choice is open, prefer a high-capability model that can make cross-task judgments for coordination or for the Author who writes or revises a Rule or Skill. Match routine execution to the task using the table below.

| Qoder display name | Capability tier | Starting reasoning effort | Best fit |
| --- | --- | --- | --- |
| `DeepSeek-V4-Pro` | High capability | `high` | Coordinate complex work, write or revise Rules and Skills, make cross-component design decisions, and diagnose problems with competing explanations. |
| `GLM-5.3` | General-purpose reasoning | `high` | Trace code and screenshots together to explain a behavior or assess a fix. |
| `Qwen3.8-Max` | General-purpose | `medium` | Everyday coding, drafting, and combining source material. |
| `DeepSeek-V4-Flash` | Lightweight | `low` | Run known checks, summarize diagnostics, and make edits with a clear expected result. |

In Qoder CLI, check `/model` or `qoder --list-models` for the current account's model IDs. Use the selected model's supported effort levels in `/model` to adjust the starting point for harder or simpler work. [Qoder model selection](https://docs.qoder.com/cli/model)

CLI subagents accept a model name or alias and an optional `effort`. Omitting `model` inherits the current session's model. [Qoder subagent settings](https://docs.qoder.com/cli/subagent)

Match role and capability first. Prefer inherited conversation history when the host supports it for that model and the role permits sharing it. For a separate context, brief the worker on the assignment, settled decisions it may see, authoritative sources, and required checks. If the preferred setting is unavailable, use a permitted alternative only when it still meets the role and independence requirements. Otherwise report the limitation and pause the affected work.
