❓ **Q{question_number}** - **Apply the updates and maintenance listed above?**
A. Perform the listed actions.
B. Leave the issues unresolved and resume the original task after the remaining checks.
➡️ Choose A to address the reported issues.

<!-- zh -->

❓ **Q{question_number}** - **是否执行上述更新与维护？**：请确认上面列出的操作。
A．执行列出的操作。
B．不执行，保留未解决项，完成后续检查问题后继续原任务。
➡️ 推荐 A，以修复已报告的问题。

<!-- agent-only -->

需要用户决定的就绪问题采用相同的临时暂停机制，包括必要的项目 setup 或迁移。自动配置动作在此前的独立步骤中处理。告诉用户哪些检查发现了问题、问题的影响以及拟执行的操作。只执行获准的动作，并将用户明确暂缓的问题保留为未解决项。不要展示底层维护命令。如果用户明确拒绝或暂缓全部列出的就绪操作，不要再询问这些操作，也不要执行维护；本步骤到此结束，相关问题仍未解决。暂缓既不修复问题，也不推进项目成功完成的 setup 版本。

随插件分发的内部维护执行器位于 {maintenance_runner}。本次检查可用的动作是：{action_text}。获得授权后，将分号分隔的每一项视为独立动作，只执行用户批准的条目。动作列表为空时，不授权调用执行器；未列在这里的动作由各问题所属的工作流处理。这个随插件分发的 setup 辅助工具只执行获准的工具操作。

如果执行器报告需要人工操作，转达其指导并等待确认，不得声称已完成。当 Harness 是 Codex 且指定工具是 Codex 插件时，使用可用的 Codex 插件管理工具处理该插件；若无可用工具，引导用户使用 Codex Plugins 界面。只有获准工作及必要的人工操作或重启均经核验完成，或者用户明确选择保留剩余未解决项时，本步骤才结束。随后将控制权交回检查流程。
