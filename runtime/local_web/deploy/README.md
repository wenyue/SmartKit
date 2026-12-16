# One SmartKit service behind an owner-authenticated ingress

Run the regular SmartKit Local Web Service on Linux as the user who owns the workspace and cache. Keep the listener on its default loopback address, `127.0.0.1:47821`, or use the user's configured loopback port. The HTTPS ingress and the loopback clients use this same process. No separate HTTP server, grant directory, or per-worktree mounts are needed.

## Configure the service

In the user's SmartKit `config.toml`, configure:

```toml
[local_web]
base_url = "https://smartkit.example.org/smartkit"
proxy_token_file = "/home/owner/.config/smartkit/proxy-token"
```

- `base_url` is the browser-visible HTTPS address, including any mount prefix. A URL alone does not enable remote access or change the loopback default.
- `proxy_token_file` contains a random 32-byte token as 64 lowercase hexadecimal characters and an optional final newline. Create it with the service user's ownership and no group or other permissions. Supply the same value to the ingress through its private configuration. This token authenticates the proxy to the service. It is not the owner's login credential and must never be sent to the browser.

## Select preview directories

Use the `local_web` entry supplied by the current SmartKit session for remote diffs and `preview-file`. It reads the issuing Harness's persistent user settings. No extra SmartKit setting is needed for trusted projects. The following sources stay separate even when multiple sessions share one web service.

| Session | Default user file | Directory override | Trust field |
| --- | --- | --- | --- |
| Codex | `~/.codex/config.toml` | `CODEX_HOME` | `projects."<path>".trust_level` set to `trusted` or `untrusted` |
| GitHub Copilot CLI | `~/.copilot/config.json` | `COPILOT_HOME` | `trustedFolders` |
| Qoder CLI | `~/.qoder/settings.json` | `QODER_CONFIG_DIR` | `permissions.trustDirectories` |

- Optional `preview_roots` under `[local_web]` adds directories for all sessions. For example, use `preview_roots = ["/home/owner/reports"]`. Cursor and direct calls to the generic `__main__.py` use only these roots. An empty list still permits trusted projects in supported sessions.
- Only user-level persistent entries count. A project cannot grant itself access through its settings. Session-only approvals and Qoder's `permissions.additionalDirectories` do not grant preview access.
- Linked worktrees inherit the main checkout's directory decisions, including those for its parent folders, when the worktree's `.git` file and the main checkout's `.git/worktrees` registration point to each other. Explicit refusal by the issuing Harness takes precedence over any grant, including `preview_roots`. In Codex, mark a worktree `untrusted` to exclude it.
- Give the CLI and service the same user configuration directories. Each live link records which Harness issued it. An unreadable or malformed user file blocks that Harness's preview checks. A missing file supplies no grants or refusals. When the service resolves another configuration path, the live link is unavailable.
- Use absolute non-root directories without symlink components. `preview-file PATH` captures a single regular file without symbolic or hard links and publishes the immutable capture. It does not add a directory listing or an endpoint that accepts arbitrary disk paths.

Regular `create` and `publish` still use the owner's cache and explicit declaration of preview files. Published files retain their original expiry and content hash. Remote review URLs name CLI-created comparison records retained for seven days. They require sign-in on every request according to the ingress session policy. Live comparisons look up the current same-named regular file under the original worktree, including normal editor saves that replace the file. The preview root and worktree identities must still match. Intermediate paths cannot redirect through symlinks. Link generation uses local Git metadata, including the common Git directory of a linked worktree, so use locally trusted repositories. Fixed comparisons retain both selected sides rather than reading a later checkout. SmartKit rechecks access when opening live comparisons. To revoke access, remove any covering explicit roots and revoke trust in the issuing Harness. Already captured previews and fixed comparisons persist until expiry. Replacing the proxy token invalidates previously issued remote diff locators but not published artifact IDs.

## Connect the ingress

Reuse an existing identity check only after confirming that it authenticates the intended owner. The [Nginx location example](smartkit-owner.nginx.conf) expects an internal authorization subrequest that returns a successful status **only** for that owner. A login that accepts other accounts is insufficient. Wire the subrequest to the deployment's verified authentication mechanism and provision the private token include before enabling the location. Without a known identity check, keep the remote route disabled.

The proxy must protect the entire prefix, strip it once for the backend, send the configured external Host, and overwrite `X-SmartKit-Proxy` from private configuration only after authentication. Do not add an unauthenticated route to the upstream or forward arbitrary Host or identity headers. Preserve the browser's Origin when supplied. Keep request paths out of logs and disable caching for the prefix at every layer. Do not forward the owner's browser session or bearer credentials to SmartKit after the ingress check. A path prefix is not a browser origin boundary. Use a dedicated HTTPS origin when other paths on the host serve untrusted applications or executable user content. Use a shared origin only after verifying that all its same-origin scripts are trusted.

The same address supports published previews, authenticated browser diffs, readiness and setup. Editor launch and process health remain loopback-only. Use `diff --local` for an explicit native editor link when owner access is configured. There is no cross-origin callback to a desktop listener and no anonymous share endpoint.

## Enable the password-only session

The session profile is optional. On the dedicated HTTPS origin, set
`owner_login_socket = "/run/smartkit-owner-verify/verify.sock"` in `[local_web]`
alongside `proxy_token_file`. The sign-in page asks for a password and checks the
existing credential for the fixed account `smartkit`.

- Install the [password verifier](smartkit-password-verifier.nginx.conf) only on
  a Unix socket in a private directory accessible to the SmartKit service user.
  Reuse the existing single-account htpasswd file. Point the verifier's
  `root` at the installed directory containing `smartkit-owner-password-ok.txt`.
  The verifier listens only on the private socket. Use normal logging levels
  and keep credential-bearing request headers out of logs.
- Use the [session proxy](smartkit-owner-session.nginx.conf) in the dedicated
  HTTPS virtual host. Its private include sets `X-SmartKit-Session-Proxy` to the
  existing backend token and overwrites incoming copies of that header. The
  example protects root and legacy `/smartkit/` paths through the same session.
  Set `base_url` to the bare HTTPS origin, such as `https://smartkit.example.org`,
  to generate root-mounted links. Keep the legacy location for existing links.
  Configure cache bypass for the origin at every proxy, including error pages.
- The login cookie is host-only, Secure, HttpOnly and SameSite=Lax. Use a
  dedicated hostname for the session profile because HTTPS ports on the same
  hostname share cookies. Sign-in and sign-out require the exact HTTPS Origin.
  The single owner shares an eight-attempt budget per minute. The setup and
  readiness pages link to logout. By default sessions expire after eight hours
  and end on service restart or logout. In this default mode, restart SmartKit
  after changing the password to invalidate existing sessions.
- To remember browsers across restarts, set `owner_session_password_file` in
  `[local_web]` to the absolute path of the **same single-account htpasswd file**
  used by the Nginx verifier. Use a regular file, without symlinks. The service
  user needs permission to stat the file. Keep Nginx file caching disabled for the verifier. The service checks
  the file identity and timestamps, so updating or replacing the password file
  invalidates remembered sessions, even during sign-in. Metadata changes can
  also require signing in again. A missing or inaccessible file blocks access.
- Enable this option only for trusted browsers. SmartKit stores up to 32 keyed
  session digests in `owner-sessions.json` in its private state directory.
  New sign-ins evict the oldest entry at capacity. Logout revokes the current
  browser. Restarting the service does not revoke remembered browsers.
  The server imposes no time limit. Successful page visits renew the browser
  cookie for up to 400 days. Clearing site data, browser privacy limits or a
  long absence can require signing in again.
- Stage the private verifier and updated runtime under the current protected
  ingress. Activate the socket setting and the session proxy together. Each
  profile uses its own trusted header, so a mismatch between deployment and
  runtime returns a denial. To roll back, reapply the Basic ingress and remove
  `owner_login_socket`. Validate both sides of the switch with disposable
  credentials before updating production.

## Verify before switching and keep a safe rollback

1. Install the intended runtime and verify the running process uses it. If necessary, restart the owned instance with its supported CLI during the authorized change window. Verify loopback status, published preview, and native live diff using the new binary under the same owner account. Test the HTTPS prefix with a disposable equivalent proxy, then with synthetic content and a controlled sign-in against the real ingress before activating it for normal use.
2. Verify that the authenticated owner can open a published preview, a live comparison, and a fixed comparison under the same prefix. Verify anonymous and other signed-in users are refused, forwarded identity headers cannot be forged, and remote editor launch and health are denied. Test a disallowed file, a replaced worktree, and a published artifact whose bytes changed.
3. Switch the protected prefix to the loopback listener only after the checks pass. Verify the live target, the proxy's authenticated routing and Host handling, and local functionality before retiring the old service and mounts. Existing anonymous grant links are not upgraded. Regenerate them as owner links. Existing published artifact URLs can use the same prefix if their content remains available in the owner's cache.
4. If owner authentication, routing, or file isolation fails, disable the remote prefix and leave verified loopback access in place. Do not restore an anonymous legacy route as fallback. A rollback that restores remote access must keep the same verified owner gate. Manage any old credentials and records separately under the deployment's retention policy.
