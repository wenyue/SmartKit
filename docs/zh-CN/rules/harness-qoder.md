# Qoder Harness 适配

## 为委派的任务选择模型和推理强度

遵循用户的明确选择和 Qoder 已配置的路由。当前客户端允许自行选型时，根据本次任务和 Agent 的交付物选择可用模型。下表是 SmartKit 从 Qoder CLI 目录中选出的模型，按推荐任务对模型能力的要求从高到低排列。使用 IDE 时，可查看其中可用的模型。[Qoder IDE 模型选择器](https://docs.qoder.com/qoder/model-selector)

| Qoder 显示名称 | 能力档位 | 推理强度起点 | 适用工作 |
| --- | --- | --- | --- |
| `DeepSeek-V4-Pro` | 高能力 | `high` | 跨组件设计决策，或在多种可能的解释中诊断问题原因。 |
| `GLM-5.3` | 通用推理 | `high` | 对照代码和截图解释行为或评估修复效果。 |
| `Qwen3.8-Max` | 通用 | `medium` | 日常编码、起草文稿和综合多份材料。 |
| `DeepSeek-V4-Flash` | 轻量 | `low` | 运行已知检查、汇总诊断信息，以及完成预期结果明确的修改。 |

在 Qoder CLI 中，用 `/model` 或 `qoder --list-models` 查看当前账号可用的模型 ID。根据任务难度，在 `/model` 列出的该模型支持的档位内调高或调低推理强度。[Qoder CLI 模型选择](https://docs.qoder.com/cli/model)

CLI 子 Agent 可以使用模型名称或别名，也可以通过 `effort` 指定推理强度。省略 `model` 时，子 Agent 继承当前会话的模型。客户端不提供选择或首选项不可用时，沿用 Qoder 已配置的路由或默认设置。[Qoder 子 Agent 设置](https://docs.qoder.com/cli/subagent)
