# Cursor Harness 适配

## 为委派的任务选择模型和推理强度

Cursor 自定义 Agent 默认继承父 Agent 的模型。遵循用户的明确指示和 Agent 已配置的设置。Cursor 允许自行选型时，先查阅 [GPT 模型偏好](references/delegated-gpt-models.md)，再选择模型与推理强度。结合 Agent 的职责、交付物和本次任务，优先选择当前支持且适合任务的 GPT 模型。

Cursor 有时会通过模型变体提供推理强度选项。选择当前会话支持的变体。如果首选模型或推理强度不可用，沿用已配置或继承的设置。
