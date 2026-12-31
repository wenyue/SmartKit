# 选择维护模式

若仍需处理 `selection_required` 或用户要求切换却未指定目标，一并给出三种维护模式。说明对来源、目标和已有跟踪路径的具体影响，已跟踪的路径仍会被跟踪。

- `local` 通过项目 Git 共享。
- `local-only` 将文件留在本地，使用本地 Git 排除。
- `repository` 在这些排除项之外，还会备份到个人 GitHub 仓库。本地成功后，按约定范围提交并推送，用户要求本地结果时除外。

选定仓库模式后，确定[配置仓库](choose-configuration-repository.zh-CN.md)。
