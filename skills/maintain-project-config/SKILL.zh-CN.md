---
name: maintain-project-config
description: 维护项目 Agent 配置。适用于检查或更改维护绑定、编辑和验证本地配置、保存或恢复备份、运行已启用的启动同步，以及处理 Setup 或 OpenWiki 请求的配置操作。
---

# 维护项目配置

只在用户或调用方授权范围内执行所请求的操作。沿用已确定的选择和仍然有效的证据。完整 Setup 自行安排先改源端的顺序，初始化会替换现有配置时须先取得用户的替换决定。

将 `<maintain>` 解析为已加载插件的 `skills/maintain-project-config/scripts/maintain.py`。通过 `python "<maintain>" --help` 和子命令帮助查询选项，通过同一插件的 `setup-assets/catalog/project-config.schema.json` 查询配置声明。

将 `<target-root>` 指向业务项目。从主检出准备的配置在任务工作树中只读。只有获授权的负责人可以维护这份配置，目标须为主检出中相对路径相同的项目。链接不会重定向命令，也不授予权限。写入期间须独占源和目标。

| 任务 | 入口 |
| --- | --- |
| 检查或编辑项目文件 | [本地验证](#edit-and-verify-in-the-project)，即使无法访问备份也可检查。 |
| 关联项目或切换来源 | [绑定](#inspect-or-choose-a-binding)和 [Git 处理方式](#complete-contents-and-git-treatment)。 |
| 将备份恢复到此检出 | [恢复](#restore-an-explicitly-chosen-backup)，包括如何保留宿主设置。 |
| 备份已验证的改动 | [保存](#save-verified-configuration)或[发布已验证的范围](#publish-or-retry-the-verified-scope)。 |
| 已启用启动同步或收到 Wiki 请求 | [启动同步](#synchronize-on-enabled-startup)或 [Git 根目录的 OpenWiki](#prepare-and-save-the-git-root-openwiki)。 |

报告检查发现、改动或排除的文件、验证结果和尚未满足的前提。分别说明备份、本地回执和发布结果，指出未执行或结果未知的操作。失败或资源缺失时，保留双方工作，只暂停依赖这些结果的步骤。

## 恢复明确选定的备份 <a id="restore-an-explicitly-chosen-backup"></a>

1. 确认来源。明确要求恢复时，只有本地回执匹配且记录成功，才能复用[绑定](#inspect-or-choose-a-binding)。否则，在绑定前核实用户选定的仓库、分支和已有条目。建立访问条件后，运行 `python "<maintain>" update --target "<target-root>"` 刷新源。
2. [选择范围](#host-settings-in-repository-mode)并检查。使用[项目自有忽略规则](#use-the-projects-own-git-ignore-rules)时，检查和应用命令都须加上对应选项。
3. [解决差异](#choose-between-differing-copies)并应用已接受的范围。即使文件一致，也要用 `apply` 记录一致状态。需要设置当前检出的启动同步偏好时，加上 `--auto-sync on` 或 `--auto-sync off`。
4. 重新检查，核实恢复的文件字节、排除项、回执、[Git 处理方式](#complete-contents-and-git-treatment)和本机前提。设置排除项失败时，分别核对文件、回执和排除项。仅恢复的任务至此结束。渲染、保存本地改动和完整 Setup 都是独立操作。即使恢复的版本标记已是当前版本，仍须通过完整 Setup 建立初始归属。

### 仓库模式下的宿主设置 <a id="host-settings-in-repository-mode"></a>

用户选择保留本机设置时，用 `--host-settings keep` 让双向同步和 Setup 渲染都保留以下三个文件的原状。核实 `excluded_paths` 中列出了 `.codex/config.toml`、`.codex/rules/setup-project-agents.rules` 和 `.cursor/cli.json`。其余选定文件仍在范围内。执行有依赖的写入前，解决声明或归属冲突。

使用 `--host-settings sync` 按正常选择范围纳入宿主设置。应用时沿用检查时的选择。只有应用成功后，才会在此检出的回执中记录该选择。省略选项时沿用回执中的选择，默认值为 `sync`。单独运行 `apply` 无法切换范围。此选择不会修改源清单。只报告实际同步范围内的一致性，后续保存和启动同步也一样。

```text
python "<maintain>" inspect --target "<target-root>" --host-settings keep
python "<maintain>" apply --target "<target-root>" --host-settings keep --accept-existing "<inspect-fingerprint>"
```

### 在有差异的副本间选择 <a id="choose-between-differing-copies"></a>

展示确切的新增、覆盖和删除，包括二进制差异。只提供已获准且受支持的方向。就已审阅的影响取得选择，影响变化时重新取得选择。

- **恢复**时，使用 `apply --accept-existing` 和已审阅的检查指纹。只有选定范围内没有差异时才省略令牌。
- **保存**已审阅的本地改动时，走[带保护的采纳流程](#existing-entry)或 [Wiki 流程](#prepare-and-save-the-git-root-openwiki)。拟选的范围在应用前不影响采纳。
- 随时可**暂缓**。保留双方副本和回执，暂停受影响的同步，直到差异解决。

## 检查或选择绑定 <a id="inspect-or-choose-a-binding"></a>

`inspect` 仅读取本地状态，不获取远端更新。除切换绑定或选择[恢复源](#restore-an-explicitly-chosen-backup)外，沿用有效绑定。模式未定时，用用户的语言一并呈现三种选择。旧绑定或文件级备份范围须经 Setup 迁移后才能进行常规维护。

```text
python "<maintain>" inspect --target "<target-root>"
```

| 模式 | 存储值 | 配置保存在何处 |
| --- | --- | --- |
| 项目共享 | `local` | 保存在项目中，通过业务 Git 共享。 |
| 仅本机 | `local-only` | 保存在项目中，使用本地 Git 排除。 |
| 独立配置仓库 | `repository` | 保存在项目中并使用本地排除，另备份到个人所有的 GitHub 仓库。 |

仅在切换已获同意且待处理差异已解决时使用 `--replace-binding`，差异也包括嵌套项目负责的 Git 根目录 Wiki。保留已有条目和工作。父仓排除规则须保持不变时，参见[项目自有忽略规则](#use-the-projects-own-git-ignore-rules)。

```text
python "<maintain>" bind --target "<target-root>" --mode local
python "<maintain>" bind --target "<target-root>" --mode local-only
python "<maintain>" bind --target "<target-root>" --mode repository --repository "<repository>" --branch "<branch>" --entry-directory "<relative-directory>"
```

`repository` 模式使用在所选 GitHub 或 GitHub Enterprise 主机上以个人所有者身份认证的 Git 和 `gh`。github.com 使用 `owner/repository`，也可使用不含凭据的 HTTPS URL。无论仓库可见性如何，常规 `bind`、`publish` 和 `wiki publish` 都核验身份和个人所有权。`update` 核验检出和获取结果。所有权存疑时另行核实。

核实仓库、分支和确切的仓库相对目录 `--entry-directory`（`maintenance.entryDirectory`）。不得按项目身份推测目录。首次克隆时在选定的远端分支核实 `manifest.json` 是普通文件。已有持久检出时，按刷新后的状态核实，包括已接受但未发布的改动。备份中的 `.agents/config.json` 必须与绑定一致。缺少清单时常规绑定停止。只有获准[首次导入](#initial-import)时，才对新空目录使用 `--initialize-entry`。

仅在明确获准后创建缺失的仓库。默认用 `bind --create-repository` 创建私有仓库。单独创建仓库不会导入文件。明确获准创建公开仓库时，先核实 `gh api --hostname "<host>" user --jq .login` 返回的账号与选定的所有者一致。运行 `gh repo create "<owner>/<repository>" --public`，仅为这条命令将 `GH_HOST` 设为选定主机，不推送任何内容。在该主机上核实新仓库的身份、所有者和公开状态后，执行绑定，省略 `--create-repository`。

### 完整内容和 Git 处理 <a id="complete-contents-and-git-treatment"></a>

`manifest.json` 通过相对于目标的 `files` 和递归 `directories` 选择存入 `files/` 的内容，范围独立于锁和 `ruleEntry`。按完整目录和根目录独立文件备份。先分开共享与个人内容。例如，选择 `.github/agents/` 和 `.github/instructions/` 时不包含工作流。Git 快照不保留空目录。同步回执和 SmartKit 所有权锁不进入备份。

审阅范围内的完整内容，包括原生设置、MCP 文件、`.agents/config.json`、凭据和机器路径。[实际范围](#host-settings-in-repository-mode)内的文件按整份复制。机密存入凭据设施。保留并报告不可读或不受支持的状态，包括带版本的清单和回执。

个人模式使用 Git `info/exclude` 中对应范围的排除块，覆盖相同路径及所选目录日后新增的文件。切换到项目共享时只移除该块。保留共享忽略文件和已跟踪路径。即使暂缓同步，也要检查目标，报告已跟踪的文件或遗漏的排除项。检查和 `--check` 保持排除规则不变。

同一仓库相对路径的各工作树共用排除规则。命令实际修改共享排除规则时会检查相关工作树，无须人工逐个排查。范围冲突或明确要求纳入的规则会阻止受影响的写入。报告冲突并保留其他工作树原状。操作成功也不会迁移其他工作树的链接、记录或副本。

```text
git -C "<target-root>" --literal-pathspecs ls-files -- "<configuration-path>"
git -C "<target-root>" check-ignore -v -- "<configuration-path>"
```

### 使用项目自身的 Git 忽略规则 <a id="use-the-projects-own-git-ignore-rules"></a>

在每条适用命令上显式指定 `--project-gitignore`。它只检查目标，保持 Git 排除和 `.gitignore` 不变，也不存入绑定。不带选项的 `apply` 和启动同步使用常规排除机制。渲染、完整 Setup 和发布均不使用此选项。

从 `local-only` 切换时，先处理已有回执，并在已核验过的本地检出中确认仓库、分支和已有条目。绑定会在事务前和事务内检查备份和生效规则。此操作只更改本地绑定，不获取更新、创建仓库或条目、导入、恢复、写入源或回执，也不更改父仓的 Git 或 Wiki 状态。

```text
python "<maintain>" bind --target "<target-root>" --mode repository --repository "<repository>" --branch "<branch>" --entry-directory "<relative-directory>" --replace-binding --project-gitignore
```

已有配置仓绑定时，检查和应用都使用同一选项。

```text
python "<maintain>" inspect --target "<target-root>" --project-gitignore
python "<maintain>" apply --target "<target-root>" --project-gitignore
```

只认项目根目录 `.gitignore` 中实际生效的规则。该文件不纳入备份。规则有遗漏时，先审阅文件，获准后只在相应已有分组中补齐整目录或根目录独立文件规则。不得追加生成的规则块或修改父仓。编辑后重新检查。应用前先解决已跟踪路径、反向纳入规则或退出原范围的路径，不得为通过检查而取消跟踪。

`apply` 会复核覆盖范围并按常规写入回执。有已接受的差异时，还须通过 `--accept-existing` 传入已审阅的检查指纹。

## 在项目中编辑和验证 <a id="edit-and-verify-in-the-project"></a>

以项目实际文件和证据为准。修改 Rule 或 Skill 时，把这些文件作为候选交给 `smartkit:write-rules-and-skills`。运行适用检查。已有配置使用 `sync-project`。仅处理 `ruleEntry` 指定文件（`AGENTS.md` 或 `AGENTS.local.md`）中生成的 Project rules 部分时，使用 `sync-project-rules`。

```text
python "<maintain>" sync-project --target "<target-root>" --check
python "<maintain>" sync-project-rules --target "<target-root>" --check
```

即使备份有差异或不可用，两条命令仍检查本地输入和适用的归属。通过只表明所请求的本地范围符合预期。若需渲染已获准修复的差异，去掉 `--check` 再次执行所选命令。仓库模式下写入要求备份可读且一致。较广的同步还会在摘要与记录一致时退役插件原先拥有的 Codex 验证代理。保存前验证输出。必要的渲染或验证受阻时，保留编辑并暂缓保存。

## 保存已验证的配置 <a id="save-verified-configuration"></a>

完成适用验证后，[建立或复用绑定](#inspect-or-choose-a-binding)。两种本地模式均以核对 [Git 处理方式](#complete-contents-and-git-treatment)结束。已授权的仓库保存包含限定范围的提交和正常推送，用户要求本地结果时除外。直至发布都沿用同一绑定、持久源检出和已接受工作的证据。

### 首次导入 <a id="initial-import"></a>

首次绑定并导入前，审阅和验证所选文件的完整内容。之后选择 `keep` 无法撤销导入。重复使用 `--file` 选择相对于目标的完整目录或根目录独立文件，也可以审阅实际默认范围。选中 `.agents/` 时，备份中包含绑定后的配置。核实绑定结果。保留精确的导入路径及清单，以便使用 `--path` 发布。文件一致后记录一致状态。绑定失败时源检出可能已保存部分工作，应与业务项目的状态分别报告。

### 已有条目 <a id="existing-entry"></a>

满足[仓库访问条件](#inspect-or-choose-a-binding)后，刷新并执行只读 `reconcile`，或复用当前绑定仍有效的证据。本地编辑与传入更新不重叠时，`update` 可以快进。刷新失败时保留冲突现场，停止备份。

```text
python "<maintain>" update --target "<target-root>"
python "<maintain>" reconcile --target "<target-root>"
```

把 `source_fingerprint` 和 `scope` 与可靠的早期观察比较。`local_updates_only` 为真且无相反证据时，保存已获授权且已验证的文件。上游条目有变化或方向不明时，先[解决差异](#choose-between-differing-copies)。文件和范围均已一致时跳过采纳。

用当前检查的 `fingerprint` 保护精确选定且存在差异的文件。核实完整内容仍与审阅过的版本一致。检查影响备份路径和清单的已暂存、未暂存、未跟踪及待推送改动。可能覆盖任务范围外的待处理工作时暂缓保存。实际范围变化需要获得接受，包括会删除清单声明的删除操作。采纳可能重写清单而保持其选择。不得将已排除的宿主设置纳入扩展范围。其他路径超出检查范围时，须先接受扩展，并核实本地文件已审阅且保持稳定，以及源端目标位置，之后才能在未使用指纹保护的情况下按精确路径采纳。

保留 `adopt` 结果供发布。

```text
python "<maintain>" adopt --target "<target-root>" --accept-existing "<inspect-fingerprint>" --file ".agents/rules/project.md" > "<adoption-result.json>"
```

有权采纳**全部**已证实仅本地变更时，也可以先审阅完整选择，再按带指纹的计划执行。显式执行 `adopt --all` 会刷新整个实际范围并移除缺失文件的声明。仅在整个刷新范围都已获授权时使用。

```text
python "<maintain>" reconcile --target "<target-root>" --adopt-local
python "<maintain>" reconcile --target "<target-root>" --adopt-local --accept-plan "<plan-fingerprint>"
```

### 记录一致状态

实际范围内的文件一致后，不带差异令牌，在 `.agents/project-config-sync.json` 中记录一致状态。仍有差异时，保留双方内容，解决后再发布。

```text
python "<maintain>" apply --target "<target-root>"
```

### 发布或重试已验证的范围 <a id="publish-or-retry-the-verified-scope"></a>

每次执行 `publish` 或 `wiki publish` 前，包括重试时，都用 `gh api --hostname "<host>" "repos/<owner>/<repository>"` 查询所绑定仓库当前的可见性。无法确定可见性时暂缓发布。如果仓库公开，提醒用户，所选文件的全部内容、Git 历史和随附的 OpenWiki 内容都可能泄露敏感信息。绑定本身不授予发布权限。已有授权涵盖此次推送时，沿用该授权。

完成必要检查、确认一致并建立仓库访问条件后，用 `--plan` 传入已接受的采纳 JSON，或用 `--path` 逐个指定已接受的仓库相对路径。包括本次操作负责的导入内容、清单改动和删除。请求只包含相关 Git 工作。保存时可能没有新内容需要发布。命令会检查计划摘要、确切范围、两侧一致和远端结果。

```text
python "<maintain>" publish --target "<target-root>" --plan "<adoption-result.json>" --message "Update project configuration"
python "<maintain>" publish --target "<target-root>" --path "<entry-directory>/files/.cursor/mcp.json" --message "Update project configuration"
python "<maintain>" publish --target "<target-root>" --commit "<verified-commit>"
```

失败时保留已有提交，重新验证钩子改写的内容。只有当前源、目标和远端证据都支持时，才重试已核验的提交。将已接受的 `--plan` 与 `--commit` 一起保留。Wiki 范围使用 `wiki publish`。

## 执行已启用的启动同步 <a id="synchronize-on-enabled-startup"></a>

启动同步默认关闭。已启用且绑定有效、回执匹配的检出先运行 `update`，再运行只读 `reconcile`。根据结果选择下一步。

| 刷新后的证据 | 动作 |
| --- | --- |
| `in-sync` | 运行不带令牌的 `apply` 记录一致。 |
| `source-updated` 且已证实只有仓库发生变化 | 使用确切的检查指纹应用审阅过的差异。缺少早期清单的旧回执无法证明这个方向。 |
| `needs-choice` 且 `local_updates_only` 为真 | 询问保存还是暂缓。接受保存时，按审阅过的选择执行精确备份和发布。 |
| 其他 `needs-choice` | [审阅差异并取得选择](#choose-between-differing-copies)。 |

报告无效的已启用状态。刷新失败或暂缓同步时，保留文件和回执。

## 准备和保存 Git 根目录的 OpenWiki <a id="prepare-and-save-the-git-root-openwiki"></a>

以已绑定项目为目标，确认有权写入其 Git 根目录。进行中的 Wiki 任务须先在责任方工作树中完成。Git 根目录有独立绑定时，由根项目负责 Wiki。嵌套操作被拒时，保留嵌套绑定、文件和备份，指明负责的根项目和所需权限。

两种本地模式下，`wiki prepare` 完成 Git 处理，维护至此结束。仓库模式下，准备或规划保存前，须满足[访问条件](#inspect-or-choose-a-binding)且已有仍有效的成功 `update` 结果。

如果 `wiki prepare` 返回 `needs-choice`，[审阅确切差异](#choose-between-differing-copies)。始终允许暂缓，暂缓时准备仍待完成。仅恢复的任务只允许应用备份这一种写入。其他任务根据快照类型提供已获授权的写入选项。

| 快照 | 可选写入 |
| --- | --- |
| Git 根项目，普通快照 | 使用仍有效的 `reconcile` 结果。结果为 `source-updated` 时，提供应用备份的选项。结果为 `needs-choice` 且 `local_updates_only` 为真时，提供[带保护的采纳](#existing-entry)选项。双方均有变化或方向不明时，提供两种写入中受支持的选项。 |
| 嵌套项目，`<entry-directory>/wiki/` | 提供应用备份的选项。只有通过下述嵌套检查后才能提供保存选项。 |

提供或执行任何嵌套保存前，须对精确选定的范围成功运行 `wiki save` 预览。已有快照时，核实 Git 根目录的 `.agents/openwiki-config-sync.json` 回执与绑定和备份源相符，以便预览确认备份未变。没有回执时，`source_changed_since_sync` 也可能为假。首次保存时，确认刷新后的源中确实没有该快照。

用已接受的检查指纹应用。准备阶段选择保存时，保存后确认两侧一致，再次运行 `wiki prepare`。Wiki 已完成时，先验证 Wiki，再审阅 `openwiki/`、`.openwikiignore` 以及明确选定的 Git 根目录 `AGENTS.md` 或 `CLAUDE.md` 的计划，随后按相同选择和已审阅的计划指纹保存。仅[发布](#publish-or-retry-the-verified-scope)已验证的范围。

```text
python "<maintain>" wiki prepare --target "<target-root>"
python "<maintain>" wiki prepare --target "<target-root>" --accept-existing "<inspect-fingerprint>"
python "<maintain>" wiki save --target "<target-root>" > "<wiki-plan.json>"
python "<maintain>" wiki save --target "<target-root>" --accept-plan "<plan-fingerprint>"
python "<maintain>" wiki publish --target "<target-root>" --plan "<wiki-plan.json>" --message "Back up OpenWiki"
```

方向未确定或保存被拒绝时，保留 Wiki 和已有备份工作。中断后，将已保存的内容与计划核对，必要时用 `wiki prepare` 记录一致状态。报告 Wiki 的实际保存和发布结果。
