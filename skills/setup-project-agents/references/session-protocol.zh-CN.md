# 在一个会话中完成初始化

## 预检 <a id="preflight"></a>

由用户明确调用 Setup，按入口说明处理来源、项目、Agent 和 CodeGraph。维护前提不授予权限。核实私有临时存储、外部 Skill 获取、运行时准备、编写和目标写入的权限。保留已接受的源端改动，持久配置检出不纳入会话清理。

```text
python "<skill-root>/scripts/workflow.py" start --target "<target>"
```

`start` 验证并冻结已安装的 SmartKit，不从远端获取它。已声明的外部 Skill 可能需要私有临时检出。非交互式获取不使用环境中的 Git 配置、凭据助手、代理、SSH 或 askpass 状态。失败时保留诊断，解决来源、配置规范或外部输入问题后重新开始。

将 `session` 记为 `SESSION`，`generated` 记为 `GENERATED`，保留请求、`source_root`、`source_fingerprint`、版本和迁移。对照已接受的意图核对请求，从该安装目录阅读选定指南。

## 保留冻结输入

保持安装版本、请求、外部快照和仓库来源的身份及证据不变。目标证据涵盖使用的配置、归属、受管资产、当前及已记录的生成目标和 Skill 目录、Rule 和规则型 Skill 元数据、Agent 来源、原生成员及内容、Codex 声明和目标内引用，以及涉及的原生设置。

保留无关工作。Git 历史、暂存区、CodeGraph 运行时和索引、缓存、日志及未使用的文件均在冻结范围外。冻结内容有任何改动时，即使另有授权，也要[取消并重新评估](#recover)。保留其他操作正在占用的会话。

## 登记已接受的文件

遵循[蓝图验证](generated-authoring.zh-CN.md)流程。对于需要 writer 的请求，将非空的 UTF-8 共同计划保存在会话内、`GENERATED` 之外。登记前准备好输入。

```text
python "<skill-root>/scripts/workflow.py" writer-inputs --session "<SESSION>" --plan "<SESSION>/common-plan.md"
```

通过命令帮助查询字段。提供原始来源信息、完整蓝图路径和摘要，以及已有内容，包括项目自有配套文件。副本不扩大授权。证据完好时可修正计划输入。若缺少命令，保留诊断，取消会话，修复安装后重启。

对照已恢复或已暂存的字节核实单项交接结果。每个请求登记一次。使用 `--output` 逐一列出每个最终文件。完整复用已应用仓库备份中的已验收请求时，使用第一种命令。它会将按项目相对路径指定的文件暂存到 `GENERATED`，不覆盖已有工作。已暂存的输出使用第二种命令。

```text
python "<skill-root>/scripts/workflow.py" register --session "<SESSION>" --reuse --request-id "<ID>" --output "<ENTRY>" --output "<MIRROR>"
python "<skill-root>/scripts/workflow.py" register --session "<SESSION>" --request-id "<ID>" --output "<ENTRY>" --output "<MIRROR>"
```

登记会封存路径和摘要。因输入错误重试时，要求请求尚未登记、占用已释放，并已检查清理残留。登记开始后如需修改含义，取消会话并重新开始。结束前核实全部已登记的字节并完成整组检查。

## 完成一次

在应用和恢复期间独占源和目标。若 CodeGraph 因空闲退出，须在首次执行下方完成命令之前，为同一目标和宿主重新执行已获授权的准备操作。

```text
python "<skill-root>/scripts/workflow.py" finish --session "<SESSION>"
```

完成命令检查实时就绪状态、冻结输入、输出和归属。未就绪时不应用也不推进版本。仓库模式先保存生成的源文件，随后应用并验证目标已收敛。

确认一致且会话清理成功后，受保护的更新记录 `setupVersion`，保留其他 `.agents/config.json` 值。仓库模式还会更新最终条目的回执，若已选中源配置文件，则同步更新为相同字节，保持备份范围不变。核验 `source_mode: installed`、来源证据一致、清理成功和入口规定的本地成功条件。发布另行处理。

## 恢复 <a id="recover"></a>

尝试完成前，若生成受阻、检查失败、内容发生变化，或有未解决的声明、归属或摘要冲突，取消会话。

```text
python "<skill-root>/scripts/workflow.py" cancel --session "<SESSION>"
```

若取消失败，停止并原样报告错误。完成失败后保留源端工作，报告原始错误和回滚失败，检查源、目标和回执的实际状态。解决原因后再开启新会话。

- 目标回滚会尝试保护第三方编辑并恢复到执行完成命令前的状态。源端保存和运行时准备另行处理。
- 取得会话占用后，即使完成失败也会尝试清理。清理失败时保留残余会话和占用记录作为证据。不得复用或取消。只在恢复权限内移除已核实的残留。
- 准备或清理失败时保留原版本。清理后的最终更新可能跨文件系统分别失败。恢复时只还原自身写入且当前仍匹配的内容。保留冲突。
