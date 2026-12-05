"""Human-review comparisons addressed entirely by URL parameters."""
from __future__ import annotations

import difflib
from dataclasses import replace
import hashlib
import html
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import threading
from pathlib import Path
from typing import Dict, List, Mapping, NamedTuple, Optional, Sequence
from urllib.parse import quote, urlsplit, urlunsplit

from .. import artifacts, config
from ..storage import prepare_state, redirected
from .presentation import icon, page
from .comparisons import (Comparison, Target, git, github_pr_repository, github_pr_url, inspect_worktrees,
                          parse_pr, pin_baseline, read_comparison, resolve_targets, target_from_fields,
                          target_from_query, validate_base)


class DiffPage(NamedTuple):
    content: bytes
    redirect: Optional[str] = None


def render_choices(target: Target, choices: Sequence[Target], *, html_only: bool = False, origin: Optional[str] = None) -> bytes:
    entries = ''.join('<li><a href="' + html.escape(choice.url(html_only=html_only, origin=origin), quote=True)
                      + '">' + html.escape(str(choice.repo)) + '</a><p>'
                      + html.escape(target_description(choice)) + '</p></li>' for choice in choices)
    github = ('<li><a href="' + html.escape(target.github, quote=True) + '">查看 GitHub PR diff</a></li>') if target.github else ''
    return ('<!doctype html><html lang="zh-CN"><meta charset="utf-8"><title>选择工作区</title>'
            '<style>body{font:16px system-ui;max-width:900px;margin:40px auto;padding:0 20px;overflow-wrap:anywhere}li{margin:16px 0}</style>'
            '<h1>' + html.escape(target.path) + '</h1><p>找到多个对应的工作区，请选择要查看的工作区。各工作区可能有不同的本地编辑。</p><ol type="A">'
            + entries + github + '</ol></html>').encode('utf-8')


def render_page(target: Target, *, html_only: bool = False, automatic: bool = True,
                redirect_published: bool = False, origin: Optional[str] = None) -> DiffPage:
    try:
        if (target.head and target.view == "auto") or target.base.startswith("commit:"):
            resolution = resolve_targets(target)
            if not resolution.targets:
                return unavailable_page(target.fields(), resolution.message, redirect_published=redirect_published)
            if len(resolution.targets) > 1:
                return DiffPage(render_choices(target, resolution.targets, html_only=html_only, origin=origin))
            target = resolution.targets[0]
        comparison = read_comparison(target)
        content = render_diff(comparison) if html_only else render_open_page(target, automatic=automatic, origin=origin)
    except (OSError, ValueError) as error:
        if not target.github:
            raise
        return unavailable_page(target.fields(), str(error), redirect_published=redirect_published)
    return DiffPage(content)


def github_file_anchor(path: str) -> str:
    # GitHub hashes the current UTF-8 path, including for renamed files.
    return "#diff-" + hashlib.sha256(path.encode("utf-8")).hexdigest()


def published_destination(fields: Mapping[str, str]) -> Optional[str]:
    """Build a fixed external destination, never a mutable PR or an empty comparison."""
    github, head = fields.get("github"), fields.get("head")
    if not github or not head or (fields.get("view") != "snapshot" and fields.get("published") != "1"):
        return None
    repository = github_pr_repository(github)
    base = fields["base"]
    before = base[len("commit:"):] if base.startswith("commit:") else fields.get("base_commit")
    if before == head:
        return None
    if before:
        return (f"https://github.com/{repository}/compare/{before}..{head}"
                + github_file_anchor(fields["path"]))
    if base == "absent":
        return f"https://github.com/{repository}/blob/{head}/" + quote(fields["path"], safe="/")
    return None


def unavailable_page(fields: Mapping[str, str], message: str, *, redirect_published: bool = False) -> DiffPage:
    destination = published_destination(fields)
    if destination and redirect_published:
        return DiffPage(b"", destination)
    return DiffPage(render_unavailable(fields, message, destination))


def render_unavailable(fields: Mapping[str, str], message: str, destination: Optional[str] = None) -> bytes:
    note = ""
    link = ""
    if destination:
        label = ("查看 GitHub 上固定提交中的新增文件" if "/blob/" in destination
                 else "查看 GitHub 上固定提交之间的文件差异")
        link = '<p><a href="' + html.escape(destination, quote=True) + '">' + label + '</a></p>'
    elif fields.get("github") and not fields.get("head"):
        # Legacy PR links did not name a reviewed head and can only advertise the current PR.
        parsed = urlsplit(fields["github"])
        path = parsed.path.rstrip("/")
        if not path.endswith("/files"):
            path += "/files"
        anchor = parsed.fragment or github_file_anchor(fields["path"])[1:]
        github = urlunsplit((parsed.scheme, parsed.netloc, path, "", anchor))
        link = '<p><a href="' + html.escape(github, quote=True) + '">查看 GitHub 上当前 PR 的差异</a></p>'
        note = "当前 PR 可能随推送更新。此链接无法还原固定审阅版本。"
    else:
        note = "没有可验证的远端审阅版本。未发布的本地修改只能在生成链接的原机器上查看。"
    details = '<p>' + note + '</p>' if note else ""
    return page("比较不可用", '<h1>无法读取比较</h1><p>' + html.escape(message) + '</p>' + details + link,
                label="文件对比", compact=True)


def matches_published_comparison(target: Target) -> bool:
    """Check a live file against the PR head observed by the link producer."""
    snapshot = replace(target, view="snapshot")
    if not published_destination(snapshot.fields()):
        return False
    try:
        checkout = git(target.repo, "rev-parse", "--verify", "HEAD^{commit}").decode("ascii").strip()
        if checkout != target.head:
            return False
        fixed = read_comparison(snapshot)
        if fixed.before == fixed.after and not target.base_path:
            return False
        return read_comparison(target).after == fixed.after
    except (OSError, ValueError):
        # An unverified comparison remains local-only.
        return False


def inspect(batch: object) -> Dict[str, object]:
    """Expose shared discovery to the review preflight without starting the host."""
    if not isinstance(batch, dict) or set(batch) != {"repo", "pr"} or not isinstance(batch["repo"], str):
        raise ValueError("diff --inspect input needs exactly repo and pr")
    repo = Path(batch["repo"])
    if not repo.is_absolute():
        raise ValueError("repo must be an absolute worktree root")
    return inspect_worktrees(repo, parse_pr(batch["pr"]))



def links(batch: object) -> List[Dict[str, str]]:
    """Validate a complete batch, then ensure one host without persisting link records."""
    if (not isinstance(batch, dict) or not {"repo", "files"} <= set(batch)
            or set(batch) - {"repo", "base", "pr", "files", "view"}):
        raise ValueError("diff input needs repo, files, and optional base/pr/view context")
    entries = batch["files"]
    if not isinstance(entries, list) or not entries:
        raise ValueError("files must be a nonempty JSON array")
    if "base" in batch:
        validate_base(batch["base"])
    pr = parse_pr(batch["pr"]) if "pr" in batch else None
    github = github_pr_url(pr.repository, pr.number) if pr is not None else None
    view = batch.get("view", "auto")
    if view not in ("auto", "snapshot", "worktree") or ("view" in batch and pr is None):
        raise ValueError("batch view is auto, snapshot, or worktree and requires PR context")
    results = []  # type: List[Dict[str, str]]
    settings = config.load()
    identities = set()
    for entry in entries:
        if (not isinstance(entry, dict) or not {"id", "path"} <= set(entry)
                or set(entry) - {"id", "path", "title", "base", "base_path", "github_anchor"}):
            raise ValueError("file needs id, path, and optional title/base/base_path/github_anchor")
        identity, title = entry["id"], entry.get("title", entry["path"])
        if not all(isinstance(value, str) and value and not any(ord(c) < 32 for c in value) for value in (identity, title)):
            raise ValueError("diff id and title must be nonempty single lines")
        if identity in identities:
            raise ValueError("duplicate diff id")
        identities.add(identity)
        fields = {"repo": batch["repo"], "path": entry["path"], "base": entry.get("base", batch.get("base"))}
        validate_base(fields["base"])
        if "base_path" in entry:
            fields["base_path"] = entry["base_path"]
        if pr is not None:
            fields.update(github=github, head=pr.head, view=view)
            if pr.branch:
                fields.update(branch=pr.branch, source_repository=pr.source_repository)
        if "github_anchor" in entry:
            anchor = entry["github_anchor"]
            if pr is None or not isinstance(anchor, str) or re.fullmatch(r"diff-[A-Za-z0-9_-]+", anchor) is None:
                raise ValueError("github_anchor needs PR context and an observed diff- fragment without #")
            fields["github"] += "#" + anchor
        target = target_from_fields(fields)
        if target.github and "github_anchor" not in entry:
            target = replace(target, github=target.github + github_file_anchor(target.path))
        resolution = resolve_targets(target)
        if len(resolution.targets) == 1:
            target = resolution.targets[0]
            if target.view == "worktree" and matches_published_comparison(target):
                target = replace(target, published=True)
        label = re.sub(r"([\\`*\[\]])", r"\\\1", html.escape(title, quote=False)).replace("_", "&#95;")
        url = target.url(origin=settings.origin)
        result = {"id": identity, "title": title, "url": url,
                  "markdown": "[" + label + "](" + url + ")"}
        results.append(result)
    from ..service import ensure_service
    ensure_service(port=settings.port)
    return results


def describe(content: Optional[bytes]) -> str:
    if content is None:
        return "不存在"
    crlf = content.count(b"\r\n")
    ending = "有末尾换行" if content.endswith((b"\n", b"\r")) else "无末尾换行"
    return "%d 字节；CRLF %d，LF %d，CR %d；%s" % (
        len(content), crlf, content.count(b"\n") - crlf, content.count(b"\r") - crlf, ending)


def render_diff(comparison: Comparison) -> bytes:
    before = comparison.before.decode("utf-8") if comparison.before is not None else ""
    after = comparison.after.decode("utf-8") if comparison.after is not None else ""
    table = difflib.HtmlDiff(tabsize=4, wrapcolumn=120).make_table(
        before.splitlines(), after.splitlines(), fromdesc="评审基线",
        todesc="固定 PR head" if comparison.target.view == "snapshot" else "当前工作区", context=False)
    newline_note = ("<p>仅换行符或文件末尾换行发生变化。</p>"
                    if before != after and before.splitlines() == after.splitlines() else "")
    title = html.escape(comparison.target.path)
    return ("<!doctype html><html lang=\"zh-CN\"><meta charset=\"utf-8\">"
            "<title>" + title + " · Diff</title>"
            "<style>body{font:14px system-ui;margin:24px;background:#fafafa;color:#202124}"
            "h1{font-size:20px}table.diff{border-collapse:collapse;width:100%;font:13px monospace}"
            "td,th{padding:3px 8px;vertical-align:top}.diff_header{background:#e8ebef}"
            ".diff_add{background:#d6f5dd}.diff_sub{background:#ffd9d9}"
            ".diff_chg{background:#fff0b3}.diff_next{background:#eee}a{color:#245ec7}</style>"
            "<h1>" + title + "</h1><p>" + html.escape(target_description(comparison.target)) + "</p>"
            "<p>评审基线：" + describe(comparison.before) + "<br>比较右侧：" + describe(comparison.after)
            + "</p>" + newline_note + "<div style=\"overflow:auto\">" + table + "</div></html>").encode("utf-8")


def target_description(target: Target) -> str:
    baseline = target.base_commit or target.base
    if target.view == "snapshot":
        return "固定 PR 快照：" + baseline + " → " + target.head
    description = "固定评审基线 → 当前本地工作区；基线：" + baseline
    try:
        head = git(target.repo, "rev-parse", "--verify", "HEAD^{commit}").decode().strip()
        dirty = bool(git(target.repo, "status", "--porcelain=v1", "-z", "--untracked-files=normal"))
        description += "；当前提交：" + head + ("；存在未提交修改" if dirty else "；工作区干净")
    except (OSError, ValueError) as error:
        description += "；当前版本状态不可用：" + str(error)
    if target.head:
        description += "；评审 PR head：" + target.head
    return description


def render_open_page(target: Target, *, automatic: bool = True, origin: Optional[str] = None) -> bytes:
    github = ('<a class="github-link" href="' + html.escape(target.github, quote=True) + '">'
              + icon("external") + '查看 GitHub PR diff</a>') if target.github else ""
    query = json.dumps(target.query()).replace("<", "\\u003c")
    initial = "正在尝试打开 VS Code…" if automatic else "点击按钮尝试打开 VS Code，或选择网页 diff。"
    body = ('<div id="opening"' + (' class="is-opening"' if automatic else '') + '>'
            '<div class="opening-heading"><span class="spinner" aria-hidden="true"'
            + ('' if automatic else ' hidden') + '></span><h1 id="opening-title">'
            + ('正在打开 VS Code' if automatic else '打开文件对比') + '</h1></div>'
            '<p id="status" class="opening-status" role="status" aria-live="polite">' + initial + '</p>'
            '<div class="file-context">' + icon("file") + '<div><p class="file-path">'
            + html.escape(target.path) + '</p><p class="project-name">' + html.escape(target.repo.name)
            + '</p></div></div><p>' + html.escape(target_description(target)) + '</p><div class="actions"><button id="open" class="button primary" type="button">'
            '<span class="spinner" aria-hidden="true" hidden></span><span id="open-label">打开 VS Code</span></button>'
            '<a class="button" href="' + html.escape(target.url(html_only=True, origin=origin), quote=True) + '">'
            + icon("browser") + '在网页中查看</a></div>' + github
            + '<footer class="closing-note">' + icon("info") + '<div><p>请求发出后将尝试自动关闭本页。</p>'
            '<p>若页面未关闭，可使用上方网页入口查看。</p></div></footer></div>'
            '<script>const automatic=' + ('true' if automatic else 'false') + ';const query=' + query + ';'
            """
const opening=document.getElementById("opening");
const title=document.getElementById("opening-title");
const status=document.getElementById("status");
const openButton=document.getElementById("open");
const openLabel=document.getElementById("open-label");
let started=false;

async function requestDiff() {
    const response=await fetch("/api/diff/open?"+query,{method:"POST",credentials:"omit"});
    const result=await response.json();
    if (!response.ok) throw new Error(result.message);
    status.textContent=result.message;
    if (result.url) {
        location.replace(result.url);
    } else if (result.viewer==="vscode") {
        title.textContent="已发送打开请求";
        openLabel.textContent="已发送请求";
        window.close();
    }
}

async function openDiff() {
    if (started || document.prerendering || document.visibilityState!=="visible" || window.top!==window.self) return;
    started=true;
    openButton.disabled=true;
    opening.classList.add("is-opening");
    document.querySelectorAll(".spinner").forEach(item=>item.hidden=false);
    title.textContent="正在打开 VS Code";
    openLabel.textContent="正在打开…";
    try {
        await requestDiff();
    } catch (error) {
        // Network and response failures both leave the manual diff links available.
        title.textContent="打开请求未完成";
        openLabel.textContent="请求未完成";
        status.textContent=error.message || "请使用网页入口查看 Diff。";
    } finally {
        opening.classList.remove("is-opening");
        document.querySelectorAll(".spinner").forEach(item=>item.hidden=true);
    }
}

openButton.addEventListener("click",openDiff);
if (automatic) {
    document.addEventListener("prerenderingchange",openDiff);
    document.addEventListener("visibilitychange",openDiff);
    openDiff();
}
</script>""")
    return page("打开 Diff", body, label="文件对比", compact=True)


def git_base_uri(comparison: Comparison) -> Optional[str]:
    """Use the built-in Git provider only when it reproduces the pinned blob."""
    target = comparison.target
    if not target.base_commit or comparison.before is None:
        return None
    name = target.base_path or target.path
    try:
        history = target.repo.resolve(strict=True)
        for part in name.split("/"):
            history /= part
            if redirected(history):
                return None
        committed = pin_baseline(replace(target, base="commit:" + target.base_commit, base_commit=None))
        if committed.base != target.base or git(target.repo, "replace", "-l").strip():
            return None
        attributes = git(target.repo, "check-attr", "-z", "diff", "--", name).split(b"\0")
        if len(attributes) != 4 or attributes[1] != b"diff":
            return None
        driver = os.fsdecode(attributes[2])
        # VS Code runs textconv; keep converters and their cache writes off the fixed-blob path.
        if driver not in ("unspecified", "set", "unset") and git(
                target.repo, "config", "--get", "--default", "", "diff." + driver + ".textconv").strip():
            return None
    except (OSError, ValueError):
        return None
    query = quote(json.dumps({"path": str(history), "ref": target.base_commit}, ensure_ascii=False), safe="")
    return urlunsplit(("git", "", urlsplit(history.as_uri()).path, query, ""))


def find_vscode() -> Optional[Path]:
    for name in ("code", "code-insiders"):
        candidate = shutil.which(name)
        if candidate:
            path = Path(candidate)
            if sys.platform != "win32" or path.suffix.lower() == ".exe":
                return path
            # Invoke the executable directly so Windows never interprets user paths as batch commands.
            for executable in ("Code.exe", "Code - Insiders.exe"):
                native = path.parent.parent / executable
                if native.is_file():
                    return native
    if sys.platform == "win32":
        for variable in ("LOCALAPPDATA", "ProgramFiles", "ProgramFiles(x86)"):
            value = os.environ.get(variable)
            if value:
                root = Path(value) / ("Programs" if variable == "LOCALAPPDATA" else "")
                for directory, executable in (("Microsoft VS Code", "Code.exe"), ("Microsoft VS Code Insiders", "Code - Insiders.exe")):
                    native = root / directory / executable
                    if native.is_file():
                        return native
    elif sys.platform == "darwin":
        for root in (Path("/Applications"), Path.home() / "Applications"):
            for name in ("Visual Studio Code", "Visual Studio Code - Insiders"):
                native = root / (name + ".app") / "Contents/Resources/app/bin/code"
                if native.is_file():
                    return native
    return None


def _windows_cli_entry(launcher: Path) -> Path:
    root = launcher.parent
    entry = root / "resources/app/out/cli.js"
    script_name = "code-insiders.cmd" if launcher.stem.lower().endswith("insiders") else "code.cmd"
    script = root / "bin" / script_name
    if script.is_file():
        # An update can leave multiple versions installed. Follow the bundled launcher's choice.
        match = re.search(r'"%~dp0\.\.\\([0-9a-f]{10,40})\\resources\\app\\out\\cli\.js"',
                          script.read_text(encoding="utf-8-sig", errors="replace"), re.IGNORECASE)
        if match:
            entry = root / match[1] / "resources/app/out/cli.js"
    if not entry.is_file():
        raise OSError("找不到 VS Code 命令行入口。")
    return entry


def _editor_environment() -> Dict[str, str]:
    environment = dict(os.environ)
    environment.pop("ELECTRON_RUN_AS_NODE", None)
    if not sys.platform.startswith("linux") or environment.get("DISPLAY") or environment.get("WAYLAND_DISPLAY"):
        return environment

    # Login-started hosts may predate the graphical session; resolve it when opening the editor.
    runtime = environment.get("XDG_RUNTIME_DIR") or "/run/user/" + str(os.getuid())
    environment["XDG_RUNTIME_DIR"] = runtime
    environment["DBUS_SESSION_BUS_ADDRESS"] = (environment.get("DBUS_SESSION_BUS_ADDRESS")
                                              or "unix:path=" + runtime + "/bus")
    try:
        session = subprocess.run(["systemctl", "--user", "show-environment"], env=environment,
                                 stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=2)
    except subprocess.TimeoutExpired as error:
        raise OSError("Timed out reading the Linux desktop session") from error
    if session.returncode != 0:
        raise OSError("Linux desktop session environment is unavailable")
    for line in session.stdout.splitlines():
        name, separator, _ = line.partition("=")
        if separator and name in ("DISPLAY", "WAYLAND_DISPLAY", "XAUTHORITY", "XDG_RUNTIME_DIR",
                                  "DBUS_SESSION_BUS_ADDRESS"):
            assignment = shlex.split(line)
            if len(assignment) != 1:
                raise ValueError("Invalid Linux desktop session assignment")
            environment[name] = assignment[0].split("=", 1)[1]
    if not environment.get("DISPLAY") and not environment.get("WAYLAND_DISPLAY"):
        raise OSError("Linux desktop session has no display")
    return environment


def open_editor(target: Target, *, origin: Optional[str] = None) -> Dict[str, str]:
    """Send a VS Code CLI request or return a web destination."""
    if (target.head and target.view == "auto") or target.base.startswith("commit:"):
        resolution = resolve_targets(target)
        if not resolution.targets:
            return {"viewer": "web", "url": target.url(origin=origin), "message": resolution.message}
        if len(resolution.targets) > 1:
            return {"viewer": "web", "url": target.url(origin=origin), "message": "请选择要查看的工作区。"}
        target = resolution.targets[0]
    fallback = target.url(html_only=True, origin=origin)
    if target.github and target.view != "snapshot":
        fallback = target.github
    try:
        comparison = read_comparison(target)
    except (OSError, ValueError) as error:
        if target.github:
            return {"viewer": "web", "url": target.url(origin=origin), "message": "本地比较不可用：" + str(error)}
        raise
    launcher = find_vscode()
    if launcher is None:
        return {"viewer": "web", "url": fallback, "message": "未找到 VS Code，正在打开网页 diff。"}
    suffix = Path(target.path).suffix
    try:
        environment = _editor_environment()
        if target.view == "snapshot":
            window = ["--reuse-window"]
            before_uri = after_uri = None
            before_name = "base-" + (target.base_commit or target.base.split(":", 1)[-1])[:12] + suffix
            after_name = "head-" + target.head[:12] + suffix
        else:
            window = ["--folder-uri", target.repo.resolve(strict=True).as_uri()]
            before_uri = git_base_uri(comparison)
            after = comparison.worktree_file
            after_uri = after.as_uri() if after is not None and comparison.after is not None else None
            before_name, after_name = "before" + suffix, "after" + suffix

        if before_uri is None or after_uri is None:
            payloads = {}
            if before_uri is None:
                payloads[before_name] = comparison.before or b""
            if after_uri is None:
                payloads[after_name] = comparison.after or b""
            captured = artifacts.create_artifact(payloads)
            if before_uri is None:
                before_uri = captured.files[before_name].path.as_uri()
            if after_uri is None:
                after_uri = captured.files[after_name].path.as_uri()

        arguments = window + ["--diff", "--file-uri", before_uri, "--file-uri", after_uri]
        command = [str(launcher)]
        if sys.platform == "win32":
            # Use the CLI's Node entry without passing URI arguments through cmd.exe.
            command.append(str(_windows_cli_entry(launcher)))
            environment.pop("VSCODE_DEV", None)
            environment["ELECTRON_RUN_AS_NODE"] = "1"
        log_path = prepare_state() / "vscode-launch.log"
        if redirected(log_path):
            raise ValueError("editor launch log redirects")
        descriptor = os.open(str(log_path), os.O_CREAT | os.O_WRONLY | os.O_TRUNC, 0o600)
        with os.fdopen(descriptor, "wb") as log:
            process = subprocess.Popen(command + arguments,
                                       env=environment, stdin=subprocess.DEVNULL, stdout=log, stderr=log,
                                       start_new_session=True)
            try:
                status = process.wait(timeout=1)
            except subprocess.TimeoutExpired:
                status = None
                threading.Thread(target=process.wait, daemon=True).start()
        if status not in (None, 0):
            raise OSError("VS Code launcher exited with status " + str(status))
    except (OSError, ValueError) as error:
        return {"viewer": "web", "url": fallback, "message": "VS Code 比较结果未确认，正在打开网页 diff：" + str(error)}
    return {"viewer": "vscode", "message": "已向 VS Code 发送 diff 请求；如果未显示，请使用网页入口。"}
