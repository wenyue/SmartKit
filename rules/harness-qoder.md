# Qoder Harness Adaptation

## Match the model and reasoning effort to the role

Follow user authorization, explicit model and reasoning instructions, and the settings the host applies to the assignment.

Follow Qoder's configured routing. When the client permits selection, check the available models in the IDE or CLI. The table lists SmartKit preferences from the CLI catalog in descending order of the capability their recommended tasks require. [Qoder IDE model selector](https://docs.qoder.com/qoder/model-selector)

When complex work needs coordination, check that the main model can direct workers, verify their results, and integrate them. If it cannot, ask the user to switch to a capable main model before proceeding.

When model choice is open, prefer a high-capability model that can make cross-task judgments for coordination or for the Author who writes or revises a Rule or Skill. Match other workers to the judgments and deliverables they own.

| Qoder display name | Capability tier | Starting reasoning effort | Best fit |
| --- | --- | --- | --- |
| `DeepSeek-V4-Pro` | High capability | `high` | Coordinate complex work, write or revise Rules and Skills, make cross-component design decisions, and diagnose problems with competing explanations. |
| `GLM-5.3` | General-purpose reasoning | `high` | Trace code and screenshots together to explain a behavior or assess a fix. |
| `Qwen3.8-Max` | General-purpose | `medium` | Everyday coding, drafting, and combining source material. |
| `DeepSeek-V4-Flash` | Lightweight | `low` | Run known checks, summarize diagnostics, and make edits with a clear expected result. |

Adjust the starting reasoning effort within the levels the host supports for the selected model. Lower it for settled steps with an easily checked result and raise it for cross-component planning or competing explanations.

In Qoder CLI, use `/model` or `qoder --list-models` for the current account's model IDs. Use `/model` for the selected model's supported effort levels. [Qoder model selection](https://docs.qoder.com/cli/model)

CLI subagents accept a model name or alias and an optional `effort`. Omitting `model` inherits the current session's model. [Qoder subagent settings](https://docs.qoder.com/cli/subagent)

Choose the model for the role first. Prefer full conversation history when the host supports it for that model and the role permits sharing it. For a fresh context, give the worker the assignment, settled decisions it may see, authoritative paths or evidence, and required checks.

If the preferred setting is unavailable, use a permitted alternative that still meets the assigned role, capability, and independence requirements. If none qualifies, report the limitation and pause the affected work.
