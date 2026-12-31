# 选择或更改绑定

使用本地 `inspect` 证据。选择未定时，用用户的语言一并呈现三种模式。

| 模式 | 效果 |
| --- | --- |
| `local` | 通过业务 Git 共享。 |
| `local-only` | 配置保留在项目中，使用本地 Git 排除。 |
| `repository` | 还会将配置备份到个人所有的 GitHub 仓库。 |

```text
python "<maintain>" bind --target "<target>" --mode local
python "<maintain>" bind --target "<target>" --mode repository --repository "<repository>" --branch "<branch>" --entry-directory "<entry>"
```

已同意切换时，先解决待处理的差异，包括嵌套项目负责的 Git 根目录 Wiki，再加上 `--replace-binding`。保留现有条目和工作。

## 仓库访问

github.com 可用 `owner/repository`，GitHub 或 GitHub Enterprise 均可用不含凭据的 HTTPS 地址。无论仓库可见性如何，常规绑定和发布都会核验身份及所有权。

分别确认仓库、分支和确切的仓库相对路径 `maintenance.entryDirectory`，不按项目身份推测。首次克隆前在选定的远端分支核实 `manifest.json` 是普通文件。已有持久检出时按刷新后的状态核实，包括已接受但尚未发布的工作。备份中的 `.agents/config.json` 必须与绑定相符。除[首次导入](backup.zh-CN.md)外，缺少清单时停止绑定。

创建仓库需要明确许可。默认使用 `bind --create-repository` 创建私有仓库。单独创建仓库不会导入文件。已明确获准创建公开仓库时，核验 `gh api --hostname "<host>" user --jq .login` 返回的账号与所有者相符。执行 `gh repo create "<owner>/<repository>" --public`，不推送，仅对这条命令设置 `GH_HOST`。在该主机核实仓库身份、所有者和公开状态，再进行常规绑定。

## Git 处理方式 <a id="git-treatment"></a>

个人模式使用限定范围的 `info/exclude` 排除块，覆盖所选目录日后新增的文件。切换到项目共享时仅移除该块。保留共享忽略文件和已跟踪路径。即使同步暂缓，也要检查并报告已跟踪文件和遗漏的排除项。

```text
git -C "<target>" --literal-pathspecs ls-files -- "<path>"
git -C "<target>" check-ignore -v -- "<path>"
```

链接工作树在相同相对路径上共用排除项。命令更改排除项时会检查相关工作树。报告范围冲突或明确纳入的规则，保留其他工作树原状。操作成功也不会迁移链接、记录或副本。

## 项目自行维护忽略规则时

仓库绑定的 `inspect` 和 `apply` 均使用 `--project-gitignore`。它只检查当前目标，保持 Git 规则不变。此选项按命令指定。不带选项的应用和启动同步使用常规排除。渲染、完整 Setup 和发布不使用此选项。

从 `local-only` 切换时，先处理已有回执，并在先前核验过的本地检出中确认已有条目、仓库和分支。将该选项加入仓库切换命令。命令在事务前和事务内检查备份及覆盖范围，只改变本地绑定，源、回执及父仓的 Git 和 Wiki 状态保持不变。

只认项目根目录 `.gitignore` 中实际生效的规则。该文件保留在备份之外。获授权后将缺失的整目录或根目录单文件规则补入已有分组，再次检查。解决已跟踪路径、反向纳入规则以及退出原范围的路径，不取消跟踪、不追加生成块，也不更改父仓。应用时复核覆盖范围，并按常规记录回执。
