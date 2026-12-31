---
name: maintain-project-config
description: 检查、绑定、编辑、验证、备份或恢复项目 Agent 配置，执行已启用的启动同步，处理 Setup 或 OpenWiki 提出的配置请求。
---

# 维护项目配置

在请求和授权范围内工作。沿用已确定的选择和仍有效的证据。完整 Setup 自行安排先改源端的顺序，初始化会替换现有配置时须先取得用户的替换决定。

将 `<maintain>` 指向本 Skill 的 `scripts/maintain.py`，`<target>` 指向业务项目。通过 `python "<maintain>" --help` 和子命令帮助查询选项。从主检出准备的配置在任务工作树中只读。获授权的负责人在主检出的相同项目路径下写入。链接不授予权限，也不会重定向命令。写入期间须独占源和目标。

访问配置仓库时，包括刷新、备份、发布以及仓库模式下准备或保存 Wiki 时，确认 Git 和 `gh` 以个人所有者身份访问仓库。沿用仍有效的证据。`update` 核验检出和获取结果，所有权存疑时另行核实。

从相关操作开始。涉及[绑定或切换](references/binding.zh-CN.md)、[保存或发布](references/backup.zh-CN.md)或 [Git 根目录的 OpenWiki](references/openwiki.zh-CN.md) 时，按相应指南操作。

## 在本地编辑或检查

使用项目文件、项目证据和已加载插件的 `setup-assets/catalog/project-config.schema.json`。修订 Rule 或 Skill 时，将实际 Candidate 交给 `smartkit:write-rules-and-skills`。运行适用检查。

```text
python "<maintain>" sync-project --target "<target>" --check
python "<maintain>" sync-project-rules --target "<target>" --check
```

已有配置使用第一条命令。仅检查 `ruleEntry` 指定的文件（`AGENTS.md` 或 `AGENTS.local.md`）中生成的 Project rules 章节时，使用第二条。两者即使离线也能检查本地输入和适用的归属。通过只表明该范围符合预期。

需要渲染已获准修复的差异时，省略 `--check`。仓库模式下，两条命令写入时都要求备份可读且一致。较广的同步还会在摘要与记录一致时退役插件原先拥有的 Codex 验证代理。保存前验证输出。

## 检查或恢复

```text
python "<maintain>" inspect --target "<target>"
```

检查只读本地状态，不获取远端更新或更改排除项。只需检查时，报告结果后结束。沿用有效绑定。恢复时，凭匹配的本地成功回执或用户明确选定的仓库、分支和已有条目确认来源。先处理缺失或变更的[绑定](references/binding.zh-CN.md)。旧绑定和文件级范围需要由 Setup 迁移。

恢复备份时按下列步骤操作。

1. 运行 `python "<maintain>" update --target "<target>"` 刷新选定的仓库。刷新失败时暂缓同步。
2. 检查刷新后的备份。`inspect` 和 `apply` 使用相同的范围选项。使用项目自有忽略规则时参见[绑定](references/binding.zh-CN.md)。
3. 若 `changes` 为空，运行 `python "<maintain>" apply --target "<target>"`，带上选定的选项以记录一致状态。否则先[解决差异](#resolve-differences)。
4. 重新检查。核验范围内的文件字节完全一致，并核对保留的文件、本地 `.agents/project-config-sync.json` 回执、[Git 覆盖范围](references/binding.zh-CN.md#git-treatment)和本机前提。恢复到此结束。渲染、保存和完整 Setup 均为独立操作。即使恢复的版本标记已是当前版本，仍须通过完整 Setup 建立初始归属。

### 保留宿主设置

仓库模式下，`--host-settings keep` 在双向同步和 Setup 渲染中排除三个文件。核实 `excluded_paths` 列出了 `.codex/config.toml`、`.codex/rules/setup-project-agents.rules` 和 `.cursor/cli.json`。执行受影响的写入前解决声明或归属冲突。其他选定文件仍在范围内。

用 `--host-settings sync` 恢复正常选择。应用成功后在此检出记录选择，源清单保持不变。省略选项时沿用回执中的选择，默认为 `sync`。只报告实际同步范围内的一致性，后续保存和启动同步也一样。

### 解决差异 <a id="resolve-differences"></a>

展示确切的新增、替换和删除，包括二进制差异。提供授权范围内受支持的方向。就这些影响取得选择，影响未变时沿用已有选择。

- **恢复**已审阅的范围时，使用 `--accept-existing` 和对应的检查 `fingerprint`。例如，保留宿主设置并应用其他差异时，使用下面这组命令。

  ```text
  python "<maintain>" inspect --target "<target>" --host-settings keep
  python "<maintain>" apply --target "<target>" --host-settings keep --accept-existing "<fingerprint>"
  ```

- 通过[备份](references/backup.zh-CN.md)流程**保存**已验证的本地改动。新选择应用前，采纳仍按已记录的范围执行。
- 随时可以**暂缓**，保留双方副本和回执。

## 已启用启动同步

启动同步默认关闭。明确设置本检出的启动偏好时，在 `apply` 上指定 `--auto-sync on` 或 `--auto-sync off`。已启用启动同步时，核实绑定和匹配的回执，随后刷新并运行 `python "<maintain>" reconcile --target "<target>"`。

| 结果 | 操作 |
| --- | --- |
| `in-sync` | 使用不带令牌的 `apply` 记录一致。 |
| `source-updated` | 按检查指纹应用已审阅的仅仓库改动。证明这个方向需要先前的清单。 |
| `needs-choice` 且 `local_updates_only` 为真 | 提供保存或暂缓选项。接受保存后，完成限定范围的发布。 |
| 其他 `needs-choice` | [解决差异](#resolve-differences)。 |

## 报告结果

报告发现、修改和排除的文件、检查结果以及缺失的前提。分别说明备份、回执和发布结果，指出跳过或结果未知的操作。状态无效或不受支持、资源缺失或操作失败时，保留双方工作，暂缓有依赖的步骤。设置排除项失败时，分别核对文件、回执和排除项。
