"""One command interface for local pages, diff links, and disposable artifacts."""
from __future__ import annotations

import argparse
from dataclasses import asdict
from datetime import timedelta
import json
from pathlib import Path
import sys
from typing import Optional, Sequence

from project_state.models import Harness

from hook_language import text
from . import artifacts, service, autostart, config
from .apps import diff


def create(source: Path, seconds: float) -> dict:
    source = source.resolve(strict=True)
    value = json.loads(artifacts.read_bounded(source, artifacts.MAX_METADATA_BYTES).decode("utf-8"), object_pairs_hook=artifacts._unique_object)
    if (not isinstance(value, dict) or set(value) - {"files", "public"}
            or not isinstance(value.get("files"), dict) or not value["files"]
            or not isinstance(value.get("public", []), list)
            or not all(isinstance(name, str) for name in value.get("public", []))):
        raise ValueError("input needs files mapping and an optional public filename list")
    if len(value["files"]) > artifacts.MAX_GROUP_FILES:
        raise ValueError("artifact file count exceeds %s" % artifacts.MAX_GROUP_FILES)
    captured = {}
    remaining = artifacts.MAX_GROUP_BYTES
    for name, location in value["files"].items():
        artifacts.filename(name)
        if not isinstance(location, str) or not location:
            raise ValueError("input file locations must be nonempty paths")
        path = (source.parent / location).resolve(strict=True)
        if not path.is_file():
            raise ValueError("input is not a regular file: " + str(path))
        captured[name] = artifacts.read_bounded(path, remaining)
        remaining -= len(captured[name])
    if not artifacts._number(seconds):
        raise ValueError("retention seconds must be finite and positive")
    artifact = artifacts.create_artifact(captured, public_files=value.get("public", []), retention=timedelta(seconds=seconds))
    return {"id": artifact.id, "created_at": artifact.created_at, "expires_at": artifact.expires_at,
            "files": {name: {"path": str(entry.path), "public": entry.public} for name, entry in artifact.files.items()}}


def preview_file(path: Path, harness: Optional[Harness]) -> dict:
    from . import preview_paths, preview_trust

    if not sys.platform.startswith("linux"):
        raise ValueError("Configured directory previews require Linux")
    settings = config.load()
    path = path.absolute()
    root = preview_trust.access(settings.preview_roots, harness).root_for(path)
    name = artifacts.filename(path.name)
    content = preview_paths.read_under(root, path, artifacts.MAX_GROUP_BYTES)
    artifact = artifacts.create_artifact({name: content}, public_files=[name])
    try:
        return {"id": artifact.id, "url": service.publish_artifact(artifact.id)[name]}
    except (OSError, ValueError) as error:
        raise ValueError(f"Preview captured as {artifact.id}; retry publish --id {artifact.id}: {error}") from error


def main(argv: Optional[Sequence[str]] = None, *, harness: Optional[Harness] = None) -> int:
    parser = argparse.ArgumentParser(
        description="Manage SmartKit's loopback web service, diff links, and preview artifacts.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog='''Python 3.8+ and the full plugin are required. Resolve this entry from the
loaded plugin's local_web resource, independently of the caller's cwd.

On the machine generating links, status shows the current user's config path,
configured loopback origin, preview base URL, and the running service, if any.
Linux: $XDG_CONFIG_HOME/smartkit/config.toml (default ~/.config/smartkit/config.toml).
Windows: %LOCALAPPDATA%\\smartkit\\config.toml. Both settings are optional:

  [local_web]
  port = 47821
  base_url = "https://preview.example.org/smartkit"

The listener always binds 127.0.0.1. Without owner proxy configuration, links
use the loopback address, even if base_url is set. For authenticated access
through a proxy on Linux set all relevant fields, for example:

  [local_web]
  base_url = "https://preview.example.org/smartkit"
  proxy_token_file = "/private/smartkit/proxy-token"

The proxy authenticates the owner before forwarding. The token file belongs to
the service user, is private, and contains a 64-character lowercase hex token.
For the password-only session profile, set owner_login_socket to the absolute
path of the private Nginx password verifier socket.
For remote diffs and preview-file, use the local_web entry supplied by the
session. It reads only that Harness's persistent user trust and includes Git
worktrees registered with a trusted main checkout. Supported sources:
  Codex: $CODEX_HOME/config.toml (projects.*.trust_level)
  Copilot CLI: $COPILOT_HOME/config.json (trustedFolders)
  Qoder CLI: $QODER_CONFIG_DIR/settings.json (permissions.trustDirectories)
The CLI and service must use the same user configuration directory. Optional
preview_roots adds absolute directories, e.g. preview_roots = ["/home/owner/reports"].
Explicit refusals take priority. Cursor and the generic CLI use only preview_roots.
Published cache objects have their own boundary.

For standing permission to generate authenticated review diffs across eligible
projects, set review_diff_base_url in [local_web] to the approved HTTPS base URL
including its path prefix. Remove the setting to withdraw permission for future
batches. It grants no source access or publication rights. With an owner proxy,
status reports config.review_diff_authorized for config.base_url. Without the
proxy the field is absent and links stay local. A missing, malformed or different
URL grants nothing. For a batch relying on this permission, pass the exact
config.base_url to diff --require-review-grant URL. The CLI checks it again
before creating links. This option never saves permission.
See runtime/local_web/deploy/README.md for the ingress and rollback contract.
A port is an integer from 1 to 65535. To change an existing listener's port,
run stop, then ensure. Login startup reads the user's login environment.

diff input (one JSON object; --input - reads stdin):
  {"repo":"/absolute/worktree", "base":"index",
   "files":[{"id":"F1", "path":"src/example.py"}]}
One batch shares repo, a default base, and optional PR context. Each file needs
a unique id and a path; title defaults to path. A file's explicit base overrides
the batch base; at least one must be supplied. base is index (capture alongside
the local review snapshot), absent, blob:FULL_OBJECT_ID from retained evidence,
or commit:FULL_BEFORE_COMMIT_ID. Optional file base_path names the old path for
index/commit baselines, including renames. There is no implicit HEAD or base.
The tool resolves existing Git objects to a fixed blob/absence; mutable index
never appears in a returned URL. Bound commit baselines also retain base_commit
and any historical base_path for native VS Code Git URIs. An index snapshot can
reuse the fixed HEAD commit only when its blob matches. These locator fields are
generated by the tool, not additional batch inputs. Different repositories/PRs
need separate batches.
For every PR add this complete batch context:
  "pr":{"repository":"owner/name", "number":507, "head":"FULL_REVIEWED_PR_HEAD"}
repository identifies the PR-owning GitHub repository, not the source fork or
local remote. number is a positive integer; head is the full fixed reviewed OID.
The tool builds each file's HTTPS GitHub Files changed URL, including its
diff- fragment from SHA-256 of the current UTF-8 path; do not pass a complete URL.
Optional file github_anchor overrides that default with an already-observed
diff- fragment without #. No GitHub lookup is needed to generate file links.
Non-PR batches omit pr and github_anchor. Every effective PR base must be fixed,
not index. Add paired pr.branch (short source branch name) and
pr.source_repository (owner/name of the source, including a fork). The tool searches
Git-registered worktrees, including the current checkout, preferring the primary
project's .worktrees directory and then other registered locations. Matching uses
the actual branch and verified source remote, not folder names or commit equality.
Tracking identifies the source; without tracking all configured remotes must identify
that one source. Unverifiable source identity is not a branch match. Head-only input
can still locate an exact-head checkout. One match binds automatically; multiple
matches show a selection page. No usable match compares fixed base to fixed PR head
using existing Git objects. Optional batch view="snapshot" forces that fixed comparison
even when a local worktree exists. Missing objects show diagnostics and a GitHub link.
Batch view="worktree" explicitly binds repo to a user-selected or newly prepared
worktree, including a local branch alias; validate that target in the review preflight.
It never fetches, checks out, clones, or creates worktrees. Bound worktree URLs keep
the selected path after edits/commits; they do not reselect. Snapshot URLs keep both
fixed versions. Unresolved URLs retain discovery context for opening.
Validate the entire batch before starting the service.

Before PR review, run diff --inspect --input context.json with exactly
{"repo":"/absolute/worktree", "pr":{...the same complete PR context...}}.
This read-only operation starts no host and makes no network request. Output has
reviewed_head, branch, source_repository, current, worktrees, and message. current
always describes the supplied checkout, even on another branch or in an unrelated
repository; worktrees lists the matching registered checkouts using the discovery
rules above. Selecting another checkout remains the caller's decision.
Each observation reports repo, branch (null when detached), head, and:
  repository_status: related/unrelated/unknown. A recognized remote for the PR owner
    or source establishes related; absent/unrecognized remotes or missing source
    identity leave a nonmatching repository unknown. remotes contains only name
    and normalized repository (null if unrecognized), never remote credentials.
  branch_status: matching/different/detached/unknown, independent of commit equality.
    Verified tracking can identify a local alias. Missing PR source context or
    ambiguous source identity remains unknown; same-name branches alone cannot match.
  status: same/ahead/behind/diverged/unknown relative to reviewed_head; ahead and
    behind are counts or null when unavailable. This does not establish branch identity.
  dirty: boolean, or null if the local-change inspection failed.
  changes: staged/unstaged/untracked/conflicted lists, or null if unavailable. Each
    item has path and status (the corresponding Git porcelain code; conflicts use
    both columns), plus original_path for a rename/copy. A partially staged path
    occurs in both layers; conflicted paths are separate. Untracked directories
    are expanded to individual nonignored files. Paths retain literal characters.
  message: diagnostics for unavailable local-change or commit evidence; available
    evidence remains usable independently. An empty list is not an unknown result.
The supplied head must come from current authoritative PR metadata; inspection
cannot establish remote freshness from a stale input. An empty worktrees list means
no verified match, not an unrelated current repository. Discovery/identity read
errors fail with diagnostics, never an empty/clean result. Reinspect the selected
path after an authorized checkout or synchronization, before preparing live links.
The review Skill owns lettered checkout/sync choices and verification of authorized
effects; neither inspection nor browser opening performs those effects.
Output: per-file id, title, url, markdown. url and markdown identify the same
configured /diff entry (loopback by default). Use that entry for every filename link; local_web owns
VS Code detection and GitHub/HTML fallback when the browser opens it.
Alternate viewer destinations remain inside local_web's pages and responses.
No legacy localhost-link formats or alternative output fields are maintained.
Loopback links remain self-contained. Owner links use an authenticated browser
view with cached per-file comparison locators. They cannot log the owner in. Use diff --local to generate the native editor
link explicitly when owner access is configured.
Live URLs compare the fixed blob with the current on-disk path; deletion is an
absent current side and rename needs a new link. Snapshot URLs read the current
path at the fixed PR head, using base_path only for the before side. An absent
path at an existing commit is absence; missing commits/blobs are errors.
Live diffs send the selected worktree folder and both file URIs to the VS Code
desktop CLI. A validated fixed-commit Git URI uses VS Code's built-in Git provider.
Otherwise, the CLI receives a private temporary copy of the pinned blob.
Live worktree files remain the right side; absent sides use empty temporary files.
Snapshot comparisons materialize both sides without opening a worktree folder.
Live VS Code may show unsaved editor contents; live HTML reads the on-disk file.
Only the native loopback page tries VS Code. The web fallback opens an
equivalent fixed GitHub comparison when available, otherwise the HTML diff.
A dispatched request tries to close the tab;
if browser policy blocks closing, the page keeps manual fallback links.
Explicit HTML stays in the browser. CLI exit does not prove editor display.

create input: {"files":{"report.html":"captured.html","raw/data":"input.txt"},
               "public":["report.html"]}
Source paths resolve relative to that JSON file. Creation captures all bytes,
returns id/created_at/expires_at/files, starts no server and publishes nothing.
Default artifact retention is seven days; --retention-seconds is positive and
finite. publish --id explicitly exposes only declared public files and returns
their URLs. Access/publication/restart never renew expires_at. Before creation,
cleanup removes only positively owned expired groups; unknown/altered/redirected
groups are preserved. Host maintenance runs independently after binding and every
60 seconds, so slow/failed cleanup cannot block readiness or request handling.
Creation cleanup failures stop creation, preserving completed removals.
Captured groups are immutable. Additions need a new create operation; appending
scratch trees or package/download/build caches makes a group unrecognized.
Use the task or package owner's writable storage and cleanup lifecycle for those.
Each group allows at most 100 MiB payload and 1000 files. Input/metadata JSON is
limited to 1 MiB. The cache admits at most 1 GiB total file bytes and 10000 filesystem
entries (files and directories, including metadata/staging). Actual reads are
bounded during creation even if a source grows. Existing captures remain readable. Concurrent creation is serialized, over-limit
staging is removed, and existing groups are preserved. Cache-wide admission counts
unregistered content and refuses redirects. Resolve retained content with its owner.
cleanup returns elapsed_seconds, scanned_groups, removed_groups, preserved_groups
and reason counts. Add --details for per-group paths/reasons/diagnostics.
Publication failure retains the complete group; publish its ID to retry.

ensure reuses a compatible authenticated host or replaces an older one.
Session hooks also check the installation that loaded them. At the same version
a changed commit or content identity from a previously seen installation can
replace the host. An unfamiliar same-version copy is recorded for later checks.
Hook replacements keep the private-page credential and running mode. Status
reports the version and identity loaded at startup. Invalid versions and
unknown port occupation fail without stopping the host.
stop ends only the verified shared instance, when requested, never merely
because a chat ends.
Manual stop followed by ensure creates a new private-page credential.
Private readiness and setup URLs contain an instance credential; keep them private.
Readiness and setup read observations without checks or repair.
Hook/CLI startup is bounded recovery. Explicit autostart enable/disable records
the current user's login choice; status only inspects it. Windows uses a user
Startup shortcut; Linux uses a user systemd unit or XDG desktop registration.
No system service, elevation, or lingering is configured. Disabling preserves the
host used by active chats. Login registration uses a stable user-local launcher;
session Hooks refresh only its owned plugin pointer without re-enabling OS entries.
URL clicks cannot start a stopped host. Diff URLs
need no reissuing after restart but require the same worktree and Git object.
Owner review locations retire after 24 hours. Their cached fixed baselines and
snapshots do not track subsequent changes. Live locations also bind directory
identity. Preview artifacts and canonical/project records have independent lifetimes.
Failures print diagnostics and exit 1; hook failures exit 0 to preserve sessions.

Examples (<entry> is the loaded local_web resource):
  python "<entry>" diff --input batch.json
  python "<entry>" diff --inspect --input context.json
  python "<entry>" create --input files.json
  python "<entry>" publish --id artifact-ID
  python "<entry>" preview-file /home/owner/work/report.html
  python "<entry>" ensure
  python "<entry>" status
  python "<entry>" stop
''')
    commands = parser.add_subparsers(dest="command", required=True)
    ensure = commands.add_parser("ensure", help="Start/reuse the fixed-port host and return URLs.")
    ensure.add_argument("--mode", choices=("applications", "previews"), default="applications")
    commands.add_parser("status", help="Read verified live status without starting a process.")
    commands.add_parser("stop", help="Stop only the authenticated shared host.")
    cleanup = commands.add_parser("cleanup", help="Remove owned expired groups and summarize outcomes.")
    cleanup.add_argument("--details", action="store_true", help="Include per-group preservation diagnostics.")
    publish = commands.add_parser("publish", help="Publish declared files without renewing artifact expiry.")
    publish.add_argument("--id", required=True)
    capture = commands.add_parser("create", help="Capture private or explicitly publishable files.")
    capture.add_argument("--input", type=Path, required=True)
    capture.add_argument("--retention-seconds", type=float, default=artifacts.DEFAULT_RETENTION.total_seconds())
    file_preview = commands.add_parser("preview-file", help="Capture and publish one file under an authorized preview root.")
    file_preview.add_argument("path", type=Path)
    compare = commands.add_parser("diff", help="Validate a batch and return self-contained live diff URLs.")
    compare.add_argument("--input", required=True, help="JSON batch path, or - for stdin")
    diff_mode = compare.add_mutually_exclusive_group()
    diff_mode.add_argument("--inspect", action="store_true", help="Inspect PR worktree identity/freshness without starting the host")
    diff_mode.add_argument("--local", action="store_true", help="Generate a loopback editor link even with an owner proxy")
    diff_mode.add_argument("--require-review-grant", metavar="URL",
                           help="Require the current user's saved review permission for this exact owner URL")
    hook = commands.add_parser("hook", help="Record the project and restore the host from a session hook.")
    hook.add_argument("--harness", required=True, choices=("codex", "cursor", "copilot", "qoder"))
    login = commands.add_parser("autostart", help="Inspect or explicitly configure current-user login startup.")
    login.add_argument("action", choices=("status", "enable", "disable"))
    commands.add_parser("serve", help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    try:
        if args.command == "ensure":
            value = service.ensure_service(args.mode)
        elif args.command == "status":
            settings = config.load()
            state = service.load_state()
            running = service.health(state) if state else None
            value = {"config": {"path": str(settings.path), "port": settings.port,
                                "origin": settings.origin, "base_url": settings.base_url},
                     "running": bool(running), "service": service.service_info(state, running) if running else None}
            if settings.proxy_token:
                value["config"]["review_diff_authorized"] = settings.review_diff_authorized
        elif args.command == "stop":
            value = {"stopped": service.stop_service()}
        elif args.command == "cleanup":
            value = {"cleaned": True, **artifacts.cleanup_expired(details=args.details)}
        elif args.command == "create":
            value = create(args.input, args.retention_seconds)
        elif args.command == "publish":
            value = service.publish_artifact(args.id)
        elif args.command == "preview-file":
            value = preview_file(args.path, harness)
        elif args.command == "diff":
            content = sys.stdin.read() if args.input == "-" else Path(args.input).read_bytes().decode("utf-8")
            batch = json.loads(content, object_pairs_hook=artifacts._unique_object)
            value = diff.inspect(batch) if args.inspect else diff.links(
                batch, local_only=args.local, harness=harness, require_review_grant=args.require_review_grant
            )
        elif args.command == "autostart":
            value = asdict(autostart.inspect_status() if args.action == "status"
                           else autostart.configure(args.action == "enable"))
        elif args.command == "hook":
            try:
                autostart.refresh_runtime()
            except (OSError, ValueError) as error:
                print(text("SmartKit login startup refresh failed; continuing session host recovery: ",
                           "SmartKit 登录自启动更新失败，将继续恢复本机服务。")
                      + str(error), file=sys.stderr)
            context = service.hook_project(args.harness)
            if not context:
                return 0
            if args.harness in ("codex", "qoder"):
                value = {"hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": context}}
            else:
                value = {"additional_context" if args.harness == "cursor" else "additionalContext": context}
        else:
            service.serve()
            return 0
        print(json.dumps(value, ensure_ascii=True))
        return 0
    except (OSError, ValueError, OverflowError) as error:
        prefix = "SmartKit local host failed: "
        if args.command == "hook":
            prefix = text(prefix, "SmartKit 本机服务出错。")
        print(prefix + str(error), file=sys.stderr)
        return 0 if args.command == "hook" else 1
