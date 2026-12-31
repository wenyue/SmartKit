# 恢复本地配置

调用 `smartkit:maintain-project-config` 恢复选定目标和范围，遵循该流程的绑定、备份、Git 和恢复规则。恢复无须完整会话预检、Matt 上下文、自定义 Agent 评估或生成内容编写。若有必要的迁移，须另行处理。

1. **确定备份。** 使用当前检查证据，遵循用户明确选定的来源。若未指定来源，仅在用户未要求变更且有匹配的本地成功回执时沿用已有绑定。未决字段按[选择配置仓库](choose-configuration-repository.zh-CN.md)处理。复制来的绑定不授予恢复或自动同步权限。

   需要执行 `bind` 时，先通过已认证的只读证据，核实所选分支上已接受的确切仓库相对目录下存在 `manifest.json`。条目缺失、存在歧义或无法核实时停止。

2. **核对影响。** 更新并检查来源。访问或刷新失败时停止。

   ```text
   python "<maintain>" update --target "<target-root>"
   python "<maintain>" inspect --target "<target-root>"
   ```

   有差异时，按[确认配置改动](confirm-configuration-changes.zh-CN.md)对整个快照取得选择。任一侧变化时重新确认。选择保留本地时，停止应用，保留当前文件和仍存在的回执。已接受的绑定和 Git 改动继续有效。双方仍待同步，保存回仓库须另行采纳。

3. **应用并验证。** 沿用本检出已记录或已选择的 `--auto-sync` 值。只有尚未确定时才查阅[选择启动同步](choose-startup-sync.zh-CN.md)。仅有已接受的差异时才传入 `--accept-existing "<inspect-fingerprint>"`。

   ```text
   python "<maintain>" apply --target "<target-root>" --auto-sync "<on-or-off>"
   python "<maintain>" inspect --target "<target-root>"
   ```

   通过检查结果和维护 Skill 的只读 Git 检查，核验快照字节完全一致、本地回执和适用的排除规则正确。

4. **检查本机能否使用恢复后的配置。** 使用各自所有者支持的只读检查，核验本地工具、凭据和服务。报告缺失或无法核验的前置条件，不在恢复过程中安装工具、启动服务或重写快照。

   报告来源、恢复或保留的路径、启动偏好、回执、排除规则、前置检查和恢复证据。区分恢复结果与就绪状态，明确说明未执行完整设置。恢复不渲染、不记录新的成功设置版本，也不提交或发布。
