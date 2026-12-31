# 验证项目 Rule 和 Skill

## 评估整套内容

阅读返回的 `source_root` 下的蓝图，包括完整 Skill 目录，并阅读[工件关系](../../write-rules-and-skills/references/artifact-relationships.zh-CN.md)。SmartKit 提供共享政策和 Skill。普通 Skill 蓝图通过固定名称指定项目扩展目标。

对照业务项目证据，核对每个请求的更新重点和完整现有内容。向各自所有者核实 Wiki 中的重要说法。规划保留、修改和退役的义务、例外、职责和加载路径。共享政策归提供方，项目政策须可达，执行流程归相应 Skill。先验收生成的依赖项，再验收使用方。

纳入每个英文入口及同目录简体中文镜像，即使之前只有英文文件。为范围内新增或修订的英文 Skill 配套 Markdown 配上镜像。保留独立维护的资源。请求以外的文件在单独编写或明确迁移时添加镜像。仓库模式下，冻结输入或应用改动前，通过维护流程解决配套镜像的覆盖缺口。保留其余范围。

每个请求都需要通过当前蓝图验收。即使 `prepare-worktree-environment` 内容未变且没有脚本，也须在本项目完成蓝图规定的整个生命周期。将业务检出和冻结的 `HEAD` 与 Candidate 根目录分别提供。把完整 Setup 已涵盖的权限交给测试角色，限于选择、创建并清理一次性工作树。另行核实并传递准备操作所需的授权。测试不授予提前安装权限。

## 初始化时复用未变的请求结果

对照当前蓝图、固定内容、共同计划和项目，核验每项已验收的完整请求。复用仓库文件时，按[所有权](ownership.zh-CN.md)约定核对全部文件与已应用备份一致，包括镜像和配套文件。按整个请求复用或整组暂存。原地检查恢复的 Markdown。保留仍适用于这一确切 Candidate 的评审证据。通过 writer 补齐缺失的检查和评审，对于未变文件仅读取。回执只能证明已应用。

## 编写新增或修订的输出

从 `source_root/skills/write-rules-and-skills/SKILL.md` 调用 `smartkit:write-rules-and-skills`，遵循其同源指引，包括 `smartkit:writing-for-agents` 和[中文镜像](../../write-rules-and-skills/references/chinese-mirrors.zh-CN.md)。每个请求对应一个 Candidate。提供完整蓝图资源、固定声明、权威来源中的现有内容、应用证据及其局限、项目约束、共同计划和已验收的依赖项。

一并冻结获授权的确切路径。Rule 只包含入口和镜像。纳入范围内的全部 Skill 配套文件。初始化使用会话输入包、冻结的入口与 `mirror` 目标，以及 `GENERATED` 根目录。升级在原地编辑权威文件。渲染的适配器、交付资产和 Rule 索引仍由各自所有者负责。

针对暂存或备份中的 Candidate，将所有路径映射到业务目标，包括已删除的路径。通过 `--context-path` 传入共用该根目录且已获接受的同级路径。对照冻结的输入检查固定内容。根据该布局解析链接。若计划中的镜像或片段尚不可用，记录可达的权威回退目标。两者均无法解析时，先修正顺序或范围。

## 完成前验证

确认每个 writer 都针对确切指纹给出了 `COMPLETE`，涵盖配套文件、适用检查、评审和蓝图证据。对照实际改动、保留的指引和计划核实交接结果。核验义务、依赖顺序、双语文件对、英文发现和加载，并对照计划退役的内容检查链接和片段。镜像可用后重新检查回退链接。

将最终保留的全部生成 Markdown 一并交给所选 writer 的 `scripts/check_candidate.py` 检查。升级使用最终项目布局。初始化时，将所有确切路径的并集从 `GENERATED` 映射到项目，包括已删除的路径。若复用操作提供文件，在登记后运行，否则在登记前运行。

修正时将更新后的范围和证据交回负责的 writer。若已开始登记，先取消会话。计划变化时刷新输入包，针对修正重新取得 `COMPLETE`，再执行整组检查。保留未解决依赖项的证据。

## 原地升级 <a id="upgrade-in-place"></a>

最终预览前先由相应所有者完成修正。保留 `fingerprint`、`authoring_root`、`generation_requests`、`outputs` 和 `retired_outputs`。默认范围包含当前蓝图的英文入口、必需镜像和已记录的配套文件。需要调整选择时，在预览和完成时都用 `--output` 逐一列出所有最终路径。

```text
python "<skill-root>/scripts/workflow.py" upgrade --target "<target>"
python "<skill-root>/scripts/workflow.py" upgrade --target "<target>" --finish "<fingerprint>"
```

在两条命令之间，按上文评估和编写整套内容，通过维护流程应用备份源中的编辑，并核验完整结果。完成前确认有权获取已声明的外部 Skill。

失败时保留文件、原版本证据和预览。解决原因，重跑受影响的检查，指纹仍然有效时再重试。否则先核对已变化的输入和归属，再获取新预览。
