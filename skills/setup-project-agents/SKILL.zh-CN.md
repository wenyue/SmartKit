---
name: setup-project-agents
description: 初始化或升级项目 Agent 配置并完成首版 OpenWiki，从备份恢复配置，或同步已有的本地配置。
disable-model-invocation: true
---

# 配置项目 Agent

在用户选定的业务项目检出中使用已安装的 SmartKit 版本。将 `<skill-root>` 指向本 Skill 目录，`<target-root>` 指向业务项目，`<maintain>` 指向相邻的 `../maintain-project-config/scripts/maintain.py`。按需查阅各命令的 `--help` 了解选项。

## 确定交付目标

按已选操作执行，沿用已有决定和授权。遇到未决事项时，用用户的语言说明影响并等待答复。缺少授权时，按[确认设置操作](references/confirm-setup-effects.zh-CN.md)处理。前提缺失或步骤失败时，保留进度并报告，暂缓依赖它的工作。

操作未定时，在获取远端更新或写入前，先在本地检查 Setup 和维护绑定。按[选择操作](references/choose-operation.zh-CN.md)分别判断本地配置是否可用、备份是否已核实。完整设置、恢复或本地同步前，阅读[所有权](references/ownership.zh-CN.md)。

完整设置或恢复需要仓库来源时，包括跳过迁移后处理 Wiki 时，复制来的绑定须有匹配的本地成功回执或用户明确选择才能沿用，否则仅作为候选。使用该来源前，确认[仓库、分支和目录](references/choose-configuration-repository.zh-CN.md)中仍未明确的部分。记录[启动同步](references/choose-startup-sync.zh-CN.md)偏好前，沿用本检出的已有偏好或明确选择。仍未决定时再询问。没有匹配的回执时，`automatic: false` 只是默认值。

| 用户目标 | 执行路径与完成条件 |
| --- | --- |
| 只检查状态 | 运行下文的只读检查。报告版本、适用的迁移、待决定的事项、已有绑定证据和错误。报告后结束。 |
| 从备份恢复或更新 | 按[配置恢复](references/restoration.zh-CN.md)应用已接受的快照，另行核验本机就绪状态。 |
| 本地同步 | 调用 `smartkit:maintain-project-config` 对已有配置执行 `sync-project`。只处理 Rule 索引时用 `sync-project-rules`，首次完整设置前也可使用。在本地用 `--check` 检查。需要与备份一致时，先确认一致，再渲染已获准的差异。核验 `check: clean` 并保留 `setupVersion`。 |
| 初始化或升级 | 遵循下文的完整设置流程，包括首版 OpenWiki 和待完成的发布。 |

## 确定项目需要哪些工作

完整设置先检查 Setup。复用仍然有效的结果，包括已有的维护检查结果。仍需绑定证据时再运行第二条命令。

```text
python "<skill-root>/scripts/workflow.py" inspect --target "<target-root>"
python "<maintain>" inspect --target "<target-root>"
```

完整设置时查阅[项目迁移](references/migrations.zh-CN.md)。常规维护或写入前，阅读适用指南，按要求预览并取得批准。

| Setup 检查结果 | 需取得的配置结果 |
| --- | --- |
| `skipped: true` | 保留现有版本。如有证据表明发布尚未完成，先恢复发布，再进入 Wiki 交接。 |
| `next_command: upgrade` | 以 `<skill-root>` 为起点，逐一阅读 `migrations.entries` 中的 `guide`。原地升级现有配置。 |
| `next_command: start` | 已有仓库绑定、备份或回执时，即使未列出迁移，也要查阅[仓库迁移指南](references/migrations/1_3_0.zh-CN.md)。按[初始化会话协议](references/session-protocol.zh-CN.md)建立首个基线。 |

各步骤开始前先解决影响该步的错误。仓库迁移的预览和应用均无需 Matt 项目上下文。若返回 `migration_decision: choose_repository_relative_directory`，按指南处理并重新检查，确认无需再选择目录后，方可继续常规维护或升级。

## 确定输入及其归属

1. **配置来源**。调用 `smartkit:maintain-project-config` 确定权威文件。[维护模式](references/choose-maintenance-mode.zh-CN.md)未定时先确定模式。仓库模式下，刷新来源或复用已核实的当前来源，[处理差异并确认范围](references/confirm-configuration-changes.zh-CN.md)，然后应用已接受的输入。保留已接受的导入内容、计划和确切的源文件改动供发布使用。两种本地模式均在业务项目中编写。
2. **项目上下文**。执行 `start` 或常规 `upgrade` 前，按选定来源[补全缺失的项目上下文](references/confirm-project-context.zh-CN.md)。改动后重新检查，确认返回 `matt.present: true`。
3. **Agent**。复用仍有效的 `agents` 清单，或运行 `python "<skill-root>/scripts/adopt_project_agents.py" inspect --target "<target-root>"`。检查其他已启用的发现机制。保留所有自定义 Agent 的行为、模型、推理选项、继承关系及宿主设置，包括未声明的 Agent 和没有独立文件的角色。与所有者[解决冲突或确定迁移位置](references/confirm-custom-agent-changes.zh-CN.md)。首次接管时，根据清单中的路径和摘要，按 `apply --help` 生成接管清单，再按所有权约定运行 `python "<skill-root>/scripts/adopt_project_agents.py" apply --target "<target-root>" --manifest "<manifest.json>"`。
4. **运行环境**。在安装、建立索引及启动服务的授权范围内运行 `python "<skill-root>/scripts/workflow.py" setup-codegraph --target "<target-root>" --harness "<active-harness>" --approved`。确认退出码为 0 且返回 `ready: true`。

## 编写并验证配置

依据当前成功的检查结果运行 `python "<skill-root>/scripts/workflow.py" <next_command> --target "<target-root>"`。在规划和验证中逐项处理 `pending_assessment`。保护已有的暂存、未暂存和未跟踪改动，保留旧输出供比较。

| 路径 | 准备阶段交给编写和完成阶段的内容 |
| --- | --- |
| 升级 | 保留预览返回的 `fingerprint`、`authoring_root`、`generation_requests`、`outputs` 和 `retired_outputs`。最终预览前，先由相应所有者完成所需修正。默认选择包含每个当前蓝图的英文入口、必需的简体中文镜像，以及属于当前蓝图的已记录配套输出。如需调整，在预览和完成时都用 `--output` 逐一列出全部最终路径。Writer 在获准的文件位置直接编辑。对于纳入备份的源文件，在最终检查前通过配置维护流程将改动应用到目标项目。 |
| 初始化 | 按会话协议准备 writer 输入、登记已接受的输出，最后完成或取消一次会话。 |

两条路径都遵循[项目文件编写与验收](references/generated-authoring.zh-CN.md)。每个请求的蓝图都取得 writer 的最终交接结果，且 Setup 已在项目上下文中验证整套结果后，才能继续。

升级时，沿用已接受的输出选择并运行 `python "<skill-root>/scripts/workflow.py" upgrade --target "<target-root>" --finish "<fingerprint>"`。升级完成命令执行前，须具备获取已声明外部 Skill 的授权。初始化时，完成已登记输出的会话。

核验退出码 0、预期 `phase`（`upgrade` 或 `finish`）、`check: clean`、`codegraph.ready: true` 和最终 `setup_version`。检查已安装的文件和 `ruleEntry` 列出的适用规则。初始化还须核验 `source_mode: installed`、来源证据一致且会话清理成功。

升级未完成时，保留工作文件、原版本记录和预览结果。解决原因并重跑受影响的检查。指纹仍有效时重试同一个完成命令；若输入已变更，先核对差异和文件归属，再获取新预览。初始化按会话恢复协议处理。

## 完成 OpenWiki 并交付 <a id="9-complete-openwiki-and-hand-off"></a>

本地配置成功完成后，仓库模式通过 `smartkit:maintain-project-config` 发布已验证范围内的源文件。保留确切路径或已接受的计划，并记录远端结果、适用的发布例外或可供恢复的提交。分别报告本地配置成功和发布仍待完成的结果。

在 Git 根目录按[OpenWiki 交接](references/openwiki-handoff.zh-CN.md)操作，跳过配置迁移时也要进入此步。复用已完成且可用的 Wiki，或由 `smartkit:openwiki` 完成首次生成。配置检查要求的工作已满足、应执行的发布已按维护契约处理、Wiki 及其适用的备份交接均已验证后，完整设置才算完成。

| 报告项 | 内容 |
| --- | --- |
| 配置 | 目标项目、维护绑定、所用实现及外部资源来源、原版本与最终版本、已应用或跳过的迁移、已启用的宿主，以及修改和保留的路径。 |
| 验证 | Writer 和配置检查结果、Agent 相关决定、CodeGraph 就绪证据、Git 排除设置及已经跟踪的路径。评估始终加载的项目直属 Rules，找出适合由规则型 Skill 承担的、具有实质内容的条件性政策。 |
| 交付 | 已保存源文件的确切范围、发布证据或适用例外，以及 Wiki 复用或生成和备份结果。若仍有待办，说明未通过的检查、保留的改动和恢复所需证据。 |
