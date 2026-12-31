---
name: setup-project-agents
description: 初始化或升级项目 Agent 配置并完成首版 OpenWiki，从备份恢复配置，或同步本地配置。
disable-model-invocation: true
---

# 配置项目 Agent

全程使用同一份已安装的 SmartKit 和用户选定的业务项目（`<target>`）。将 `<skill-root>` 指向本 Skill，`<maintain>` 指向相邻的 `../maintain-project-config/scripts/maintain.py`。通过命令的 `--help` 查询选项。

沿用已有决定和仍有效的证据。用用户的语言说明未决选择，等待答复。[确认尚未获准的操作](references/confirm-setup-effects.zh-CN.md)。前提不满足或操作失败时，保留进度，报告缺口，暂缓有依赖的工作。

## 选择操作

- **恢复文件**时按[恢复流程](references/restoration.zh-CN.md)操作。缺少归属记录时，即使恢复了版本标记，仍须在本地初始化。
- **本地同步**时遵循[所有权](references/ownership.zh-CN.md)约定。调用 `smartkit:maintain-project-config`，已有配置使用 `sync-project`，只同步 Rule 索引时使用 `sync-project-rules`，初始化之前也可以同步索引。先执行 `--check`，满足所需的备份一致性条件后，渲染已获准修复的差异，核验 `check: clean` 且 `setupVersion` 未变。
- **完整 Setup** 从下面的第一项检查开始。需要绑定证据时执行第二项。

```text
python "<skill-root>/scripts/workflow.py" inspect --target "<target>"
python "<maintain>" inspect --target "<target>"
```

只检查时，运行两项检查，报告版本、迁移、绑定证据、错误和未决选择。操作未定时，在获取远端更新或写入前运行两项检查，再[比较各项结果](references/choose-operation.zh-CN.md)。

凡涉及仓库来源，包括跳过迁移后的 Wiki 工作，复制来的绑定在有匹配的本地成功回执或明确选择确认前仅作候选。使用前[补齐缺失信息](references/choose-configuration-repository.zh-CN.md)。记录偏好前确定[启动同步](references/choose-startup-sync.zh-CN.md)选择。

## 根据 Setup 结果继续

| 结果 | 操作 |
| --- | --- |
| `skipped: true` | 保留版本。如有证据表明发布尚未完成，先恢复发布，再进入 [OpenWiki](#9-complete-openwiki-and-hand-off) 交接。 |
| `next_command: start` | 完成下方准备后，进入[初始化会话](references/session-protocol.zh-CN.md)。符合条件时复用已核验的恢复文件。 |
| `next_command: upgrade` | 完成下方准备后，进行[原地升级](references/generated-authoring.zh-CN.md#upgrade-in-place)。 |

为初始化或升级执行常规维护或写入前，遵循[迁移](references/migrations.zh-CN.md)和[所有权](references/ownership.zh-CN.md)约定。保留已暂存、未暂存和未跟踪的工作。在受影响步骤之前解决检查错误。

1. **来源**。调用 `smartkit:maintain-project-config`。确定尚未选定的[模式](references/choose-maintenance-mode.zh-CN.md)。使用仓库时，刷新或复用当前来源，[确定范围并解决差异](references/confirm-configuration-changes.zh-CN.md)，再应用已接受的输入。复用匹配的回执，保留确切源端改动、导入内容和已接受的计划。
2. **项目**。按选定来源[补全缺失的上下文](references/confirm-project-context.zh-CN.md)。改动后重新检查，确认 `matt.present: true`，按所有权约定协调自定义 Agent。
3. **CodeGraph**。取得安装、建立索引和启动服务的授权后，运行 `python "<skill-root>/scripts/workflow.py" setup-codegraph --target "<target>" --harness "<active-harness>" --approved`。确认退出码为 0 且 `ready: true`。

依据当前成功的检查结果执行选定流程。处理 `pending_assessment`，在执行完成命令前核验[全部蓝图输出](references/generated-authoring.zh-CN.md)。核对退出码 0、预期 `phase`（`finish` 或 `upgrade`）、`check: clean`、`codegraph.ready: true`、`setup_version`（版本 `a.b.c` 对应 `a.b.0`）、已安装文件和 `ruleEntry` 列出的规则。

## 完成 OpenWiki 并交付 <a id="9-complete-openwiki-and-hand-off"></a>

本地配置成功后，通过维护流程发布已验证的仓库改动。保留确切路径或已接受的计划以及远端结果、适用的发布例外或可供恢复的提交。单独报告待完成的发布。

即使跳过迁移也要执行 [OpenWiki 交接](references/openwiki-handoff.zh-CN.md)。取得配置结果、按维护约定处理发布、核验 Wiki 和适用的备份后，完整 Setup 才算完成。

报告目标、绑定、范围、来源、宿主、版本、迁移结果、修改和保留的路径、Git 排除项和已跟踪文件。说明 Agent 相关决定、复用的输出、writer 和验证结果，以及 CodeGraph、发布、Wiki 和备份证据。指出始终加载的规则中适合移入规则型 Skill 的实质性条件政策。若仍有待办，说明未通过的检查、保留的进度和恢复所需的证据。
