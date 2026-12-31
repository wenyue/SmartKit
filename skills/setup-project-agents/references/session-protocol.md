# Full Session Protocol

For the first successful baseline, keep one private session from `start` through registration. End it once with `finish` or `cancel`.

## Preflight

Follow the Setup entry’s input, Matt context, Agent and CodeGraph steps before `start`. The user must invoke Setup explicitly. A maintenance prerequisite alone grants no authority. Preserve earlier accepted source changes and evidence.

Check existing authority separately for private system temporary storage, configured external Skill fetches, runtime preparation, generated authoring and target writes. Repository setup includes scoped publication after local success under the maintenance contract. Releases, unrelated installations and downstream effects need separate authority.

`start` validates and freezes the installed SmartKit implementation without fetching SmartKit. External Skill snapshots still require access to their declared repositories. Their noninteractive fetches can create and remove private temporary checkouts and run without ambient Git configuration, credential helpers, proxies, SSH or askpass state.

Apply accepted project inputs through `smartkit:maintain-project-config` before freezing. The persistent configuration checkout may hold unique unpublished work. Keep it outside session cleanup.

## Start one frozen session

```text
python "<skill-root>/scripts/workflow.py" start --target "<target-root>"
```

On failure stop, preserve diagnostics and correct rejected source, schema or external inputs within authority before a fresh invocation. On success retain `session` as `SESSION`, `generated` as `GENERATED`, the request, `source_root`, `source_fingerprint`, setup versions and migrations. Verify the complete blueprint request against accepted intent and read any selected guides from that installation before authoring.

### Distinguish frozen setup evidence from unrelated work

Keep the installed source, request, external snapshots and generation requests immutable. In repository mode preserve the configuration source identity and evidence too. The target fingerprint covers consumed project configuration, ownership and managed assets, generated Skill directories and destinations (current and recorded), Rule and rule-led Skill metadata, Agent sources and native membership and contents, project Codex declarations and in-target references, and affected native configuration.

Preserve unrelated work. Git history and index state, CodeGraph index and runtime state, caches, logs and unused project files remain outside the freeze. For any frozen change, including a concurrent configuration source edit or a separately authorized change, [cancel and reassess](#stop-and-recover) before restarting.

Keep the returned private session until its terminal operation. If another operation holds its claim, preserve it and stop rather than competing for the attempt.

## Prepare session inputs and register accepted outputs

For requests needing a writer, save the common plan in the session outside `GENERATED` and prepare inputs before any registration.

```text
python "<skill-root>/scripts/workflow.py" writer-inputs --session "<SESSION>" --plan "<SESSION>/common-plan.md"
```

Use `--help` for bundle fields, paths and checks. Pass the original provenance, complete blueprint directory with relative paths and byte digests, and all existing content including project-owned support. Copied evidence grants no extra scope. If the command is missing, retain the diagnostic, cancel and resolve the installation issue before a fresh invocation.

Follow [Generated Authoring](generated-authoring.md). Before registering, verify all individual handoffs and compare the accepted bytes with staged or restored files. If all outputs are staged, run combined checks now.

Register each request once. Use the first form for staged writing. For a whole accepted request from an applied repository backup, use the second form to stage the restored bytes in `GENERATED` without overwriting staged work. Repeat `--output` for the entry, mirror and every supporting file. Reuse requires project-relative paths.

```text
python "<skill-root>/scripts/workflow.py" register --session "<SESSION>" --request-id "<ID>" --output "<PATH>"
python "<skill-root>/scripts/workflow.py" register --session "<SESSION>" --reuse --request-id "<ID>" --output "<ENTRY>" --output "<MIRROR>"
```

Registration seals the complete path list and digests for finish, including in repository mode. The private bundles remain in the session until cleanup. Correct a plan-input error before registration while frozen evidence is intact. Retry a registration-input error only for an unregistered request after its claim was released and any reported cleanup residue inspected. If semantic correction is needed after registration begins, cancel and restart from accepted inputs.

## Finish once

Confirm every request is registered. If any used `--reuse`, verify the staged bytes against the accepted handoffs and run the combined checks now. Cancel on failure. Require CodeGraph readiness. If the daemon idle-exited, rerun authorized `setup-codegraph` for the same target and harness before the first finish attempt. Keep exclusive access to planned source and target paths through application and recovery. Guards cannot close the gap between a check and a write.

```text
python "<skill-root>/scripts/workflow.py" finish --session "<SESSION>"
```

`finish` checks live CodeGraph readiness without preparing it, then verifies frozen inputs, outputs and ownership. Failed readiness prevents application and version advancement. In repository mode it saves accepted generated sources to the entry before applying and checking convergence on the target.

After convergence the launcher prepares the final `.agents/config.json` with the new `setupVersion` and all other values preserved. In repository mode it also prepares the receipt fingerprinting the resulting entry, plus identical source configuration bytes only if that file is already selected. Backup scope stays unchanged.

Only after successful session cleanup does the launcher apply these guarded updates. They can span filesystems and fail independently. Verify the Setup entry’s local finish criteria against the retained source root and fingerprint. `finish` performs no commit or push. Publish only after success using the persistent checkout and retained evidence.

## Stop and recover

Before a finish attempt, cancel on unresolved declarations, ownership or digest conflicts, drift or blocked generation.

```text
python "<skill-root>/scripts/workflow.py" cancel --session "<SESSION>"
```

Correct the cause through its owner before a fresh session. If cancellation fails, stop and report the failure unchanged.

After a finish failure preserve saved source changes and report the original error, every rollback failure and remaining source, target and receipt state. Runtime preparation is outside the transaction. Start a fresh session after recovery.

- Target application rollback attempts to restore pre-finish state while preserving detected third-party changes. It cannot establish that a source save was undone.
- Even a failed finish attempts cleanup after claiming the session. For failed cleanup retain the exact residual session and claim as evidence. Never reuse, finish or cancel it. Resolve only verified workflow residue within recovery authority.
- Preparation or cleanup failure leaves the previous `setupVersion`. If the final update fails after cleanup, recovery restores only its own writes whose current bytes still match the expected result. Preserve conflicts. Earlier generated-source saves and target application have separate outcomes.
