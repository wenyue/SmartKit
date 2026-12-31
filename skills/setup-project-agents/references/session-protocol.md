# Initialize in one session

## Preflight

Use the user’s explicit Setup invocation and the entry’s source, project, Agent and CodeGraph steps. A maintenance prerequisite grants no permission. Check authority for private temporary storage, external Skill fetches, runtime preparation, authoring and target writes. Preserve accepted source changes and keep the persistent configuration checkout outside session cleanup.

```text
python "<skill-root>/scripts/workflow.py" start --target "<target>"
```

`start` validates and freezes installed SmartKit without fetching it. Declared external Skills can require private temporary checkouts. Noninteractive fetches run without ambient Git configuration, credential helpers, proxies, SSH or askpass state. On failure preserve diagnostics and resolve source, schema or external input problems before a fresh start.

Keep `session` as `SESSION`, `generated` as `GENERATED`, the request, `source_root`, `source_fingerprint`, versions and migrations. Verify the request against accepted intent and read selected guides from that installation.

## Preserve frozen inputs

Keep installation, requests, external snapshots and repository source identity and evidence unchanged. Target evidence covers consumed configuration, ownership, managed assets, current and recorded generated destinations and Skill directories, Rule and rule-led Skill metadata, Agent sources, native membership and content, Codex declarations and in-target references and affected native settings.

Preserve unrelated work. Git history, index, CodeGraph runtime and index, caches, logs and unused files remain outside the freeze. For any frozen change, even separately authorized, [cancel and reassess](#recover). Leave another operation’s claimed session intact.

## Register accepted files

Follow [blueprint verification](generated-authoring.md). For requests needing a writer, save the nonempty UTF-8 common plan outside `GENERATED` in the session. Prepare inputs before registration.

```text
python "<skill-root>/scripts/workflow.py" writer-inputs --session "<SESSION>" --plan "<SESSION>/common-plan.md"
```

Use command help for fields. Supply original provenance, complete blueprint paths and digests and existing content including project-owned support. Copies grant no extra scope. Correct plan inputs while evidence holds. If the command is missing, retain diagnostics, cancel and repair the installation before restarting.

Verify individual handoffs against restored or staged bytes. Register each request once. Repeat `--output` for every final file. Use the first form for a complete accepted request from the applied repository backup. It stages project-relative files into `GENERATED` without overwriting work. Use the second for already staged outputs.

```text
python "<skill-root>/scripts/workflow.py" register --session "<SESSION>" --reuse --request-id "<ID>" --output "<ENTRY>" --output "<MIRROR>"
python "<skill-root>/scripts/workflow.py" register --session "<SESSION>" --request-id "<ID>" --output "<ENTRY>" --output "<MIRROR>"
```

Registration seals paths and digests. Retry input errors only for unregistered requests after claim release and inspection of any cleanup residue. For semantic changes after registration starts, cancel and restart. Verify all registered bytes and complete combined checks before finish.

## Finish once

Keep exclusive access to source and target through application and recovery. If CodeGraph idle-exited, repeat authorized preparation for this target and harness before the first attempt.

```text
python "<skill-root>/scripts/workflow.py" finish --session "<SESSION>"
```

Finish checks live readiness, frozen inputs, outputs and ownership. Failed readiness blocks application and version advancement. In repository mode it saves generated sources first, then applies and verifies target convergence.

After convergence and successful session cleanup, guarded updates record `setupVersion` while preserving other `.agents/config.json` values. Repository mode also updates the receipt for the resulting entry and identical source configuration bytes when selected, keeping backup scope unchanged. Verify `source_mode: installed`, matching source evidence, cleanup and the entry’s local success checks. Publication follows separately.

## Recover

Before finish, cancel for blocked generation, failed checks, drift or unresolved declaration, ownership or digest conflicts.

```text
python "<skill-root>/scripts/workflow.py" cancel --session "<SESSION>"
```

If cancellation fails stop and report the unchanged error. After failed finish retain source work, report original and rollback failures and inspect actual source, target and receipt. Resolve the cause before a fresh session.

- Target rollback attempts to preserve third-party edits and restore pre-finish state. Source saves and runtime preparation are separate.
- Even failed finish attempts cleanup after claiming the session. On cleanup failure preserve residual session and claim as evidence. Never reuse or cancel them. Remove only verified residue within recovery authority.
- Preparation or cleanup failure leaves the prior version. After cleanup, final updates can fail independently across filesystems. Recovery restores only its own still-matching writes. Preserve conflicts.
