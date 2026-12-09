# Qoder Harness 适配

## 模型能力与推理强度

下表列出 SmartKit 从 Qoder CLI 目录中选出的模型，按推荐任务对能力的要求从高到低排列。可用模型取决于账号、客户端和已配置的路由。[Qoder IDE 模型选择器](https://docs.qoder.com/qoder/model-selector)

| Qoder 显示名称 | 能力档位 | 推理强度起点 | 适用工作 |
| --- | --- | --- | --- |
| `DeepSeek-V4-Pro` | 高能力 | `high` | 协调复杂工作，编写或修订 Rule 和 Skill，作出跨组件设计决策，或在多种可能的解释中诊断问题原因。 |
| `GLM-5.3` | 通用推理 | `high` | 对照代码和截图解释行为或评估修复效果。 |
| `Qwen3.8-Max` | 通用 | `medium` | 日常编码、起草文稿和综合多份材料。 |
| `DeepSeek-V4-Flash` | 轻量 | `low` | 运行已知检查、汇总诊断信息，以及完成预期结果明确的修改。 |

在 Qoder CLI 中，`/model` 和 `qoder --list-models` 显示当前账号可用的模型 ID。`/model` 还列出所选模型支持的推理强度档位。[Qoder CLI 模型选择](https://docs.qoder.com/cli/model)

每次启动 Qoder 子 Agent 都必须显式指定该角色所需的模型。在 Qoder CLI 中，在子 Agent 定义的 `model` 字段填写所选模型的 ID 或明确指向该模型的别名。省略该字段或使用 `inherit`、`auto` 都会将选择交给宿主。如果无法指定所选模型，先说明限制，暂停该次派发。`effort` 仍为可选字段。[Qoder 子 Agent 设置](https://docs.qoder.com/cli/subagent)
