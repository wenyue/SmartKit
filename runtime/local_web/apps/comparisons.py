"""Resolve review context to fixed baselines and existing local worktrees."""
from __future__ import annotations

from dataclasses import dataclass, replace
from functools import partial
import os
from pathlib import Path, PurePosixPath, PureWindowsPath
import re
import stat
import subprocess
from typing import Callable, Dict, Iterator, List, Literal, Mapping, Optional, Tuple, Union
from urllib.parse import parse_qs, urlencode, urlsplit

from .. import config
from ..preview_paths import FileTooLarge
from ..storage import redirected


BranchStatus = Literal["matching", "different", "detached", "unknown"]


@dataclass(frozen=True)
class Target:
    repo: Path
    path: str
    base: str
    github: Optional[str] = None
    head: Optional[str] = None
    base_path: Optional[str] = None
    base_commit: Optional[str] = None
    branch: Optional[str] = None
    source_repository: Optional[str] = None
    view: Literal["auto", "worktree", "snapshot"] = "auto"
    published: bool = False

    def fields(self) -> Dict[str, str]:
        values = {"repo": str(self.repo), "path": self.path, "base": self.base}
        if self.github:
            values["github"] = self.github
        if self.head:
            values["head"] = self.head
        if self.base_path:
            values["base_path"] = self.base_path
        if self.base_commit:
            values["base_commit"] = self.base_commit
        if self.branch:
            values["branch"] = self.branch
            values["source_repository"] = self.source_repository
        if self.view != "auto":
            values["view"] = self.view
        if self.published:
            values["published"] = "1"
        return values

    def query(self) -> str:
        return urlencode(self.fields())

    def url(self, *, html_only: bool = False, origin: Optional[str] = None) -> str:
        return (config.load().origin if origin is None else origin) + ("/diff/html?" if html_only else "/diff?") + self.query()


@dataclass(frozen=True)
class Comparison:
    target: Target
    before: Optional[bytes]
    after: Optional[bytes]
    worktree_file: Optional[Path]


@dataclass(frozen=True)
class Resolution:
    targets: Tuple[Target, ...]
    message: str = ""


@dataclass(frozen=True)
class Worktree:
    repo: Path
    head: str
    branch: Optional[str]


@dataclass(frozen=True)
class PullRequest:
    repository: str
    number: int
    head: str
    branch: Optional[str] = None
    source_repository: Optional[str] = None


class ForeignWorktree(ValueError):
    """A validated link whose absolute worktree path uses another OS's syntax."""

    def __init__(self, fields: Mapping[str, str]) -> None:
        super().__init__("repo must be an absolute worktree root")
        self.fields = fields


def parse_pr(value: object) -> PullRequest:
    """Validate the PR owner separately from its optional source-branch identity."""
    required = {"repository", "number", "head"}
    if (not isinstance(value, dict) or not required <= set(value)
            or set(value) - required - {"branch", "source_repository"}):
        raise ValueError("pr needs repository, number, head, and optional paired branch/source_repository")
    github_pr_url(value["repository"], value["number"])
    if ({"branch", "source_repository"} & set(value)
            and (not {"branch", "source_repository"} <= set(value)
                 or value["branch"] is None or value["source_repository"] is None)):
        raise ValueError("pr.branch and pr.source_repository must be supplied together")
    validate_pr_source(value.get("branch"), value.get("source_repository"))
    if not isinstance(value["head"], str) or re.fullmatch(r"(?:[0-9a-f]{40}|[0-9a-f]{64})", value["head"]) is None:
        raise ValueError("pr.head must be a full fixed commit OID")
    return PullRequest(value["repository"], value["number"], value["head"],
                       value.get("branch"), value.get("source_repository"))


def validate_pr_source(branch: Optional[str], source_repository: Optional[str]) -> None:
    if branch is None and source_repository is None:
        return
    if (not isinstance(branch, str) or not branch or branch.startswith(("-", "/"))
            or branch.endswith(("/", ".")) or ".." in branch or "@{" in branch or branch == "@"
            or any(c.isspace() or ord(c) < 32 or c in "~^:?*[\\" for c in branch)
            or any(not part or part.startswith(".") or part.endswith(".lock") for part in branch.split("/"))):
        raise ValueError("pr.branch must be a short Git branch name")
    github_pr_url(source_repository, 1)


def validate_base(base: object) -> None:
    if not isinstance(base, str) or (base not in ("absent", "index")
            and re.fullmatch(r"(?:blob|commit):(?:[0-9a-f]{40}|[0-9a-f]{64})", base) is None):
        raise ValueError("base must be index, absent, blob:<full OID>, or commit:<full OID>")


def validate_github_repository(repository: str) -> None:
    if (not isinstance(repository, str)
            or re.fullmatch(r"[A-Za-z0-9-]+/[A-Za-z0-9_.-]+", repository) is None
            or repository.split("/")[1] in (".", "..")):
        raise ValueError("pr.repository must be a GitHub owner/name, not a URL")


def github_pr_url(repository: str, number: int) -> str:
    """Build a Files changed URL from the PR-owning repository and number."""
    validate_github_repository(repository)
    if type(number) is not int or number < 1:
        raise ValueError("pr.number must be a positive integer")
    return "https://github.com/" + repository + "/pull/" + str(number) + "/files"


def github_pr_repository(url: str) -> str:
    parsed = urlsplit(url)
    match = re.fullmatch(r"/([^/]+/[^/]+)/pull/[1-9][0-9]*(?:/files)?/?", parsed.path)
    if (parsed.scheme != "https" or parsed.netloc != "github.com" or not match
            or parsed.query or (parsed.fragment and not re.fullmatch(r"diff-[A-Za-z0-9_-]+", parsed.fragment))):
        raise ValueError("github must be an HTTPS GitHub PR or Files changed URL")
    repository = match[1]
    validate_github_repository(repository)
    return repository


def target_from_fields(fields: Mapping[str, str]) -> Target:
    required = {"repo", "path", "base"}
    optional = {"github", "head", "base_path", "base_commit", "branch", "source_repository", "view", "published"}
    if set(fields) - required - optional or not required <= set(fields):
        raise ValueError("unexpected or missing diff context")
    if not all(isinstance(value, str) and value and not any(ord(c) < 32 for c in value) for value in fields.values()):
        raise ValueError("diff parameters must be nonempty single-line strings")
    for name in (fields["path"], fields.get("base_path", fields["path"])):
        if (PurePosixPath(name).is_absolute() or "\\" in name or ":" in name
                or any(part in ("", ".", "..") or part.lower() == ".git" for part in name.split("/"))):
            raise ValueError("path must be a confined worktree-relative file")
    base = fields["base"]
    validate_base(base)
    base_commit = fields.get("base_commit")
    if base_commit and (re.fullmatch(r"(?:[0-9a-f]{40}|[0-9a-f]{64})", base_commit) is None or not base.startswith("blob:")):
        raise ValueError("base_commit needs a full commit OID and a pinned blob baseline")
    if "base_path" in fields and not (base == "index" or base.startswith("commit:") or base_commit):
        raise ValueError("base_path needs an index, commit, or a blob with base_commit")
    github = fields.get("github")
    if github:
        github_pr_repository(github)
    head = fields.get("head")
    if github and not head:
        raise ValueError("PR comparison requires a fixed head commit OID")
    if head and (re.fullmatch(r"(?:[0-9a-f]{40}|[0-9a-f]{64})", head) is None or not github or base == "index"):
        raise ValueError("PR head needs a full commit OID, github URL, and a fixed baseline")
    validate_pr_source(fields.get("branch"), fields.get("source_repository"))
    view = fields.get("view", "auto")
    if view not in ("auto", "worktree", "snapshot") or ((view != "auto" or "branch" in fields) and not head):
        raise ValueError("PR view and source branch require a fixed reviewed head")
    published = fields.get("published")
    if published is not None and (published != "1" or view != "worktree" or not head):
        raise ValueError("published requires a fixed PR head and a bound worktree")
    repo = Path(fields["repo"])
    if not repo.is_absolute():
        if PurePosixPath(fields["repo"]).is_absolute() or PureWindowsPath(fields["repo"]).is_absolute():
            raise ForeignWorktree(fields)
        raise ValueError("repo must be an absolute worktree root")
    return Target(repo, fields["path"], base, github, head, fields.get("base_path"), base_commit,
                  fields.get("branch"), fields.get("source_repository"), view, published == "1")


def target_from_query(query: str) -> Target:
    fields = parse_qs(query, keep_blank_values=True, strict_parsing=True, max_num_fields=11)
    if any(len(values) != 1 for values in fields.values()):
        raise ValueError("duplicate diff parameter")
    parameters = {name: values[0] for name, values in fields.items()}
    if parameters.get("base") == "index":
        raise ValueError("URLs must pin a baseline; index is a link-generation input only")
    return target_from_fields(parameters)


def git(repo: Path, *arguments: str, checkout_fd: Optional[int] = None) -> bytes:
    environment = {name: value for name, value in os.environ.items() if not name.startswith("GIT_")}
    # The owner reader keeps Git in the same directory used to open the live file.
    directory = str(repo) if checkout_fd is None else f"/proc/self/fd/{checkout_fd}"
    handles = {} if checkout_fd is None else {"pass_fds": (checkout_fd,)}
    try:
        result = subprocess.run(["git", "--no-replace-objects", "--no-optional-locks", "-C", directory] + list(arguments),
                                stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                env=environment, timeout=10, **handles,
                                creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
    except subprocess.TimeoutExpired as error:
        raise TimeoutError("Git comparison timed out") from error
    if result.returncode:
        raise OSError("Git comparison unavailable: " + result.stderr.decode("utf-8", errors="replace").strip())
    return result.stdout


def worktree_root(repo: Path, *, checkout_fd: Optional[int] = None) -> Path:
    if checkout_fd is None:
        root = repo.resolve(strict=True)
        if not root.is_dir():
            raise ValueError("worktree root is unavailable")
        actual = Path(os.fsdecode(git(root, "rev-parse", "--show-toplevel")).strip()).resolve(strict=True)
    else:
        root = repo
        actual = Path(os.fsdecode(git(root, "rev-parse", "--show-toplevel", checkout_fd=checkout_fd)).strip())
    if actual != root:
        raise ValueError("repo must identify the exact worktree root")
    return root


def pin_baseline(target: Target, *, checkout_fd: Optional[int] = None) -> Target:
    """Resolve existing index/commit content without writing Git objects."""
    if target.base == "absent" or target.base.startswith("blob:"):
        return target
    name = target.base_path or target.path
    root = worktree_root(target.repo, checkout_fd=checkout_fd)
    lookup = partial(git, root) if checkout_fd is None else partial(git, root, checkout_fd=checkout_fd)
    if target.base == "index":
        records = lookup("--literal-pathspecs", "ls-files", "--stage", "-z", "--", name)
    else:
        commit = target.base[len("commit:"):]
        if lookup("cat-file", "-t", commit).strip() != b"commit":
            raise ValueError("before commit is not a Git commit")
        records = lookup("--literal-pathspecs", "ls-tree", "--full-tree", "-z", commit, "--", name)
    entries = [entry for entry in records.split(b"\0") if entry]
    if not entries:
        base = "absent"
    else:
        if len(entries) != 1:
            raise ValueError("baseline path has unresolved or ambiguous entries")
        metadata, separator, filename = entries[0].partition(b"\t")
        parts = metadata.split()
        if not separator or os.fsdecode(filename) != name or len(parts) != 3:
            raise ValueError("unexpected Git baseline entry")
        if target.base == "index":
            if parts[2] != b"0":
                raise ValueError("index baseline is unmerged")
            oid = parts[1]
        else:
            if parts[1] != b"blob":
                raise ValueError("baseline path is not a file")
            oid = parts[2]
        base = "blob:" + oid.decode("ascii")
    bound = replace(target, base=base, base_path=None)
    if base == "absent":
        return bound
    if target.base.startswith("commit:"):
        return replace(bound, base_commit=commit, base_path=target.base_path)
    try:
        head = lookup("rev-parse", "--verify", "HEAD^{commit}").decode("ascii").strip()
        committed = pin_baseline(replace(target, base="commit:" + head), checkout_fd=checkout_fd)
    except (OSError, ValueError):
        # Native positioning is optional; the captured index blob remains authoritative.
        return bound
    return committed if committed.base == base else bound


def common_directory(repo: Path) -> Path:
    prefix, _, value = git(repo, "rev-parse", "--show-prefix", "--git-common-dir").partition(b"\n")
    directory = os.fsdecode(value.rstrip(b"\n"))
    if prefix or not directory:
        raise ValueError("repo must identify the exact worktree root")
    return (repo / directory).resolve(strict=True)


def registered_worktrees(repo: Path, *, allow_repo: Optional[Callable[[Path], None]] = None) -> List[Worktree]:
    """List registrations. Verify the checkout identity before using a candidate."""
    root = worktree_root(repo)
    result = []
    records = git(root, "worktree", "list", "--porcelain", "-z")
    for record in records.split(b"\0\0"):
        if not record:
            continue
        fields = {}
        for field in record.split(b"\0"):
            if field:
                name, _, value = field.partition(b" ")
                fields[name] = value
        if b"bare" in fields or b"prunable" in fields:
            continue
        if not fields.get(b"worktree") or not fields.get(b"HEAD"):
            raise ValueError("invalid Git worktree record")
        candidate = Path(os.fsdecode(fields[b"worktree"]))
        if allow_repo is not None:
            try:
                allow_repo(candidate)
            except (OSError, ValueError):
                # Owner discovery can still use an authorized checkout or fixed snapshot.
                continue
        try:
            candidate = candidate.resolve(strict=True)
        except FileNotFoundError:
            continue
        head = fields[b"HEAD"].decode("ascii")
        if re.fullmatch(r"(?:[0-9a-f]{40}|[0-9a-f]{64})", head) is None:
            raise ValueError("invalid Git worktree HEAD")
        ref = fields.get(b"branch", b"")
        if ref.startswith(b"refs/heads/"):
            branch = ref[len(b"refs/heads/"):].decode("utf-8")
        elif b"detached" in fields:
            branch = None
        else:
            raise ValueError("invalid Git worktree branch")
        entry = Worktree(candidate, head, branch)
        if entry not in result:
            result.append(entry)
    if not result:
        return result
    preferred = result[0].repo / ".worktrees"

    def priority(entry: Worktree) -> int:
        try:
            entry.repo.relative_to(preferred)
            return 0
        except ValueError:
            return 1

    return sorted(result, key=priority)


def github_repository(url: str) -> Optional[str]:
    """Recognize repository identity without returning credentials from remote URLs."""
    match = re.fullmatch(r"git@github\.com:([^/]+/[^/]+?)(?:\.git)?/?", url, re.IGNORECASE)
    if match:
        return match[1].lower()
    parsed = urlsplit(url)
    if parsed.scheme in ("https", "http", "ssh") and parsed.hostname and parsed.hostname.lower() == "github.com":
        path = parsed.path.strip("/")
        if path.endswith(".git"):
            path = path[:-4]
        if re.fullmatch(r"[A-Za-z0-9-]+/[A-Za-z0-9_.-]+", path):
            return path.lower()
    return None


def branch_source_status(entry: Worktree, branch: Optional[str], source_repository: Optional[str]) -> BranchStatus:
    """Keep an unverified source distinct from a known branch mismatch."""
    if entry.branch is None:
        return "detached"
    if branch is None or source_repository is None:
        return "unknown"
    remote = git(entry.repo, "config", "--get", "--default", "", "branch." + entry.branch + ".remote").decode().strip()
    if remote:
        merge = git(entry.repo, "config", "--get", "--default", "", "branch." + entry.branch + ".merge").decode().strip()
        if merge != "refs/heads/" + branch:
            return "different"
        if remote == ".":
            return "unknown"
        url = git(entry.repo, "remote", "get-url", remote).decode().strip()
        source = github_repository(url)
        if source is None:
            return "unknown"
        return "matching" if source == source_repository.lower() else "different"
    if entry.branch != branch:
        return "different"
    # Without tracking, only an unambiguous configured source can identify a same-name branch.
    remotes = git(entry.repo, "remote").decode().splitlines()
    sources = {github_repository(git(entry.repo, "remote", "get-url", name).decode().strip()) for name in remotes}
    if not sources or None in sources or len(sources) != 1:
        return "unknown"
    return "matching" if sources == {source_repository.lower()} else "different"


def matching_worktrees(
    repo: Path, pr: Union[Target, PullRequest], *, include_current: bool = False,
    allow_repo: Optional[Callable[[Path], None]] = None,
) -> Iterator[Tuple[Worktree, BranchStatus]]:
    root = repo.resolve(strict=True)
    entries = registered_worktrees(root, allow_repo=allow_repo)
    common = common_directory(root)
    for entry in entries:
        # A local alias can track the source branch even at a different commit.
        possible = entry.branch is not None if pr.branch else entry.head == pr.head
        current = include_current and entry.repo == root
        if not possible and not current:
            continue
        if entry.repo != root and common_directory(entry.repo) != common:
            continue
        status = branch_source_status(entry, pr.branch, pr.source_repository)
        if pr.branch and status != "matching" and not current:
            continue
        # A stale registration can point to a different checkout of the same repository.
        actual = git(entry.repo, "rev-parse", "HEAD^{commit}", "--symbolic-full-name", "HEAD").splitlines()
        ref = "refs/heads/" + entry.branch if entry.branch else "HEAD"
        if actual == [entry.head.encode("ascii"), ref.encode("utf-8")]:
            yield entry, status


def pr_worktrees(target: Target, *, allow_repo: Optional[Callable[[Path], None]] = None) -> List[Path]:
    """Prefer a verified source branch; head-only contexts retain exact-commit discovery."""
    entries = matching_worktrees(target.repo, target, allow_repo=allow_repo)
    return [entry.repo for entry, _ in entries]


def worktree_changes(repo: Path) -> Dict[str, List[Dict[str, str]]]:
    """Inventory both index layers, rename sources, conflicts, and individual untracked paths."""
    changes = {name: [] for name in ("staged", "unstaged", "untracked", "conflicted")}  # type: Dict[str, List[Dict[str, str]]]
    records = iter(git(repo, "status", "--porcelain=v1", "-z", "--untracked-files=all",
                       "--ignore-submodules=none").split(b"\0"))
    for record in records:
        if not record:
            continue
        if len(record) < 4 or record[2:3] != b" ":
            raise ValueError("invalid Git status record")
        status = record[:2].decode("ascii")
        item = {"path": os.fsdecode(record[3:])}
        if "R" in status or "C" in status:
            # Porcelain -z emits the destination first, then a separate original path.
            original = next(records, b"")
            if not original:
                raise ValueError("Git status rename source is unavailable")
            item["original_path"] = os.fsdecode(original)
        if status == "??":
            changes["untracked"].append(dict(item, status="?"))
        elif status in ("DD", "AU", "UD", "UA", "DU", "AA", "UU"):
            changes["conflicted"].append(dict(item, status=status))
        else:
            for name, code in zip(("staged", "unstaged"), status):
                if code != " ":
                    changes[name].append(dict(item, status=code))
    return changes


def inspect_workspace(entry: Worktree, pr: PullRequest, branch_status: BranchStatus) -> Dict[str, object]:
    """Report independent identity, commit, and local-change evidence for one checkout."""
    remotes = [{"name": name, "repository": github_repository(git(entry.repo, "remote", "get-url", name).decode().strip())}
               for name in git(entry.repo, "remote").decode().splitlines()]
    sources = {remote["repository"] for remote in remotes}
    targets = {pr.repository.lower()}
    if pr.source_repository:
        targets.add(pr.source_repository.lower())
    if sources & targets:
        repository_status = "related"
    elif not sources or None in sources or pr.source_repository is None:
        repository_status = "unknown"
    else:
        repository_status = "unrelated"
    observation = {"repo": str(entry.repo), "branch": entry.branch, "head": entry.head,
                   "repository_status": repository_status, "remotes": remotes, "branch_status": branch_status,
                   "status": "unknown", "dirty": None, "changes": None, "ahead": None, "behind": None,
                   "message": ""}  # type: Dict[str, object]
    diagnostics = []  # type: List[str]
    try:
        changes = worktree_changes(entry.repo)
        observation.update(changes=changes, dirty=any(changes.values()))
    except (OSError, ValueError) as error:
        diagnostics.append(str(error))
    try:
        ahead, behind = map(int, git(entry.repo, "rev-list", "--left-right", "--count",
                                    entry.head + "..." + pr.head).split())
        observation.update(status="diverged" if ahead and behind else "ahead" if ahead else "behind" if behind else "same",
                           ahead=ahead, behind=behind)
    except (OSError, ValueError) as error:
        diagnostics.append(str(error))
    observation["message"] = "; ".join(diagnostics)
    return observation


def inspect_worktrees(repo: Path, pr: PullRequest) -> Dict[str, object]:
    """Inspect the current checkout even when source-branch discovery does not match it."""
    entries = matching_worktrees(repo, pr, include_current=True)
    root = repo.resolve(strict=True)
    current = None  # type: Optional[Dict[str, object]]
    observations = []  # type: List[Dict[str, object]]
    for entry, branch_status in entries:
        observation = inspect_workspace(entry, pr, branch_status)
        if entry.repo == root:
            current = observation
        matches = branch_status == "matching" if pr.branch else entry.head == pr.head
        if matches:
            observations.append(observation)
    if current is None:
        raise ValueError("current checkout is missing from registered worktrees")
    return {"reviewed_head": pr.head, "branch": pr.branch, "source_repository": pr.source_repository,
            "current": current, "worktrees": observations,
            "message": "" if observations else "未找到对应分支的本地工作区。"}


def _bind_local(target: Target) -> Target:
    bound = pin_baseline(target)
    read_comparison(bound)
    return bound


def resolve_targets(target: Target, *, allow_repo: Optional[Callable[[Path], None]] = None,
                    bind: Callable[[Target], Target] = _bind_local) -> Resolution:
    """Bind a live worktree or read both fixed PR sides before offering a web fallback."""
    if allow_repo is not None:
        allow_repo(target.repo)
    if target.head:
        failures = []
        try:
            if target.view != "auto":
                bound = bind(target)
                return Resolution((bound,))
            try:
                roots = (pr_worktrees(target) if allow_repo is None else pr_worktrees(target, allow_repo=allow_repo))
            except (OSError, ValueError) as error:
                # Snapshot display is independently usable even when local discovery fails.
                roots = []
                failures.append(str(error))
            targets = []
            for root in roots:
                try:
                    bound = bind(replace(target, repo=root, view="worktree"))
                    targets.append(bound)
                except (OSError, ValueError) as error:
                    failures.append(str(error))
            if targets:
                return Resolution(tuple(targets), "；".join(failures))
            bound = bind(replace(target, view="snapshot"))
            return Resolution((bound,), "未找到可用的本地工作区，显示固定 PR 快照。" + "；".join(failures))
        except (OSError, ValueError) as error:
            return Resolution((), "本地 PR 比较不可用：" + "；".join(failures + [str(error)]))
    bound = bind(target)
    return Resolution((bound,))


class LiveFileTooLarge(FileTooLarge):
    """Only the mutable side exceeded its limit. The fixed baseline is usable."""

    def __init__(self, before: Optional[bytes]) -> None:
        super().__init__("Worktree file exceeds the review file size limit")
        self.before = before


def _read_blob(lookup: Callable[..., bytes], base: str, limit: Optional[int]) -> Optional[bytes]:
    if base == "absent":
        return None
    oid = base[5:]
    if limit is not None and int(lookup("cat-file", "-s", oid)) > limit:
        raise FileTooLarge("Review blob exceeds the file size limit")
    return lookup("cat-file", "blob", oid)


def read_comparison(target: Target, *, checkout_fd: Optional[int] = None, limit: Optional[int] = None) -> Comparison:
    """Read only the named Git object and current path; absence is not a failed read."""
    if (target.head and target.view == "auto") or target.base == "index" or target.base.startswith("commit:"):
        raise ValueError("resolve review context before reading its comparison")
    root = worktree_root(target.repo, checkout_fd=checkout_fd)
    lookup = partial(git, root) if checkout_fd is None else partial(git, root, checkout_fd=checkout_fd)
    if target.view == "snapshot":
        # Verify both commit paths before either blob can hit the preview limit.
        after_target = pin_baseline(replace(target, base="commit:" + target.head, base_path=None, base_commit=None),
                                    checkout_fd=checkout_fd)
        before = _read_blob(lookup, target.base, limit)
        after = _read_blob(lookup, after_target.base, limit)
        return Comparison(target, before, after, None)
    before = _read_blob(lookup, target.base, limit)
    if checkout_fd is not None:
        from ..preview_paths import read_file

        if limit is None:
            raise ValueError("Confined comparison reads require a byte limit")
        try:
            after = read_file(checkout_fd, target.path.split("/"), limit)
        except FileNotFoundError:
            after = None
        except FileTooLarge as error:
            raise LiveFileTooLarge(before) from error
        return Comparison(target, before, after, None)
    current = root
    for part in target.path.split("/"):
        current /= part
        if redirected(current):
            raise ValueError("worktree target redirects through a link or reparse point")
    current.resolve().relative_to(root)
    try:
        information = current.stat()
    except FileNotFoundError:
        after = None
    else:
        if not stat.S_ISREG(information.st_mode):
            raise ValueError("worktree target is not a regular file")
        after = current.read_bytes()
    return Comparison(target, before, after, current)
