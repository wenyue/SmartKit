# 完成首版 OpenWiki

使用业务检出所属 Git 根目录的绝对路径。Setup 负责交接和恢复记录。`smartkit:openwiki` 负责生成和页面。`smartkit:maintain-project-config` 负责绑定、备份和发布。

## 复用或恢复

检查页面、`openwiki/.last-update.json` 和活跃的 `openwiki/.run.json`。复用已完成且可用的基线，包括独立刷新期间由 `previousLastUpdate` 证明的基线。独立工作留给原操作者继续。保留并报告归属不明的工作。

检查两个恢复位置。使用工作树 Git 目录（`git rev-parse --absolute-git-dir`）下的 `smartkit-setup-openwiki`。Git 元数据受保护时，备用位置为系统私有临时目录 `smartkit-setup-openwiki-<digest>` 下的 `recovery`。确认目录仅限当前用户访问。摘要为规范化 Git 目录绝对路径按 UTF-8 编码后的 SHA-256，不含末尾换行。核对工作树和绑定是否匹配，保留有冲突的记录。

准备阶段写入前，在恢复记录中记下目标、Git 根目录和写入权限、绑定或已接受的切换，以及已核实的来源范围。首次绑定或导入前还要记录输入摘要和预期输出。操作后核验清单、绑定和摘要。在恢复记录中保留已接受的计划、源端改动及待完成的发布。

在返回复用的 Wiki 或开始生成前，先完成已记录的常规配置工作。如果跳过了迁移，而 Wiki 工作需要首次建立绑定，按 Setup 入口处理仓库和启动选择，确定[模式](choose-maintenance-mode.zh-CN.md)，核对来源，应用已接受的改动并完成适用的发布。保留计划和可供恢复的提交。

## 补齐缺失的基线

1. 新运行通过维护流程的 `wiki prepare` 准备，以绑定的项目为目标。[解决差异](confirm-configuration-changes.zh-CN.md)。暂缓时准备仍待完成。复查受影响的输入，复用已恢复且可用的 Wiki。跳过配置工作且无就绪证据时，核实配置可用并运行 `python "<skill-root>/../../runtime/recommended-tools/codegraph_runtime.py" check --target "<target>"`。必要时按限定范围准备 CodeGraph。
2. 备份前，在原操作者的工作树中恢复归属已确认的工作。首次分派前，复查基线确实缺失并记录证据、队列状态、模式、语言和分派时间。向 OpenWiki 提供目标、根目录、绑定、准备证据、仅交付本地结果的限制和 Setup 对恢复记录的归属。取得运行 ID 后补记。
3. 备份前，确认当前工作树中已持久记录完成状态且英文页面可用。恢复时，按队列或最终页面清单核对运行或分派证据。
4. 本地模式沿用既定的 Git 处理方式。仓库模式下，[确定选择](confirm-wiki-backup.zh-CN.md)并记录选择和 `wiki save` 计划，再用 `--accept-plan` 保存。核验回执和 `wiki publish --plan` 结果或适用的维护例外。使用保留的计划和提交恢复。

验证生成和维护交接后，或验证复用结果并完成已记录的工作后，清除恢复记录。否则报告待处理工作、保留证据和记录位置。
