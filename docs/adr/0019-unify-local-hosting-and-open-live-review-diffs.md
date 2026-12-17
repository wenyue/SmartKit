# Unify Local Hosting and Open Live Review Diffs

Status: Accepted

Date: 2026-10-16

Updated: 2026-10-20. Source-branch discovery and fixed PR comparisons replace the original exact-head-only selection and immediate GitHub fallback.

Updated: 2026-11-06. VS Code diff dispatch uses the desktop CLI and the built-in Git provider.

Updated: 2026-11-30. A click on another machine keeps the same local service entry and may open a fixed published comparison when the local comparison is unavailable.

Updated: 2026-12-05. The user can configure the loopback port and the address advertised for published previews.

The recovery-only startup scope below is extended by [ADR 0022](0022-enable-explicit-current-user-login-startup-for-local-web.md), which adds explicitly authorized current-user login registration.

Human reviews need convenient editor diffs while showing subsequent local edits, and the shared hosting code now mixes process, HTTP, storage, and feature responsibilities. Unify the local runtime and use self-contained diff URLs that compare a fixed Git baseline with the current worktree, preferring VS Code and retaining GitHub and HTML fallbacks.

This decision replaces [ADR 0018](0018-share-a-local-http-service-for-smartkit-pages-and-artifacts.md)'s runtime layout, dynamic addressing, route families, fixed-snapshot display links, and historical preview compatibility. Its other ownership, preservation, and feature access boundaries remain applicable.

## Unified runtime and address

Merge `runtime/web` and `runtime/artifacts` under `runtime/local_web`, with one supported CLI and resource entry point. Keep process coordination, HTTP/security, storage, fixed Preview Artifacts, and concrete application features in focused internal modules. Add feature behavior through those modules; the existing status pages and new diff feature justify this organization without a general plugin framework. Diff interpretation and rendering remain owned by the human-review feature, independently of the generic storage and HTTP implementation.

Use `http://127.0.0.1:47821` by default. The generating machine’s SmartKit user configuration can select another loopback port for all local features. Reuse a compatible, authenticated SmartKit instance; refuse an unknown process occupying the port. Instance verification remains required before stopping a process. Existing Hooks and CLI operations start or restore the service; an ordinary HTTP click cannot start a stopped host, and this change adds no operating-system startup registration. A producer operation returns the complete usable URL without a separate Agent port query.

An optional authenticated owner ingress serves previews, browser comparisons, and status pages through this same loopback process. The `[local_web].base_url` advertises that address only when proxy authentication is configured. It is not an authorization mechanism. Owner comparison locations refer to retained file/version information and cannot replace sign-in. Live review binds the worktree identity and rechecks access against the issuing Harness's persistent user trust, registered linked worktrees, and additional SmartKit preview roots. Explicit refusals take precedence. The shared service keeps different Harnesses' grants separate. Editor commands and authenticated service health stay local. See the [deployment contract](../../runtime/local_web/deploy/README.md) for configuration and readiness checks.

Creating private temporary artifacts remains independent of starting HTTP or publishing files. Fixed Preview Artifacts retain declared public files, private-by-default contents, integrity checks, and owner-defined retention. Project observations and setup source state keep their separate ownership and lifetimes.

## Self-contained URLs

The local service provides these routes:

| Route | Meaning |
| --- | --- |
| `/diff` | Try the editor, then follow the diff fallback policy. |
| `/diff/html` | Render the local comparison directly as HTML. |
| `/preview/<id>/<file>` | Read a declared file from a fixed Preview Artifact. |
| `/readiness/<project-id>` | Read the project's recorded readiness view. |
| `/setup/<project-id>` | Read the project's setup view. |

Agents supply one batch object to the unified command: an absolute repository worktree root as a search entry, an optional default before baseline, optional complete PR identity, and a nonempty file list. Each file supplies its unique ID and target path; its title defaults to that path, and an explicit file baseline overrides the batch baseline. At least one baseline must be explicit for each file. Baselines can describe the index captured alongside a local review snapshot, an existing blob, a fixed before commit, or explicit absence; an optional per-file before path handles renames. PR identity groups the PR-owning GitHub repository, positive PR number, and full reviewed head commit. Paired source repository and source branch fields support branch-based discovery, keeping fork identity distinct from the PR owner. All effective PR baselines must be fixed rather than the mutable index. Different repositories or PRs use separate batches. An explicit snapshot view bypasses worktree discovery; an explicit worktree view binds the supplied root after the review workflow has verified the user's selected or newly prepared workspace.

The module constructs each file's HTTPS GitHub Files changed URL from that identity instead of accepting an Agent-selected complete URL. It supplies GitHub's default `diff-` fragment using SHA-256 of the current UTF-8 file path, including the new path for a rename; `base_path` selects only the before content. An optional per-file fragment overrides that default with an already-observed real diff anchor. Link generation performs no network lookups. It owns Git validation, baseline resolution, worktree discovery, URL encoding, and viewer selection. Agents need no separate worktree search, per-file blob lookup, or additional GitHub visit just to prepare links. Per-file results contain `id`, `title`, `url`, and `markdown`; both link representations identify the same local comparison or authenticated owner location. Viewer-specific destinations belong to the local module's browser pages and responses, so report generation cannot choose a direct GitHub or HTML link in place of editor-first dispatch. The batch object is the only accepted input shape; no legacy localhost-link compatibility is maintained.

Bound diff URLs carry `repo`, `path`, and `base`, plus an optional `github` fallback. `repo` identifies the selected absolute worktree root; `base` is `blob:<full-object-id>` or `absent`. A bound commit baseline also retains its fixed `base_commit` and optional historical `base_path` as a native-editor locator; the blob remains authoritative. Index snapshots retain that locator only when their blob matches the fixed HEAD commit captured during link generation. Blob-only links use file comparison without searching history for a commit. For PR context, discover Git-registered worktrees, including the current checkout, preferring the primary project's `.worktrees/` directory and then other registered locations. Match the source branch and repository through tracking identity, including a local branch alias; without tracking require an unambiguous configured source. Directory names, commit equality, and ancestry alone do not identify a source branch. Head-only contexts can still discover an exact-head checkout. Bind a single match, offer a choice for multiple matches, and otherwise compare the fixed base with the fixed PR head from existing objects. Bound URLs retain the reviewed head as context and an explicit worktree or snapshot view; only the automatic view performs discovery. Neither baseline uses a mutable index, `HEAD`, or branch name. Later local edits or commits do not reselect a bound worktree, while snapshot URLs retain both immutable sides.

Unconfigured loopback diff URLs have no registration ID, signature, signing key, or per-link record. Their local paths are visible to anyone holding the URL. The diff endpoint accepts validated, self-contained unsigned comparisons rather than claiming that a link was previously issued. Service-control authentication and other features' private access remain separate responsibilities.

Loopback diff links have no seven-day expiry and survive service restarts without a per-instance lookup or link credential. Local display remains usable only while the referenced worktree and Git object remain available. A URL does not retain a Git object against garbage collection; an unavailable object is reported as an unavailable baseline, never replaced by the latest content or an empty baseline. Only already-existing Git objects and an explicit absent baseline are supported: link creation does not write new objects, fetch, clone, or persist arbitrary before bytes. Ordinary Preview Artifact retention is unchanged.

## Current comparison and opening behavior

A live display compares the fixed baseline against the URL's current target path. HTML reads the on-disk worktree; VS Code opens the real file and may display an existing unsaved editor buffer. Identify the current commit and dirty state separately from the reviewed PR head. Bind the URL to that path; when the worktree still exists but the file has disappeared, show deletion. A renamed file needs a new link. A missing repository or a failed read is not interpreted as deletion. The link does not follow renames or substitute the review-time after snapshot. A snapshot display reads the current path at the fixed PR head and the historical before path only at the fixed baseline; it never reads the current worktree file. Missing Git objects remain errors, while an absent path at an existing commit represents a real absent side.

For a live comparison, pass the selected worktree folder and both resources to the VS Code desktop CLI. VS Code can reuse an existing window opened on that folder or open the folder according to its window settings. A multi-root workspace can be open under its own workspace file, so targeting a folder can open it separately.

Prefer a native `git:` URI when the retained fixed commit and historical path still identify the pinned blob. If the historical path redirects, replacement refs are present, a configured text converter could change the baseline, or the fixed commit is unavailable, use a private temporary copy of the pinned blob. Use the actual worktree file when present and materialize absent sides as empty files. A fixed PR snapshot compares both committed sides as private temporary files without opening a worktree folder. Temporary execution files have their own cleanup lifecycle.

The desktop CLI acknowledges dispatch separately from rendering. A launch with an unknown display outcome keeps the web fallback available and avoids a second editor launch.

If VS Code is unavailable or dispatch fails, open the SmartKit HTML comparison. Both local and owner HTML views offer a manual GitHub link in a new tab when the displayed content matches a fixed published comparison. For live owner views, capture the published file digest at link creation and compare it with the displayed bytes at render time. Wide containers show two columns and narrow containers show deletions followed by insertions. After a successfully dispatched launch request, attempt to close the current tab with the standard `window.close()` API. Browser policy may refuse; in that case keep the launch status and a manual HTML fallback. Dispatch and automatic closing do not prove that the editor displayed the diff. When the local comparison cannot be read, including when the worktree path uses another operating system's syntax, the receiving service handles the same review link. A user-initiated top-level navigation redirects to the fixed GitHub comparison only when the link names a remotely published comparison. Other requests receive a local explanation with a manual link only when a fixed destination is available. A fixed snapshot names the verified PR head; a live link carries publication evidence only if the fixed remote comparison exists and the reviewed file matches it. The marker describes the comparison at generation time, not later local edits. A live link without that evidence, an equal base and head, or a blob baseline that cannot be mapped to a commit is not automatically redirected. An older PR link without a fixed head may offer a labeled manual link to the current PR, not a substitute for the reviewed version. That historical compatibility route has been retired; PR links now require an exact head.

Display never fetches, switches branches, creates, or synchronizes worktrees. An authenticated owner can read unpublished changes only in a bound worktree beneath a configured root. An unavailable comparison is never replaced by fabricated content.

HTTP GET only displays content. Editor launch uses a protected same-origin POST, with loopback/Host/Origin checks and protection against framing or speculative navigation triggering a launch. Validate the worktree, relative target, object type, and actual file containment. Request parameters cannot select an executable or supply arbitrary command arguments. Keep untrusted preview scripts isolated from trusted feature operations. Ingress authentication does not authorize a remote editor launch.

## Review workspace preflight

Expose the same read-only source-branch discovery through `diff --inspect`, without starting the service or querying the network. Report each matching workspace's current commit, dirty state, and same/ahead/behind/diverged/unknown relationship to the caller-supplied authoritative head. Inspection failures remain failures or explicit unknown observations, never empty or clean evidence. The caller obtains fresh PR or remote metadata; cached tracking refs alone cannot establish freshness.

The human-review Skill owns interpretation and the user's lettered choices before review starts. A missing workspace prompts creation, fixed review without creation, or cancellation. A noncurrent or unknown workspace prompts a supported synchronization or preservation choice. Creation uses its existing owner, synchronization needs a concrete preservation plan, and both require user selection. Verify any selected operation and refresh the PR comparison and Viewed filter before fixing review evidence. An explicit fixed view must survive later link preparation, and a verified chosen workspace must remain explicitly bound even if it uses a local branch alias. Ordinary local unstaged reviews retain their existing scope without mandatory remote synchronization.

## Compatibility and review evidence

Update all source consumers, resource metadata, Hooks, launchers, help, Rules, and Skills together. Retire the old CLI paths, cache readers, registrations, and URL compatibility rather than preserving an old-version interface or mixed-version service protocol. Old preview caches need not remain readable. This does not authorize deletion of project configuration, setup ownership records, readiness observations, canonical documents, or unrelated files.

The display change does not relax review-action evidence. Retain the reviewed snapshots needed for report examples, `pass` staging checks, PR Viewed version checks, and re-review. Later worktree edits appearing in a diff are not automatically reviewed or authorized for staging, publishing, or PR operations.
