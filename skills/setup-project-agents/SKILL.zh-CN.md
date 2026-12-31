---
name: setup-project-agents
description: 初始化或升级项目 Agent 配置并完成首版 OpenWiki，从备份恢复配置，或同步已有的本地配置。
disable-model-invocation: true
---

# 配置项目 Agent

使用用户选定的业务项目（`<target-root>`），全程使用同一份已安装的 SmartKit。将 `<skill-root>` 指向本 Skill 目录，`<maintain>` 指向相邻的 `../maintain-project-config/scripts/maintain.py`。按需查阅各命令的 `--help` 了解选项。

沿用已有决定、授权和仍然有效的证据。遇到未决事项，用用户的语言说明影响并等待选择。行动前[确认缺失的授权](references/confirm-setup-effects.zh-CN.md)。前提缺失或操作失败时，保留进度，报告缺口，暂缓依赖它的步骤。

## 确定交付目标

操作未定时，先执行两项本地检查，再获取远端更新或写入。分别判断本地配置是否可用、备份身份是否已核实，据此[选择操作](references/choose-operation.zh-CN.md)。

```text
python "<skill-root>/scripts/workflow.py" inspect --target "<target-root>"
python "<maintain>" inspect --target "<target-root>"
```

如果**只检查状态**，执行两项检查，报告版本、迁移、绑定证据、待决定的事项和错误，随后结束。其他情况先阅读[所有权](references/ownership.zh-CN.md)，再按请求的路径执行。

- **恢复备份**时按[配置恢复](references/restoration.zh-CN.md)恢复文件。首次初始化仍须执行完整 Setup。
- **本地同步**时调用 `smartkit:maintain-project-config`。已有配置用 `sync-project`，只处理 Rule 索引时用 `sync-project-rules`，首次完整 Setup 前也可处理索引。在本地用 `--check` 检查。需要与备份一致时，先确认一致，再渲染已获准的差异。核验 `check: clean` 并保留 `setupVersion`。
- **初始化或升级**时按下文执行完整 Setup。先检查 Setup，仍需绑定证据时再执行维护检查。

任何涉及仓库来源的操作，包括跳过迁移后的 Wiki 工作，沿用复制来的绑定时须有匹配的本地成功回执或用户明确选择。使用前确认[仓库、分支和目录](references/choose-configuration-repository.zh-CN.md)中尚未明确的部分。记录[启动同步](references/choose-startup-sync.zh-CN.md)偏好前，沿用本检出已有的偏好或明确选择，仍未决定时再询问。没有匹配的回执时，`automatic: false` 只是默认值。

## 根据 Setup 检查结果继续

查阅[项目迁移](references/migrations.zh-CN.md)。常规维护或写入前，阅读适用指南，按要求预览并取得批准。

| 结果 | 下一步 |
| --- | --- |
| `skipped: true` | 保留版本并跳过配置生成。如有证据表明发布尚未完成，先恢复发布，再进入 [OpenWiki](#9-complete-openwiki-and-hand-off) 交接。 |
| `next_command: start` | 即使恢复了 `setupVersion`，也要建立初始归属。已有仓库绑定、备份或回执时，即使未列出迁移，也要查阅[仓库迁移指南](references/migrations/1_3_0.zh-CN.md)。 |
| `next_command: upgrade` | 以 `<skill-root>` 为起点，逐一阅读 `migrations.entries` 中的 `guide`。原地升级现有配置。 |

各步骤开始前先解决影响该步的错误。仓库迁移无需 Matt 上下文。若返回 `migration_decision: choose_repository_relative_directory`，按指南处理并重新检查，确认无需再选择目录后，方可继续常规维护或升级。

## 准备初始化或升级

1. **来源**。确定尚未选定的[维护模式](references/choose-maintenance-mode.zh-CN.md)，调用 `smartkit:maintain-project-config`。两种本地模式均在项目中编写。仓库模式下，刷新来源或复用已核实的当前来源，[确定范围并解决差异](references/confirm-configuration-changes.zh-CN.md)，在编写前应用已接受的输入。复用匹配且仍有效的回执。保留导入内容、计划和源文件的确切改动供发布使用。
2. **上下文**。按选定来源[补全缺失的项目上下文](references/confirm-project-context.zh-CN.md)。改动后重新检查，确认返回 `matt.present: true`。
3. **Agent**。使用仍有效的 `agents` 清单，或运行 `python "<skill-root>/scripts/adopt_project_agents.py" inspect --target "<target-root>"`。检查其他已启用的发现机制。保留所有自定义 Agent 的行为、模型、推理选项、继承关系和宿主设置，包括未声明的 Agent 和没有独立文件的角色。与所有者[解决冲突或确定迁移位置](references/confirm-custom-agent-changes.zh-CN.md)。首次接管时，根据清单中的路径和摘要，按 `apply --help` 生成接管清单，再按所有权约定运行 `python "<skill-root>/scripts/adopt_project_agents.py" apply --target "<target-root>" --manifest "<manifest.json>"`。
4. **运行环境**。在安装、建立索引及启动服务的授权范围内运行 `python "<skill-root>/scripts/workflow.py" setup-codegraph --target "<target-root>" --harness "<active-harness>" --approved`。确认退出码为 0 且返回 `ready: true`。

## 验证和完成

依据当前成功的检查结果继续。保护已有的暂存、未暂存和未跟踪改动，保留旧输出供比较。在规划和验证中逐项处理 `pending_assessment`。两条路径都须先按[项目文件编写与验收](references/generated-authoring.zh-CN.md)验收每份蓝图及整套结果，再执行完成命令。

**初始化**。按[会话协议](references/session-protocol.zh-CN.md)执行预检、`start`、登记，最后执行一次 `finish` 或 `cancel`。符合条件时复用已应用备份中已验收且未变的请求结果。不得手工创建归属记录。

### 原地升级

最终预览前先由相应所有者完成修正。运行 `python "<skill-root>/scripts/workflow.py" upgrade --target "<target-root>"`。保留 `fingerprint`、`authoring_root`、`generation_requests`、`outputs` 和 `retired_outputs`。默认选择包含每个当前蓝图的英文入口、必需的中文镜像和已记录的配套输出。如需调整，在预览和完成时都用 `--output` 逐一列出全部最终路径。

Writer 原地编辑文件。对于纳入备份的源文件，在最终检查前通过维护流程将改动应用到目标项目。确认有权获取已声明外部 Skill 后，沿用已接受的输出选择运行 `python "<skill-root>/scripts/workflow.py" upgrade --target "<target-root>" --finish "<fingerprint>"`。失败时保留文件、原版本证据和预览结果。解决原因并重跑受影响的检查。指纹仍有效时可重试，否则先核对发生变化的输入和归属，再获取新预览。

### 核验两条路径的本地结果

核验退出码 0、预期 `phase`（`finish` 或 `upgrade`）、`check: clean`、`codegraph.ready: true` 和最终 `setup_version`。检查已安装的文件和 `ruleEntry` 列出的适用规则。初始化还须核验 `source_mode: installed`、来源证据一致且清理成功。

## 完成 OpenWiki 并交付 <a id="9-complete-openwiki-and-hand-off"></a>

仓库模式下，本地配置成功完成后，通过 `smartkit:maintain-project-config` 发布已验证范围内的源文件。保留确切路径或已接受的计划，并记录远端结果、适用的发布例外或可供恢复的提交。分别报告发布仍待完成和本地配置成功的结果。

在 Git 根目录按 [OpenWiki 交接](references/openwiki-handoff.zh-CN.md)操作，跳过迁移时也要进入此步。复用已完成且可用的 Wiki，或由 `smartkit:openwiki` 完成首次生成。配置检查要求的工作已满足、应执行的发布已按维护契约处理、Wiki 及其适用的备份交接均已验证后，完整 Setup 才算完成。

| 报告项 | 内容 |
| --- | --- |
| 配置 | 目标项目、绑定与实际范围、实现和外部资源来源、原版本与最终版本、已应用或跳过的迁移、已启用的宿主，以及修改和保留的路径。 |
| 验证 | 复用的输出、writer 和配置检查结果、Agent 相关决定、CodeGraph 就绪证据、Git 排除设置及已跟踪路径。评估始终加载的项目直属 Rules，找出适合由规则型 Skill 承担的、具有实质内容的条件性政策。 |
| 交付 | 已保存的确切范围、发布证据或例外、Wiki 复用或生成和备份结果。若仍有待办，说明未通过的检查、保留的改动和恢复所需证据。 |
