# 补全项目上下文

确定维护来源后，在业务检出核实项目决策，在权威编写位置检查已有文件。通过维护流程应用仓库编辑并[确认范围扩展](confirm-configuration-changes.zh-CN.md)。完整 Setup 需要随附的 `smartkit:triage`。缺失时，报告安装不完整，暂停依赖它的工作。

## 链接已有文档

若 `docs/agents/issue-tracker.md`、`docs/agents/triage-labels.md` 和 `docs/agents/domain.md` 都是普通文件，均非符号链接，内容一致且有效，并且可以保留自定义文本和项目约定，则补齐缺失的链接。

使用已确定的根目录 `CLAUDE.md` 或 `AGENTS.md`。只依据现有文件选择时优先采用前者。两者均不存在时使用用户或项目选定的名称。Rule 索引无法决定此路径。写入前解决与维护模式的冲突。如果两个选项仍待选择，说明各自的影响。

> 要把链接放在 `<first entry>` 还是 `<second entry>`？

确认有权写入后，将三个确切路径列入入口文件第一个生效的 `## Agent skills` 章节。入口须为普通文件且不是符号链接。保留其他章节和有效文本。核验链接并报告入口和新增内容。

## 处理实质改动

项目决策缺失、冲突或需要实质编辑时，直接遵循随包提供的完整 `<skill-root>/../setup-matt-pocock-skills/references/project-context.md`。提供权威路径和分诊配置。按其顺序询问未决问题，写入前针对确切路径和内容取得所需的草稿确认。资源缺失或写入被拒时，上下文仍待补全。
