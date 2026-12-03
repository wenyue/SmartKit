# Copilot Harness 适配

## 为委派的任务选择模型和推理强度

遵循用户的明确指示，以及 Copilot 为该 Agent 应用的模型和推理设置。当前 CLI 或 IDE 允许自行选型时，先查阅 [GPT 模型偏好](references/delegated-gpt-models.md)，再选择模型与推理强度。结合 Agent 的职责、交付物和本次任务，优先选择当前会话可用且适合任务的 GPT 模型。

如果首选模型或推理强度不可用，沿用 Copilot 支持的已配置或继承设置。如果必须使用的模型无法运行，向父 Agent 报告该限制。
