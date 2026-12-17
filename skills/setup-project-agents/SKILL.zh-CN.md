---
name: setup-project-agents
description: 初始化或升级项目 Agent 配置并完成首版 OpenWiki，从备份恢复配置，或同步已有的本地配置。
disable-model-invocation: true
---

# 配置项目 Agent

在用户选定的业务项目工作目录中操作。完整设置交付可用的项目 Agent 配置和已完成的首版 OpenWiki。恢复和本地同步各有自己的完成条件。

## 确定交付目标

以本 Skill 的目录为 `<skill-root>`、业务项目根目录为 `<target-root>`，以相邻的 `../maintain-project-config/scripts/maintain.py` 为 `<maintain>`。阅读[所有权](references/ownership.zh-CN.md)，确认项目的权威输入、受管输出及允许替换的范围。用户已选定操作时，直接按其选择执行。

| 用户目标 | 执行路径与完成条件 |
| --- | --- |
| 初始化或升级，包括用户已经接受的完整设置选项 | 执行下文的完整设置流程。配置已经是最新的项目，也可能还需要生成首版 Wiki 或完成上次发布。 |
| 只检查设置状态 | 执行下文的只读检查，报告本地设置版本、适用的迁移及现有的绑定证据。报告检查结果后结束。 |
| 从备份恢复或更新配置 | 遵循[配置恢复](references/restoration.zh-CN.md)。报告已应用的快照和核验过的同步记录，或用户保留本地文件的决定。另行检查这台机器的运行前提。 |
| 同步本地配置 | 通过 `smartkit:maintain-project-config` 的 `sync-project` 同步已有的 Rule、Skill 发现配置及已声明的 Agent、MCP 映射。只需更新生成的 Rule 索引时使用 `sync-project-rules`，首次完整设置前也可使用。先用 `--check` 检查所选范围，应用获准的差异，再核验 `check: clean`。保留现有 `setupVersion`。 |

如果用户尚未选定目标，在拉取或写入前检查设置状态和维护绑定。分别判断本地配置是否可用、备份来源是否明确。匹配的本地同步记录表明该绑定曾在本地成功应用。只有复制过来的绑定时，须确认来源。按[选择操作](references/choose-operation.zh-CN.md)给出适用选项，沿用已经明确的答复。缺少决定时，用用户的语言提问一次，说明选择的影响，等对方答复。使用能一直保留至答复的提问控件，或以该问题结束本轮。

## 确定项目需要哪些工作

```text
python "<skill-root>/scripts/workflow.py" inspect --target "<target-root>"
```

如果 Setup 检查返回 `migration_decision: choose_repository_relative_directory`，先处理这项迁移，再进入常规维护或升级。和用户确认已核仓库及分支中的确切相对目录；缺 Matt 项目上下文时，按[项目上下文](references/confirm-project-context.zh-CN.md)取得原有授权。先运行 `python "<skill-root>/scripts/workflow.py" upgrade --target "<target-root>" --migration-entry-directory "<confirmed-directory>"` 预览，不传接受参数。核对拟改路径和指纹，明确获准后才在同一命令加 `--accept-migration-plan "<fingerprint>"` 执行。重新运行 Setup 检查，确认不再要求这项决定后才继续原流程。其他情况按所选操作需要检查维护状态：

```text
python "<maintain>" inspect --target "<target-root>"
```

根据[项目迁移](references/migrations.zh-CN.md)和当前检查结果确定配置工作。仍然有效的检查结果可直接复用。完整设置先检查 Setup 状态，所选操作需要时再检查维护状态。

| Setup 检查结果 | 需取得的配置结果 |
| --- | --- |
| `skipped: true` | 保留现有版本。如有证据表明发布尚未完成，先恢复发布，再进入 Wiki 交接。 |
| `next_command: upgrade` | 使用已安装的 SmartKit，将所有待执行迁移直接应用到项目当前配置。 |
| `next_command: start` | 按[初始化会话协议](references/session-protocol.zh-CN.md)建立首个成功基线，保留已有的所有权记录和项目内容。 |

执行前，先解决影响所选工作的检查错误。预检成功后，Setup 接手 `pending_assessment` 中仍需在编写和验证阶段评估的事项。

## 确定输入及其归属

1. **配置来源**。调用 `smartkit:maintain-project-config` 确定权威文件。沿用现有绑定和启动同步偏好。只有选择尚未明确时，才查阅[维护模式](references/choose-maintenance-mode.zh-CN.md)、[配置仓库](references/choose-configuration-repository.zh-CN.md)或[启动同步](references/choose-startup-sync.zh-CN.md)。仓库模式下，刷新来源或复用已核实的当前来源，[处理差异并确认范围](references/confirm-configuration-changes.zh-CN.md)，然后应用已接受的输入。保留已接受的导入内容、计划和确切的源文件改动供发布使用。两种本地模式均在业务项目中编写。
2. **项目上下文和 Agent**。来源确定后，[补全缺失的项目上下文](references/confirm-project-context.zh-CN.md)，重新检查并确认 `matt.present: true`。运行 `python "<skill-root>/scripts/adopt_project_agents.py" inspect --target "<target-root>"`，同时检查其他已启用的发现机制。核对所有自定义 Agent，包括未声明的 Agent 和没有独立文件的角色。保留其完整行为、模型和推理选项、继承关系及宿主设置。首次接管时，按所有权约定，将清单中的路径和摘要用于 `apply --manifest`。继续前，与所有者[解决冲突或确定迁移位置](references/confirm-custom-agent-changes.zh-CN.md)。
3. **运行环境**。取得安装、建立索引及启动服务的授权后，运行 `python "<skill-root>/scripts/workflow.py" setup-codegraph --target "<target-root>" --harness "<active-harness>" --approved`。确认退出码为 0，且返回 `ready: true`。必要操作尚缺授权时，按[确认设置操作](references/confirm-setup-effects.zh-CN.md)处理。

## 编写并验证配置

按当前成功的检查结果运行 `python "<skill-root>/scripts/workflow.py" <next_command> --target "<target-root>"`。从返回的 `source_root` 阅读选定的迁移指南。结合项目实际情况规划整套输出，核对已有的暂存、未暂存和未跟踪改动。保留旧输出供查阅，以确定每项迁移必须保留的内容。

| 路径 | 准备阶段交给编写和完成阶段的内容 |
| --- | --- |
| 升级 | 保留预览返回的 `fingerprint`、`authoring_root`、`generation_requests`、`outputs` 和 `retired_outputs`。最终预览前，先由相应所有者完成所需修正。默认选择包含每个当前蓝图的英文入口、必需的简体中文镜像，以及属于当前蓝图的已记录配套输出。如需调整，在预览和完成时都用 `--output` 逐一列出全部最终路径。Writer 在获准的文件位置直接编辑。对于纳入备份的源文件，在最终检查前通过配置维护流程将改动应用到目标项目。 |
| 初始化 | 保留选定的来源、请求、私有会话和生成目录。按会话协议准备 writer 输入、登记获接受的输出，最后完成或取消会话。 |

两条路径都遵循[项目文件编写与验收](references/generated-authoring.zh-CN.md)。每个请求的蓝图都取得 writer 的最终交接结果，且 Setup 已在项目上下文中验证整套结果后，才能继续。

升级时，沿用已接受的输出选择并运行 `python "<skill-root>/scripts/workflow.py" upgrade --target "<target-root>" --finish "<fingerprint>"`。完成命令如需获取已声明的外部 Skill 来源，须具备相应授权。初始化时，完成已经登记输出的会话。核对退出成功、返回的 `phase` 与路径匹配（`upgrade` 或 `finish`）、`check: clean`、`codegraph.ready: true` 和最终的 `setup_version`；初始化还要确认会话已清理。确认声明的文件已安装，`ruleEntry` 索引列出了适用的 Rules。本地验证成功后，由工作流记录 `setupVersion`。

升级未完成时，保留工作文件、原版本记录和预览结果。解决原因并重跑受影响的检查。指纹仍有效时重试同一个完成命令；若输入已变更，先核对差异和文件归属，再获取新预览。初始化按会话恢复协议处理。

## 完成 OpenWiki 并交付 <a id="9-complete-openwiki-and-hand-off"></a>

本地配置成功完成后，仓库模式通过 `smartkit:maintain-project-config` 发布已验证范围内的源文件。保留确切路径或已接受的计划，并记录远端结果、适用的发布例外或可供恢复的提交。分别报告本地配置成功和发布仍待完成的结果。

在 Git 根目录按[OpenWiki 交接](references/openwiki-handoff.zh-CN.md)操作，跳过配置迁移时也要进入此步。复用已完成且可用的 Wiki，或由 `smartkit:openwiki` 完成首次生成。配置检查要求的工作已满足、应执行的发布已按维护契约处理、Wiki 及其适用的备份交接均已验证后，完整设置才算完成。

| 报告项 | 内容 |
| --- | --- |
| 配置 | 目标项目、维护绑定、所用实现及外部资源来源、原版本与最终版本、已应用或跳过的迁移、已启用的宿主，以及修改和保留的路径。 |
| 验证 | Writer 和配置检查结果、Agent 相关决定、CodeGraph 就绪证据、Git 排除设置及已经跟踪的路径。评估始终加载的项目直属 Rules，找出适合由规则型 Skill 承担的、具有实质内容的条件性政策。 |
| 交付 | 已保存源文件的确切范围、发布证据或适用例外，以及 Wiki 复用或生成和备份结果。若仍有待办，说明未通过的检查、保留的改动和恢复所需证据。 |
