# 恢复本地配置

确认[仓库](choose-configuration-repository.zh-CN.md)。需要绑定时，先通过已认证的只读证据，核实选定分支和目录中的 `manifest.json` 是普通文件。存疑时停止。除已审阅的快照改动外，保留所选文件原状。

调用 `smartkit:maintain-project-config` 恢复配置。使用[已选范围和差异处理方式](confirm-configuration-changes.zh-CN.md)以及当前检出的[启动偏好](choose-startup-sync.zh-CN.md)。另行处理必要的迁移。

报告来源、恢复和保留的路径、启动偏好、回执、Git 覆盖范围和恢复证据。通过各自所有者的只读检查核验工具、凭据和服务。另行报告就绪缺口。恢复保留快照字节，不安装、不启动服务、不生成内容、不推进版本，也不提交或发布。说明未执行完整 Setup。
