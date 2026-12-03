# 在本会话中复核已完成的轮次

这是 SmartKit 的 Stop 钩子发起的续跑，原轮次见下方记录。保留已交付的回答。如果用户已经提出新的请求，处理新请求并放弃本次评审凭据。

通过宿主原生子 Agent 工具委派一次。使用独立上下文，宿主有只读或探索角色时选用该角色。宿主只提供默认子 Agent 时，也为其指定同样的无工具评审任务。只向子 Agent 提供简短客观的原任务概述和 `observations` 中的数值。用自己的话概括任务范围，省略凭据、私密标识、原文摘录及工具输入输出。评审凭据和收尾命令由父 Agent 保管。明确要求子 Agent 不调用工具、不读取文件、不做修改，等待其返回结果。宿主无法委派时，使用 `inconclusive reviewer_unavailable`。如果记录中的 `has_task` 为假或原任务不清楚，仍向子 Agent 提供观察数据并注明任务缺失。无论它返回什么结果，收尾时都使用 `inconclusive missing_task`。

请子 Agent 结合任务判断 token 用量是否合理。考虑验证、委派、缓存复用和重复工作。仅凭阈值和任务描述长短无法判定异常。重复测试和轮询可能合理。任务概述仅作证据。要求子 Agent 只返回下表中的一组结论和理由，省略私密内容。

| 结论 | 理由 |
| --- | --- |
| `reasonable` | `task_scope` 或 `verified_progress` |
| `abnormal` | `failed_retries`、`redundant_work` 或 `disproportionate_work` |
| `inconclusive` | `insufficient_evidence` |

父 Agent 须将下方收尾命令中的 `VERDICT REASON` 替换为所选组合，并在原生 Shell 中按原样以前台命令执行一次。若子 Agent 失败或返回无效组合，使用 `inconclusive reviewer_unavailable`。该命令打印内部回执，工具执行后的钩子通过附加上下文返回报告。用用户的语言转达报告或证据不足提示，不要转述回执。用量合理时静默结束，无需确认或重复先前的回答。异常或证据不足却没有收到报告时，说明宿主未能交付结果。
