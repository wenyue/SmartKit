# WenYue SmartKit

[English](README.md) | 简体中文

WenYue SmartKit 是适用于 Codex、Cursor、GitHub Copilot 和 Qoder 的插件，提供可复用的 AI 编程工作流和统一的项目规范，帮助团队配置和维护编程助手。支持 Windows 和 Linux。

## Skill 一览

包含 SmartKit 工作流、Matt Pocock 技能集、ponytail 系列、Diagram Design 和 OpenWiki。各组按用途组织，方便按当前任务查找所需 Skill。

### 必须由用户手动调用

需要明确说出 Skill 名称，助手不会自行选用。

| Skill | 出处 | 用途与使用时机 |
| --- | --- | --- |
| `grill-me` | [Matt Pocock](https://github.com/mattpocock/skills) | 通过深入追问梳理计划或设计，找出尚未明确的决定。 |
| `what-changes` | [SmartKit](https://github.com/wenyue/SmartKit) | 以只读范围报告核对累积的预期修改，待未决选择明确后，再询问是否开始实施。 |
| `judge` | [SmartKit](https://github.com/wenyue/SmartKit) | 用通俗的话判断一个说法是否成立、一项操作会有什么影响，或几个方案该选哪个。 |
| `to-spec` | [Matt Pocock](https://github.com/mattpocock/skills) | 将已讨论的内容整理成规格，发布到项目任务跟踪器。 |
| `to-tickets` | [Matt Pocock](https://github.com/mattpocock/skills) | 将计划或规格拆成可逐步交付的工单，并声明依赖关系。 |
| `review-for-humans` | [SmartKit](https://github.com/wenyue/SmartKit) | 按文件用简单例子和有依据的评价解释用户提供的修改，分组展示，便于人类 reviewer 阅读并继续审核。 |
| `collect-todos` | [SmartKit](https://github.com/wenyue/SmartKit) | 将暂缓任务保存到项目配置的任务跟踪器，并报告收集了哪些待办；需要记录旁支任务并继续当前主任务时使用。 |
| `handoff` | [Matt Pocock](https://github.com/mattpocock/skills) | 将当前对话整理成交接文档，供另一个 Agent 或后续会话继续工作。 |
| `retro` | [Matt Pocock](https://github.com/mattpocock/skills) | 复盘编码会话，提出 Agent 工作环境改进建议。 |
| `ask-matt` | [Matt Pocock](https://github.com/mattpocock/skills) | 根据当前情况推荐适合的 Skill 或工作流；不知道该选哪个时使用。 |
| `wait-what` | [Matt Pocock](https://github.com/mattpocock/skills) | 让助手重新解释上一条回答；说明难以理解时使用。 |
| `teach` | [Matt Pocock](https://github.com/mattpocock/skills) | 结合当前工作区学习一个技能或概念。 |
| `triage` | [Matt Pocock](https://github.com/mattpocock/skills) | 对 Issue 和外部 PR 分类、核实并整理成 Agent 可执行的任务说明。 |
| `grill-with-docs` | [Matt Pocock](https://github.com/mattpocock/skills) | 通过追问梳理设计，同时记录架构决策和领域术语。 |
| `improve-codebase-architecture` | [Matt Pocock](https://github.com/mattpocock/skills) | 扫描代码库中的结构改进机会，展示可视化报告，并深入讨论选中的目标。 |
| `to-questionnaire` | [Matt Pocock](https://github.com/mattpocock/skills) | 将尚不能回答的决策整理成问卷，供其他人补充信息。 |
| `wayfinder` | [Matt Pocock](https://github.com/mattpocock/skills) | 将跨多个会话的大型工作整理成决策工单地图，逐项明确实施路径。 |
| `setup-project-agents` | [SmartKit](https://github.com/wenyue/SmartKit) | 根据本地状态给出建议，初始化或升级项目 Agent 配置，或从配置仓库更新／恢复本地配置。 |
| `setup-matt-pocock-skills` | [Matt Pocock](https://github.com/mattpocock/skills) | 配置任务跟踪器、分诊标签和领域文档布局；首次使用 Matt Pocock 工程技能前运行。 |
| `diagnose-agent-session` | [SmartKit](https://github.com/wenyue/SmartKit) | 查看当前或指定会话的 token 用量、工具活动和估算费用。 |

### 用户可主动调用的任务 Skill

针对一项具体任务使用。用户可以明确指定 Skill 名称，助手也可以在任务匹配时自行选用。

| Skill | 出处 | 用途与使用时机 |
| --- | --- | --- |
| `maintain-project-config` | [SmartKit](https://github.com/wenyue/SmartKit) | 维护项目共享、仅本机保存，或通过独立配置仓库同步的项目 Agent 配置。 |
| `openwiki` | [OpenWiki](https://github.com/langchain-ai/openwiki) | 检索项目知识，或根据源码与测试生成、更新英文 Wiki。 |
| `research` | [Matt Pocock](https://github.com/mattpocock/skills) | 对照可信的一手资料调查问题，将结论保存为仓库中的 Markdown 文档。 |
| `diagram-design` | [Diagram Design](https://github.com/cathrynlavery/diagram-design) | 绘制架构图、流程图等 HTML/SVG 图解，支持 PNG 导出和已有图表导入；未配置或指定品牌时直接使用默认样式。 |
| `prototype` | [Matt Pocock](https://github.com/mattpocock/skills) | 构建可丢弃的原型，验证设计、状态模型或界面是否可行。 |
| `diagnosing-bugs` | [Matt Pocock](https://github.com/mattpocock/skills) | 逐步诊断故障或性能回退，找到原因并验证修复。 |
| `implement` | [SmartKit](https://github.com/wenyue/SmartKit) | 没有明确适用的专门流程 Skill 时，执行并验证用户交办的任务。 |
| `tdd` | [Matt Pocock](https://github.com/mattpocock/skills) | 按“先写失败测试，再实现，再重构”的方式开发功能或修复问题。 |
| `refactor-code` | [SmartKit](https://github.com/wenyue/SmartKit) | 在保持行为不变的前提下改善一个具体代码目标的结构；该目标存在明确结构问题时使用。 |
| `ponytail-audit` | [ponytail](https://github.com/DietrichGebert/ponytail) | 审计代码库的缺陷、安全与负载风险、测试缺口、性能和复杂度；按重要性报告发现，不直接修改代码。 |
| `ponytail-debt` | [ponytail](https://github.com/DietrichGebert/ponytail) | 将 `shortcut:` 和旧 `ponytail:` 注释汇总成包含限制、重审触发条件与升级路径的技术债清单；获得授权后才保存文件。 |
| `pr` | [Matt Pocock](https://github.com/mattpocock/skills) | 撰写 PR 正文，说明变更、验证证据和合并风险。 |
| `cleanup-worktree` | [SmartKit](https://github.com/wenyue/SmartKit) | 评估一个或全部关联工作树，清理已交付或目标已过期的工作，并将其余修改送入 PR 审查。 |
| `write-rules-and-skills` | [SmartKit](https://github.com/wenyue/SmartKit) | 编写和维护 Agent Rule 与 Skill。 |
| `wizard` | [Matt Pocock](https://github.com/mattpocock/skills) | 为只能由人完成的配置步骤生成交互式 Bash 向导，例如凭证、CI 密钥或迁移切换。 |

### 一般由 Agent 自动调用

Agent 通常会在工作过程中自行选用这些辅助 Skill。用户也可以明确指定；此类只在一览中列出，不设置独立用法章节。

| Skill | 出处 | 用途与使用时机 |
| --- | --- | --- |
| `ponytail` | [ponytail](https://github.com/DietrichGebert/ponytail) | 编码时优先选择满足需求的最简单方案，减少不必要的抽象、依赖和代码。 |
| `ponytail-review` | [ponytail](https://github.com/DietrichGebert/ponytail) | 审查改动的正确性、安全、负载、测试、性能与复杂度；项目标准和 Spec 符合性检查使用 `code-review`。 |
| `code-review` | [Matt Pocock](https://github.com/mattpocock/skills) | 审查相对指定提交、分支或标签的修改，同时核对项目规范与需求规格。 |
| `grilling` | [Matt Pocock](https://github.com/mattpocock/skills) | 深入追问并检验计划、决定或想法，找出薄弱环节。 |
| `rename-code` | [SmartKit](https://github.com/wenyue/SmartKit) | 重命名一个符号或受 Git 跟踪的路径，并更新其实际引用；需要精确完成仓库内的重命名时使用。 |
| `create-worktree` | [SmartKit](https://github.com/wenyue/SmartKit) | 准备隔离的 Git worktree；并行工作或需要保护当前检出目录中的改动时使用。 |
| `finish-worktree` | [SmartKit](https://github.com/wenyue/SmartKit) | 通过创建 PR、本地快进合并，或将修改转移到另一个 checkout 供审查，交接关联工作树中的成果。 |
| `codebase-design` | [Matt Pocock](https://github.com/mattpocock/skills) | 梳理模块接口与职责，改善封装、可测试性和代码导航。 |
| `domain-modeling` | [Matt Pocock](https://github.com/mattpocock/skills) | 明确领域术语、维护术语表并记录架构决策。 |
| `writing-for-agents` | [Matt Pocock](https://github.com/mattpocock/skills) | 编写或修改面向 Agent 的文档，使指令、边界和行动条件清晰可执行。 |
| `rule-markdown-writing` | [SmartKit](https://github.com/wenyue/SmartKit) | 编写适用于多种语言的 Markdown 回复、报告和模板，提供中文 Markdown 检查脚本。 |
| `rule-chinese-writing` | [SmartKit](https://github.com/wenyue/SmartKit) | 撰写或审校中文时，选用合适的术语和标点，处理好中西文混排时的间距。 |
| `cross-session-communication` | [SmartKit](https://github.com/wenyue/SmartKit) | 协调 Agent 会话间的消息，保留用户意图、授权边界与证据，不阻塞独立工作。 |

## SmartKit Skill 用法

以下只展开前两类中来源为 SmartKit 的 Skill，并按一览中的出现顺序排列。在消息中明确写出 Skill 名称即可调用，下面的例子可供参考。必须手动调用的 Skill 需要用户明确指定；用户可主动调用的任务 Skill 也可以由助手自动选用。

### `what-changes`

手动调用此 Skill，在实施前核对累积的修改。它会只读整理当前目标、排除项、未决选择和计划修改的文件。未决选择明确后，再询问是否开始实施。

例子：“用 `what-changes` 核对这次对话中累积的修改，暂不实施。”

### `judge`

手动调用 `judge`，可以得到独立的只读判断。问一个说法，它会核实依据。问一项操作，它会说明是否合适、做了会怎样。需要在几个方案中选择时，它会给出建议并解释取舍。

“`/judge` 删除这个文件”是在问能不能删、删了会影响什么。“`/judge` 该删掉这个文件，还是把它合并到主配置里？”则需要比较方案。

### `review-for-humans`

需要按文件理解改动，并分别判断改动是否合理、实现是否优雅时，手动调用。可以指定 PR、分支或文件。审查 PR 时，默认跳过当前 GitHub 查看者标为已查看的文件；审查本地改动或未指定范围时，只审查相对暂存区的未暂存改动。可以明确要求包含已查看的 PR 文件或已暂存的本地改动。它跳过测试文件，分组展示完整文件；可以要求继续展示下一组，也可以按编号选择修复问题或优化建议。

例子：“用 `review-for-humans` 解释我未暂存的改动。”随后：“修复第 2 项，然后继续。”

### `collect-todos`

需要将选定的暂缓任务保存到项目声明的任务跟踪器，再回到主任务时，手动调用。它会检查已有记录，报告经验证的链接。先配置项目的任务跟踪器；缺少配置时，Skill 不会自行改用其他存储位置。

例子：“用 `collect-todos` 记录刚才讨论的缓存清理，留待以后处理，然后继续修复登录问题。”

### `setup-project-agents`

手动调用此 Skill 来初始化或升级项目 Agent 配置，或从配置仓库更新／恢复本地配置。可以明确说明需要的操作，也可以让它先只读检查本地状态，给出建议后再由你选择：

| 本地状态 | 建议 |
| --- | --- |
| 受管理配置可用，包括新 checkout 中的可用配置 | 应用必要迁移。具有已确认备份时，也可选择从仓库恢复。 |
| 配置不存在或不可用，且有已确认备份 | 从配置仓库恢复本地配置。 |
| 配置不存在或不可用，没有已知备份，且不存在尚未解决的来源证据问题 | 初始化配置。继续前仍可指定已有备份。 |
| 尚无法评估本地配置，或配置不存在／不可用且备份来源尚未确定 | 仅澄清作出该建议所需的缺失证据；证据不可用不代表没有备份。 |

已初始化的项目没有待迁移项时，Setup 跳过配置重新生成，并检查仓库是否还需要生成第一版 OpenWiki。

完整 setup 会检查项目 Rule、Skill、自定义 Agent 和 MCP 映射，补齐缺失的任务跟踪器、分诊标签和领域上下文，并准备本地 CodeGraph。配置就绪后，如果仓库缺少 OpenWiki，Setup 会自动生成。首次 setup 确定配置的存放方式，可随项目共享、仅保留在本机或备份到独立私有仓库。已有选择会沿用。只需要本地同步或更新 Rule 索引时，明确限定范围。

“从配置仓库更新或恢复本地配置”按单一方向应用快照：**配置仓库 → 当前项目**。它既适用于新 checkout，也适用于已有项目。在选定备份范围内，文件可能被新增、覆盖或删除；应用前由你选择是否接受实际差异。将本地修改保存回仓库是独立操作。恢复后会检查本地前置条件，不重新生成配置、准备服务或发布来源变更，也不代表完整 setup 已完成。启动自动同步可选，默认关闭。会话启动不会发现缺失配置或询问是否恢复。

例子：“用 `setup-project-agents` 升级这个仓库的 Agent 配置。”或者：“用 `setup-project-agents` 从我的配置仓库恢复本地配置。”

### `diagnose-agent-session`

调用 `$smartkit:diagnose-agent-session` 可以调查一次会话。诊断当前 Codex 会话时，可省略客户端和会话 ID。诊断其他会话时，请同时提供这两项。报告会解释诊断结论，并指出用量、工具活动和费用数据中的缺口。

例子：“用 `diagnose-agent-session` 查看 Codex 会话 `<session-id>` 中哪些工具调用失败了。”

### `maintain-project-config`

用户可以直接要求检查、修改、备份或恢复项目的 Agent 配置，助手会按任务选用此 Skill。日常修改先在业务项目中验证。使用个人配置仓库时，按所选范围保存并推送。

例子：“帮我更新这个项目的 Rules，验证后把这次的改动备份到我的配置仓库。”

### `implement`

可以直接交办任务，也可以提供工单或规格。有明确适用的专门流程 Skill 时，助手直接使用它。没有适用的 Skill，或不清楚该用哪一个时，就使用 `implement`。部署已有发布规程时遵循该规程，要求审查 PR 时则使用审查流程。

简单任务由助手直接完成。各部分可以独立完成和验收，且专业分工或并行执行的收益值得付出交接成本时，助手可以委派执行。两种方式都要验证最终结果。任务涉及新增、修改或删除交付物时，助手还会根据遗漏、回归等风险判断是否安排独立审查。

例如，“查一下三个测试环境各自实际运行的版本，告诉我哪些与发布清单不一致。”

### `refactor-code`

一个具体代码目标存在已知结构问题时使用。说明目标和要解决的问题；它会改善内部结构，同时保留已支持的行为和外部契约。开放式寻找架构改进机会属于另一类任务。

例子：“用 `refactor-code` 消除 `parse_record` 中重复的转义处理，保留输入顺序和错误行为。”

### `cleanup-worktree`

问「哪些工作树可以删？」会得到只读评估。要求「清理这个仓库的工作树，为剩余工作创建或更新 PR」会删除已交付或有明确证据表明目标已过期的工作，并为其余修改创建或复用 PR。PR 会说明目标、是否值得重新实现，以及是否建议合并当前版本。也可以指定单个工作树，例如在手动合并 PR 后只清理它。

### `write-rules-and-skills`

编写或修订一条可复用的 Rule 或一个 Skill 时，说明预期任务、读者和约束。默认会在英文源文件旁创建或更新简体中文镜像，并一起检查和审查。英文已定稿时，也可以指定文件，只同步译文。

例子：“用 `write-rules-and-skills` 编写一条项目 Rule，要求在替换已有导出文件前核对导出记录。”

## SmartKit 用户设置

Hook 提示默认使用英文。要使用简体中文，请在 SmartKit 的 `config.toml` 中，将 `language = "zh"` 写在第一个表头（包括 `[local_web]`）之前。也可以用 `"en"` 明确选择英文。

- Linux 和 macOS 使用 `~/.config/smartkit/config.toml`。如果 `$XDG_CONFIG_HOME` 是绝对路径，则使用 `$XDG_CONFIG_HOME/smartkit/config.toml`。
- Windows 使用 `%LOCALAPPDATA%\smartkit\config.toml`。

要更改会话诊断目录或项目配置仓库目录，请取消对应两行的注释并填入绝对路径。省略的设置沿用默认目录。

```toml
language = "zh"

# [session_diagnostics]
# state_dir = "/absolute/path/to/diagnostics"

# [project_config]
# home = "/absolute/path/to/project-config"
```

### 自动轮次用量提醒

已完成的一轮用量超过 2000 万 token 时，Codex 和 Qoder CLI 会显示一次用量摘要，GitHub Copilot CLI 会在时间线中显示摘要。Cursor 会保留可用的轮次计数，供手动诊断时查阅。

## 第三方 Skills 与工具

### 随插件提供的 Skills

SmartKit 收录了以下项目的部分 Skills，并作了适配。它们随插件一起安装；具体 Skill 及其出处见上方一览。

| 来源 | 侧重点 | 许可证 |
| --- | --- | --- |
| [Matt Pocock Skills](https://github.com/mattpocock/skills) | 计划、规格、实现、研究与审查工作流。 | [MIT](licenses/mattpocock-skills-LICENSE.txt) |
| [ponytail](https://github.com/DietrichGebert/ponytail) | 简洁的编码方案、改动审查、代码库审计与技术债跟踪。 | [MIT](licenses/DietrichGebert-ponytail-LICENSE.txt) |
| [Diagram Design](https://github.com/cathrynlavery/diagram-design) | 品牌图解、已有图表导入，以及 HTML/SVG/PNG 输出。 | [MIT](licenses/cathrynlavery-diagram-design-LICENSE.txt) |
| [OpenWiki](https://github.com/langchain-ai/openwiki) | 生成、更新与检索项目 Wiki。 | [MIT](licenses/langchain-ai-openwiki-LICENSE.txt) |

例如：“用 `openwiki` 初始化这个项目的 Wiki”，或“根据当前源码和测试更新 Wiki”。页面以英文写在项目内的 `openwiki/`，沿用项目 Agent 配置的保存模式：随项目共享、仅本机保存，或同步到同一个独立配置仓库。现有 Rules、执行型 Skills 和 ADR 继续承担各自职责。

### 工具

SmartKit 配置或推荐以下工具。完整项目 setup 会准备当前电脑上的 CodeGraph：缺失时安装工具，初始化或同步项目索引，并验证运行中的服务。setup 需要获得这些操作的授权。已初始化的 SmartKit 项目在每次会话中都会重新检查 CodeGraph，需要处理时提醒用户。Tokscale 需单独安装。CodeGraph、Playwright 和 OpenWiki 的 MCP 配置由插件维护：会话开始时，SmartKit 会从用户级 MCP 配置中删除同名条目。

| 工具 | 用途 | 安装与使用 |
| --- | --- | --- |
| [CodeGraph](https://github.com/colbymchenry/codegraph) | 通过符号和调用关系导航已索引的代码。 | SmartKit 已初始化项目的必需工具。完整 setup 准备本机安装、索引和服务；插件提供 MCP 配置。索引数据库保留在各自的本地工作区。 |
| [Tokscale](https://github.com/junhoyeo/tokscale) | 为 `diagnose-agent-session` 提供 token 用量和费用估算证据。 | 将 `tokscale` 加入 PATH；可用诊断数据取决于客户端及其已记录的用量。 |
| [Playwright MCP](https://github.com/microsoft/playwright-mcp) | 提供浏览器自动化。 | 插件提供 MCP 配置，客户端通过 `npx` 获取并启动 `@playwright/mcp`。需要 Node.js 18 或更新版本，并将 `npx` 加入 PATH。 |
| [OpenWiki](https://github.com/langchain-ai/openwiki) | 检索与维护项目 Wiki。 | 插件提供 Skill 和固定版本的 MCP 启动配置。需要 Node.js 22.22.0 或更新版本，并将 `npx` 加入 PATH；生成过程使用编程助手的模型会话。 |

Hook 启动器在执行超过 0.2 秒时向 stderr 输出警告。计时包含 Python 前置检查和处理程序；监测保留原始输出和退出状态，不会因耗时而拦截任务。

## 安装插件

先安装你使用的编程助手和 Python 3.8 或更新版本，并将 `python` 加入 PATH，供 SmartKit Hooks 和项目配置使用。OpenWiki 需要 Node.js 22.22.0 或更新版本；Playwright MCP 需要 Node.js 18 或更新版本，两者都需要将 `npx` 加入 PATH。然后按对应步骤安装插件。

### Codex

```sh
codex plugin marketplace add wenyue/SmartKit
codex plugin add smartkit@wenyue
```

安装后，打开 Codex CLI 会话，运行 `/hooks`，审查并信任 SmartKit 的 Hooks，然后开启新会话或运行 `/clear`。也可以通过 `/plugins` 从已添加的市场中安装。参见 [Codex 插件指南](https://learn.chatgpt.com/docs/plugins)。

### Cursor

将插件克隆到 Cursor 的本地插件目录：

```sh
git clone https://github.com/wenyue/SmartKit.git "$HOME/.cursor/plugins/local/smartkit"
```

重启 Cursor 或运行 `Developer: Reload Window`，然后打开 Customize，确认插件已加载。所在组织需允许导入本地插件。通过团队市场安装的方法，参见 [Cursor 插件指南](https://cursor.com/docs/plugins)。

### GitHub Copilot CLI

```sh
copilot plugin marketplace add wenyue/SmartKit
copilot plugin install smartkit@wenyue
```

参见 [Copilot 插件安装指南](https://docs.github.com/en/copilot/how-tos/copilot-cli/customize-copilot/plugins-finding-installing)。

### Qoder

```sh
qoder plugin marketplace add wenyue/SmartKit
qoder plugin install smartkit@wenyue
```

这些命令需要 Qoder 已启用插件市场功能。参见 [Qoder 插件指南](https://docs.qoder.com/cli/plugins)。
