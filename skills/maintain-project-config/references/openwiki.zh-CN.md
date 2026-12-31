# Git 根目录的 OpenWiki

以已绑定项目为目标，确认有权写入 Git 根目录。先让进行中的任务在责任方工作树中完成。Git 根目录有独立绑定时，由根项目负责 Wiki。嵌套操作被拒时保留绑定、文件和备份，指明所需根目录和权限。

两种本地模式下，`wiki prepare` 完成 Git 处理，维护至此结束。仓库模式下，准备或规划保存前须有仍有效的成功 `update` 结果。

```text
python "<maintain>" wiki prepare --target "<target>"
```

返回 `needs-choice` 时审阅确切差异。暂缓时准备仍待完成。仅恢复的任务提供应用或暂缓选项。其他任务按快照类型提供已获授权的写入选项。

- Git 根项目，普通快照。使用仍有效的 `reconcile` 结果。结果为 `source-updated` 时，提供应用选项。结果为 `needs-choice` 且 `local_updates_only` 为真时，提供[带保护的采纳](backup.zh-CN.md)选项。双方均有变化或方向不明时，提供两种写入中受支持的选项。
- 嵌套项目，`<entry-directory>/wiki/`。提供应用选项。提供或执行保存前，须对确切选择成功运行 `wiki save` 预览。已有快照时，按 Git 根目录中与当前绑定和来源对应的 `.agents/openwiki-config-sync.json` 回执核验快照。没有回执时，`source_changed_since_sync` 也可能为假。首次保存时，确认刷新后的来源中确实没有快照。

用 `wiki prepare --accept-existing` 和已审阅的检查指纹应用。准备阶段保存后，确认一致并重新执行准备。

Wiki 完成后核验结果，审阅 `openwiki/`、`.openwikiignore` 和明确选定的 Git 根目录 `AGENTS.md` 或 `CLAUDE.md` 的计划。用相同选择和已审阅的计划指纹保存，再[发布](backup.zh-CN.md)已核验的范围。

```text
python "<maintain>" wiki save --target "<target>" > "<plan.json>"
python "<maintain>" wiki save --target "<target>" --accept-plan "<fingerprint>"
python "<maintain>" wiki publish --target "<target>" --plan "<plan.json>" --message "Back up OpenWiki"
```

拒绝操作或方向未定时保留工作。中断后对照计划核实已保存的内容，必要时通过 `wiki prepare` 记录一致状态。分别报告保存和发布结果。
