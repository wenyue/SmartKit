# Shared live diffs on Linux

An operator can issue a 24-hour bearer link for one file in a registered worktree. Each click renders the current on-disk file against the pinned baseline. The browser uses HTTPS and displays the diff directly. Treat the complete URL as a secret until it expires.

The example systemd unit runs Uvicorn on `127.0.0.2:47821`. The local SmartKit editor service continues to use its own loopback address. Install the SmartKit `runtime/local_web` and `runtime/project_state` packages under `/opt/smartkit-shared-diff/runtime`. The service runs as the non-login `smartkit-diff` account. The local issuer owns the grant directory and the service group has read access. The tmpfiles rule removes old records independently of the per-request expiry check.

Give the service a read-only bind mount for each authorized checkout. Set its destination to `/opt/smartkit-shared-diff/worktrees/<device>-<inode>`, using the checkout directory's decimal device and inode. An unavailable or replaced mount prevents its file from being served. Each service request uses a bounded subprocess and the grant's worktree identity and fixed relative file path. The issuer verifies the original local HTML comparison and captures the immutable baseline. The public renderer reads the current file through its scoped mount and checks the captured baseline against the pinned Git object ID.

Include the nginx location in the selected HTTPS virtual host. Disable caching and request-path logging for this prefix at any additional proxy. The example checks the virtual host's primary name. Browser-facing TLS, the site's certificate lifecycle, and upstream domain access remain with the deployment owner.

Run the installed issuer as the user who can read the checkout and write grant records. Set `[local_web].base_url` to the public HTTPS authority or supply `--base-url`.

```sh
/opt/smartkit-shared-diff/issue --url "$LOCAL_DIFF_URL"
```

The issuer prints one URL after validating the local comparison. The grant record is named `<sha256-of-token>.json`. Removing that record revokes the link. Source files, credentials, and editor commands are outside the public request interface.
