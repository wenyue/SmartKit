# Shared live diffs on Linux

An operator can issue a 24-hour bearer link for one file in a registered worktree. Each click renders the current on-disk file against the pinned baseline. The browser uses HTTPS and displays the diff directly. Treat the complete URL as a secret until it expires.

The example systemd unit runs Uvicorn on `127.0.0.2:47821`. The local SmartKit editor service continues to use its own loopback address. Install the SmartKit `runtime/local_web` and `runtime/project_state` packages under `/opt/smartkit-shared-diff/runtime`. The service runs as the non-login `smartkit-diff` account. The local issuer owns the grant directory and the service group has read access. The tmpfiles rule removes old records independently of the per-request expiry check.

Give the service a read-only bind mount for each authorized checkout. Set its destination to `/opt/smartkit-shared-diff/worktrees/<device>-<inode>`, using the checkout directory's decimal device and inode. An unavailable or replaced mount prevents its file from being served. Each service request uses a bounded subprocess and the grant's worktree identity and fixed relative file path. The issuer verifies the original local HTML comparison and captures the immutable baseline. The public renderer reads the current file through its scoped mount and checks the captured baseline against the pinned Git object ID.

Include the nginx location in the selected HTTPS virtual host. The example mounts the isolated public service at `/smartkit/`, removes that prefix before forwarding the request, and checks the virtual host's primary name. The isolated service handles its own public routes and rejects unknown paths. Disable caching and request-path logging for this prefix at any additional proxy. Browser-facing TLS, the site's certificate lifecycle, and upstream domain access remain with the deployment owner.

Run the installed issuer as the user who can read the checkout and write grant records. Set `[local_web].base_url` to the public mount URL (for example, `https://review.example.org/smartkit`) or supply `--base-url`.

```sh
/opt/smartkit-shared-diff/issue --url "$LOCAL_DIFF_URL"
```

The issuer prints one URL after validating the local comparison. The grant record is named `<sha256-of-token>.json`. Removing that record revokes the link. Source files, credentials, and editor commands are outside the public request interface.

## Generated review links

With `local_web.base_url` configured, the `diff` CLI issues a `/diff#<grant>` link under that address. Comparison parameters stay in the grant record. The browser uses the same `/diff` path for the grant lookup and viewer. Only a valid grant can advertise the issuing loopback service. Use HTTPS and disable request logging and caching at every proxy. Share each complete URL only with its intended reviewers. Give the issuer write access to the grant directory (default `/var/lib/smartkit-shared-diff`, overridable via `SMARTKIT_DIFF_SHARES` on issuer and reader).

When moving an existing root `/diff` entry to `/smartkit/diff`, keep a temporary redirect for `/diff` and `/diff/html` until the last grants issued with those links expire (up to 24 hours). Redirect to the corresponding path under `/smartkit` without a query or fragment. Browsers carry the original fragment to that destination. Existing `/smartkit/diff/<grant>` viewer and issuer paths are covered by the new mount.

When visible, the dispatcher checks the issuing loopback port for up to 800 milliseconds. A different device, a stopped listener, or a browser that blocks local-network access uses the web viewer. Only a matching local proof and the configured browser origin permit a handoff to the editor page. Keep editor, owner checks, readiness, setup, and health off the public proxy.

Fixed PR snapshots retain both file sides. Live comparisons use the authorized read-only worktree mount and recheck the current contents before sending the browser to GitHub. Returning from GitHub, or choosing the web view explicitly, displays the HTML comparison. Shared renderer file and lifetime limits still apply.
