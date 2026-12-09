# One SmartKit service behind an owner-authenticated ingress

Run the regular SmartKit Local Web Service on Linux as the user who owns the workspace and cache. Keep the listener on its default loopback address, `127.0.0.1:47821`, or use the user's configured loopback port. The HTTPS ingress and the loopback clients use this same process. No separate HTTP server, grant directory, or per-worktree mounts are needed.

## Configure the service

In the user's SmartKit `config.toml`, configure:

```toml
[local_web]
base_url = "https://smartkit.example.org/smartkit"
proxy_token_file = "/home/owner/.config/smartkit/proxy-token"
preview_roots = ["/home/owner/work"]
```

- `base_url` is the browser-visible HTTPS address, including any mount prefix. A URL alone does not enable remote access or change the loopback default.
- `proxy_token_file` contains a random 32-byte token as 64 lowercase hexadecimal characters and an optional final newline. Create it with the service user's ownership and no group or other permissions. Supply the same value to the ingress through its private configuration. This token authenticates the proxy to the service. It is not the owner's login credential and must never be sent to the browser.
- `preview_roots` lists absolute directories, without symlink components. Use the narrowest directories that contain the intended repositories and files. An empty list permits published cache files and status pages but no new remote diff or directory preview. `preview-file PATH` captures a single regular file without symbolic or hard links under these roots and publishes the immutable capture. It does not add a directory listing or an endpoint that accepts arbitrary disk paths.

Regular `create` and `publish` still use the owner's cache and explicit declaration of preview files. Published files retain their original expiry and content hash. Remote review URLs name CLI-created comparison records retained for 24 hours. They require sign-in on every request according to the ingress session policy. Live comparisons look up the current same-named regular file under the original worktree, including normal editor saves that replace the file. The preview root and worktree identities must still match. Intermediate paths cannot redirect through symlinks. Link generation uses local Git metadata, including the common Git directory of a linked worktree, so use locally trusted repositories. Fixed comparisons retain both selected sides rather than reading a later checkout. Removing a root prevents new read or capture operations there and invalidates its live locations. Already captured previews and fixed comparisons persist until expiry. Replacing the proxy token invalidates previously issued remote diff locators but not published artifact IDs.

## Connect the ingress

Reuse an existing identity check only after confirming that it authenticates the intended owner. The [Nginx location example](smartkit-owner.nginx.conf) expects an internal authorization subrequest that returns a successful status **only** for that owner. A login that accepts other accounts is insufficient. Wire the subrequest to the deployment's verified authentication mechanism and provision the private token include before enabling the location. Without a known identity check, keep the remote route disabled.

The proxy must protect the entire prefix, strip it once for the backend, send the configured external Host, and overwrite `X-SmartKit-Proxy` from private configuration only after authentication. Do not add an unauthenticated route to the upstream or forward arbitrary Host or identity headers. Preserve the browser's Origin when supplied. Keep request paths out of logs and disable caching for the prefix at every layer. Do not forward the owner's browser session or bearer credentials to SmartKit after the ingress check. A path prefix is not a browser origin boundary. Use a dedicated HTTPS origin when other paths on the host serve untrusted applications or executable user content. Use a shared origin only after verifying that all its same-origin scripts are trusted.

The same address supports published previews, authenticated browser diffs, readiness and setup. Editor launch and process health remain loopback-only. Use `diff --local` for an explicit native editor link when owner access is configured. There is no cross-origin callback to a desktop listener and no anonymous share endpoint.

## Verify before switching and keep a safe rollback

1. Install the intended runtime and verify the running process uses it. If necessary, restart the owned instance with its supported CLI during the authorized change window. Verify loopback status, published preview, and native live diff using the new binary under the same owner account. Test the HTTPS prefix with a disposable equivalent proxy, then with synthetic content and a controlled sign-in against the real ingress before activating it for normal use.
2. Verify that the authenticated owner can open a published preview, a live comparison, and a fixed comparison under the same prefix. Verify anonymous and other signed-in users are refused, forwarded identity headers cannot be forged, and remote editor launch and health are denied. Test a disallowed file, a replaced worktree, and a published artifact whose bytes changed.
3. Switch the protected prefix to the loopback listener only after the checks pass. Verify the live target, the proxy's authenticated routing and Host handling, and local functionality before retiring the old service and mounts. Existing anonymous grant links are not upgraded. Regenerate them as owner links. Existing published artifact URLs can use the same prefix if their content remains available in the owner's cache.
4. If owner authentication, routing, or file isolation fails, disable the remote prefix and leave verified loopback access in place. Do not restore an anonymous legacy route as fallback. A rollback that restores remote access must keep the same verified owner gate. Manage any old credentials and records separately under the deployment's retention policy.
