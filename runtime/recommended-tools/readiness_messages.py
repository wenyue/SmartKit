"""Chinese translations of fixed readiness labels and bundled policy messages."""

_MESSAGES = {
    'Codex multi-agent': 'Codex 多 Agent 功能',
    'Codex parallel-agent capacity': 'Codex 并发 Agent 数量',
    'MCP readiness': 'MCP 就绪检查',
    'SmartKit project setup': 'SmartKit 项目设置',
    'SmartKit plugin': 'SmartKit 插件',
    'Project configuration backup': '项目配置备份',
    'SmartKit Local Web login startup': 'SmartKit 本机 Web 服务登录自启动',
    'could not determine the configured value': '无法确定配置值',
    'Check the configuration and retry.': '请检查配置后重试。',
    'Codex agent settings': 'Codex Agent 设置',
    'could not read the user config.toml': '无法读取用户的 config.toml',
    'invalid TOML in the user config.toml': '用户的 config.toml 格式有误',
    'invalid agents table in the user config.toml': '用户的 config.toml 中 agents 表无效',
    'Check the user configuration and retry.': '请检查用户配置后重试。',
    'Codex parallel-agent configuration is invalid': 'Codex 并发 Agent 设置无效',
    'Check the agent limit in the user config.toml.': '请检查用户 config.toml 中的 Agent 数量上限。',
    'no user limit set': '用户未设置并发上限',
    'Codex chooses the default unless another configuration layer overrides it.':
        '如果其他配置未指定上限，Codex 会使用默认值。',
    'has an unreadable installed version': '无法识别已安装的版本',
    'version detection failed': '无法检测版本',
    'is not installed for this harness': '当前客户端未安装此工具',
    'static readiness detection failed': '无法通过静态检查确认服务是否就绪',
    'Review the MCP declaration and retry explicitly.': '请检查 MCP 声明，然后手动重试。',
    'Enable multi-agent in the applicable Codex configuration, or ask your administrator if managed '
    'requirements disable it, then start a new session.':
        '请在生效的 Codex 配置中启用多 Agent 功能。若管理策略禁用了此功能，请联系管理员。启用后请新建会话。',
    'Set agents.max_concurrent_threads_per_session to at least 5 in the applicable Codex configuration, '
    'then start a new session.':
        '请在生效的 Codex 配置中将 agents.max_concurrent_threads_per_session 设为至少 5，然后新建会话。',
    'Install Codex CLI from the official OpenAI distribution.': '请安装 OpenAI 官方发布的 Codex CLI。',
    'Upgrade Codex CLI with the package manager used to install it.': '请使用安装时的包管理器升级 Codex CLI。',
    'Install a Cursor Agent CLI release with default parallel subagent support from the official Cursor distribution.':
        '请安装 Cursor 官方发布且默认支持并行子 Agent 的 Cursor Agent CLI。',
    'Upgrade Cursor Agent CLI with the official Cursor updater so the required default parallel subagent capability is available.':
        '请使用 Cursor 官方更新工具将 Cursor Agent CLI 升级到默认支持并行子 Agent 的版本。',
    'Install a GitHub Copilot CLI release with default subagent support from the official GitHub distribution.':
        '请安装 GitHub 官方发布且默认支持子 Agent 的 GitHub Copilot CLI。',
    'Upgrade GitHub Copilot CLI with its supported updater so the required default subagent capability is available.':
        '请使用受支持的更新工具将 GitHub Copilot CLI 升级到默认支持子 Agent 的版本。',
    'Install the latest Tokscale release globally and expose the tokscale command on PATH.':
        '请全局安装最新版 Tokscale 并将 tokscale 命令加入 PATH。',
    'Upgrade Tokscale to the latest release with the package manager used to install it.':
        '请使用安装时的包管理器将 Tokscale 升级到最新版。',
    'Install CodeGraph and expose the codegraph command on PATH.': '请安装 CodeGraph 并将 codegraph 命令加入 PATH。',
    'Upgrade CodeGraph with its installation package manager.': '请使用安装时的包管理器升级 CodeGraph。',
    **{f'Install CodeGraph and expose the codegraph command to {client}.':
       f'请安装 CodeGraph，确保 {client} 可以运行 codegraph 命令。'
       for client in ('Copilot CLI', 'Cursor', 'Qoder')},
    'CodeGraph is not installed or is not on PATH': '未安装 CodeGraph 或未将其加入 PATH',
    'CodeGraph index is not initialized in this working tree': '当前工作区还未初始化 CodeGraph 索引',
    'index is incomplete; complete CodeGraph indexing': '索引不完整，请完成 CodeGraph 索引构建',
    'index needs rebuilding with the installed CodeGraph version': '请使用当前安装的 CodeGraph 版本重建索引',
    'index has unresolved references; synchronize CodeGraph': '索引中有未解析的引用，请同步 CodeGraph',
    'index has pending changes; synchronize CodeGraph': '索引有待处理的变更，请同步 CodeGraph',
    'index belongs to another Git worktree': '索引属于其他 Git 工作区',
    'login startup has not been configured for this account': '尚未选择是否在当前用户登录后启动服务',
    'Choose whether to start the service at sign-in. SmartKit will save your choice.':
        '请选择是否启用登录自启动，SmartKit 会保存你的选择。',
    'Inspect the preserved user configuration; no login setting was changed.': '请检查保留的用户配置。登录设置未变更。',
    'Login startup is unavailable; no elevation or system registration is requested.':
        '无法使用登录自启动。无需提权或注册系统服务。',
    'Inspect the login registration; no login setting was changed.': '请检查自启动注册状态。登录设置未变更。',
    'The user choice is retained. Inspect autostart status; OS changes are not repaired silently.':
        '已保留你的选择，请检查自启动状态。SmartKit 不会自动修复系统设置。',
    'No supported current-user login mechanism is available.': '当前用户没有可用的自启动方式',
    'Login registration did not complete.': '自启动注册未完成',
    'The user service is disabled or masked; no repair was attempted.': '用户服务已被禁用或屏蔽，未尝试修复',
    'login registration is missing': '找不到自启动注册记录',
}


_SYNC_MESSAGES = {
    'CodeGraph automatic synchronization is still pending': 'CodeGraph 自动同步仍未完成',
    'CodeGraph automatic synchronization is disabled': 'CodeGraph 已禁用自动同步',
}


def translated(message: str) -> str:
    """Keep paths and native diagnostics verbatim after the SmartKit label."""
    summary, _, detail = message.partition(': ')
    if summary in _SYNC_MESSAGES:
        return _SYNC_MESSAGES[summary] + ('。' + detail if detail else '')
    for prefix, label in (
        ('CodeGraph is stopped or unhealthy: ', 'CodeGraph 已停止或运行异常。'),
        ('CodeGraph readiness could not be verified: ', '无法确认 CodeGraph 是否就绪。'),
        ('An unowned login file was preserved: ', '已保留不归 SmartKit 管理的自启动文件 '),
        ('A managed login file changed; it was preserved: ', '已保留被修改的自启动文件 '),
        ('A managed login file is missing: ', '找不到受管理的自启动文件 '),
    ):
        if message.startswith(prefix):
            return label + message[len(prefix):]
    return _MESSAGES.get(message, message)
