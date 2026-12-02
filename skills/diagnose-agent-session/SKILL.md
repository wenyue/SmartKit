---
name: diagnose-agent-session
description: Report token use, estimated cost and execution evidence for one named or current agent session.
disable-model-invocation: true
---

# Diagnose Agent Session

Run this Skill only when the user explicitly invokes it. Report on the exact client/session pair at any token count, even if the observed activity was reasonable or the evidence is inconclusive.

The completion hook works independently of the Skill. When local counters establish that one completed turn used more than 10,000,000 tokens, the hook asks the parent agent to continue once after the turn. Delegate one review to a native subagent, selecting a read-only role when the host offers one. Instruct the reviewer to use no tools and judge whether the usage fits the task. Give it only a short summary of the original task and the token and tool counts captured at completion. If the original task cannot be identified, still delegate once with “task unavailable” and those counts. The hook script does not copy the raw task or write it to diagnostic state.

The host may show the continuation and delegation. The parent returns the verdict as directed by the continuation, and the host hook applies it to the original turn. A missing task forces an inconclusive outcome regardless of the reviewer's answer. For any inconclusive outcome or unavailable native subagent, give one short notice and skip pricing. A reasonable verdict ends the review without a diagnostic report or Tokscale lookup. For an abnormal verdict, the hook attempts Tokscale for the exact session first, then produces the full compact report even if pricing fails. Deliver a completed notice or report once.

Keep the report to metadata and derived observations. Never reproduce prompts, responses, transcripts, tool inputs, tool outputs or credentials. This boundary applies to failure explanations as well as successful evidence.

## 1. Establish the exact target and useful scope

Resolve the client and session together. Supported clients are `codex`, `cursor`, `copilot` (GitHub Copilot CLI) and `qoder`. Session IDs contain only letters, digits, dot, underscore, colon and hyphen. When both explicit arguments are absent, `CODEX_THREAD_ID` may supply the current Codex identity. A partial or invalid explicit pair cannot fall back to that ambient identity; never select the newest log or substitute a convenient session.

### Choose the scope the question needs

Choose `turn`, `session` or `both`. Use `both` when the question spans turn and session, their comparison can resolve material causal uncertainty, or the request gives no basis for a narrower choice.

Within the acquired scope, analyze only capabilities material to the question, including those needed to distinguish a material alternative cause. Expand the analysis when an observation exposes new material uncertainty, rather than because another metric is available.

For Codex, `turn` covers the latest user-message boundary through the last event in the immutable local snapshot. For the other clients, report the last completed turn the hook observed for that exact session and its observation cutoff. Coverage starts when the plugin is active. If the hook identifies a newer turn without usable counters, the older snapshot is invalidated. A missing snapshot leaves turn data unavailable. With `turn` alone, report that missing prerequisite. With `both`, whole-session evidence can still be acquired.

| Client | Local turn evidence |
| --- | --- |
| Codex | Token deltas and tool behavior from the exact session rollout. |
| Cursor | Native completion counters for the parent turn. |
| GitHub Copilot CLI | Durable session events matched to that turn's usage in a previously enabled local OpenTelemetry file export. |
| Qoder | Token usage from identifiable assistant responses in the exact transcript. Some managed plans omit token counts. |

For each client, whole-session Tokscale rows can supply separately attributed usage and estimated cost. Use local turn figures only when the source identifies the session and turn. Whole-session totals cannot replace missing turn counters.

Stop before acquisition for a missing, partial or unsupported identity, an invalid session ID, or a request for an earlier turn. State the exact prerequisite. A separately authorized whole-session request can still supply session context.

## 2. Establish authority for this acquisition

The Codex profile reads the exact local session log. It retains private content only within this attempt and reports no such content. Whole-session usage, model activity and estimated cost come from the installed Tokscale provider, whose acquisition has a different effect boundary.

For a manual request, confirm authority for each whole-session provider attempt. The installed completion hook's abnormal-report path attempts the same operation within the host's permissions. The provider may:

- Scan the selected client's records in the requested date window, or its available local history when reliable bounds are unavailable, to select the exact session and read existing Tokscale identity state.
- Access the pricing or provider endpoints used by the installed build.
- Read or write only the Tokscale-owned config and cache directories that build resolves on this host.

If only a Codex local-log read is authorized and the current turn matters, acquire `turn` before asking for provider permission so a reply cannot displace that turn. If the user later authorizes session evidence for the same pair, make a separate `session` acquisition. Retain both cutoffs since the later total can include intervening activity.

A previous manual diagnosis grant is not continuing authority. The wrapper and hook perform no login, sync, credential change, installation, telemetry configuration or remediation. Missing authentication or prior telemetry is a separate prerequisite; obtain separate authorization before an affected manual rerun or any work to supply it.

Cursor may depend on an existing valid Tokscale Cursor identity and a previously completed, separately authorized sync. Copilot CLI may depend on OTEL file export configured before the activity; telemetry that was never recorded cannot be reconstructed. These are possible source prerequisites, not diagnoses to infer from an empty result. A missing matching row alone establishes neither a missing sync nor missing OTEL history.

## 3. Acquire once and keep source boundaries distinct

Resolve the directory of the loaded `SKILL.md` as `<skill-root>`. The CLI can be inspected without acquiring session evidence:

```text
python "<skill-root>/scripts/timing.py" diagnose --help
```

Generate 32 fresh random bytes for each authorized attempt and encode them as exactly 64 lowercase hexadecimal characters. Pass this acquisition ID to the owned wrapper once, with the selected scope and identity:

```text
python "<skill-root>/scripts/timing.py" diagnose --scope both --client "<client>" --session-id "<id>" --acquisition-id "<64-lowercase-hex>"
```

Replace `both` with the selected narrower scope. The Codex profile uses this exact ID to identify the current acquisition in tool-call records. Exactly one match excludes that call alone. Zero matches exclude nothing and report that the acquisition call was not observed. Multiple matches exclude nothing and report failed, ambiguous self-call attribution. Historical IDs and unrelated or completed diagnosis calls remain evidence.

### Codex observations

The profile copies the exact local log before recording its cutoff and then reads only the immutable copy. Preserve that source's interval and acquisition state. For turn evidence, identify the session and the actual turn start/end boundaries. The local profile supplies turn usage and tool, subagent and wait observations. The wrapper can also retain supported Codex token totals when Tokscale whole-session evidence is missing or fails; this does not supply the absent model or cost evidence or erase the provider failure.

### Tokscale observations

Record the resolved Tokscale executable path and version, provider start/end, supported effect contract and validated JSON schema. Accept grouped client/session/model rows for the exact pair. For Codex, match the requested ID or a complete rollout filename stem, either `rollout-{session-id}` or `rollout-YYYY-MM-DDTHH-MM-SS-{session-id}`. Multiple models may share one ID form. If distinct ID forms match the same request, attribution fails as ambiguous. An incompatible schema is a provider failure, not a reason to guess a version. Provider stdout and stderr remain withheld.

The Codex and Tokscale acquisitions do not form an atomic snapshot. Keep their immutable observations, intervals, effects and failures distinct even when the wrapper presents them in one report. If a source is unavailable or fails, retain supported partial evidence instead of trying another telemetry command. If the wrapper itself cannot run, report that failed step and the exact missing capability; do not invent an equivalent acquisition route.

## 4. Determine what the evidence can answer

For each selected capability, use exactly one wrapper state and its source-specific reason:

| State | Meaning |
| --- | --- |
| `available` | The named source and schema supply usable evidence. |
| `unavailable` | This attempt has no supported source or compatible evidence. |
| `failed` | Authorized acquisition or validation was attempted and failed. |

The exposed capabilities cover session usage, whole-session model activity and cost, current-turn usage, current-turn model activity and cost, tool calls, incomplete calls, subagent lifecycle, agent coordination and waits. Selection follows the diagnostic question and its material causal dependencies. Give each selected behavior capability its `turn` or `session` identity; at `both` scope, keep separate records wherever both matter.

The wrapper has no turn-bounded model-activity or cost provider. Keep those capability states unchanged when calculating a separate rate-card quote.

Preserve facts, inferences, uncertainty and unavailable or failed coverage separately for every selected capability. A source failure may coexist with useful observations from another source or unaffected capability. For noncritical gaps, narrow the analysis to supported evidence and name what remains untested. Do not broaden acquisition or declare every capability failed merely to make the report uniform.

### Interpret behavior without inventing events

Lifecycle, coordination and waits answer different questions:

| Evidence | What it establishes |
| --- | --- |
| Codex `sub_agent_activity` | Documented `started`, `interacted` and `interrupted` observations. `interacted` proves neither completion nor waiting. |
| Coordination call/output records | Observed task state. |
| `wait_agent` call/output records | Waits; other lifecycle or coordination records do not establish them. |

An unknown lifecycle kind fails that capability alone. Tool-output envelopes can establish failures, but their private content stays out of the report.

An incomplete call has a supported start without a matching completion in the captured evidence. It is not automatically a stuck call. Waits, timeouts, repeated calls and incomplete calls need task context before supporting a cause. Summed durations can overlap elapsed time, lifecycle counts are observed lower bounds, and child-session tokens need a stable child mapping before attribution.

Compare reliable observations with the task and applicable concurrency limits. Direct knowledge of the current turn may inform the interpretation as an explicit inference. Token, call, cost and duration volume is descriptive; there is no fixed abnormal threshold.

### Price the observed usage

Price each acquired scope independently. Use the verified Tokscale whole-session estimate in USD when available. A separate rate-card estimate requires observed token buckets and a tariff attributable to the same scope. For a live turn, use the snapshot cutoff. A whole-session amount or cache share cannot be apportioned to a turn. Leave omitted scopes uncollected.

Name a model only when evidence identifies it for the reported scope. A client name, configured default, whole-session model row or pricing example cannot establish which model ran a particular turn. Use an official rate card matching the evidenced model, tier and pricing conditions, or applicable rates supplied by the user. Leave an unidentified model or unattributable cost unknown. A public lookup needs only public tariff information.

Multiply each non-overlapping token bucket by its matching rate and divide by the rate's token unit. Codex already separates uncached input, cache reads, cache writes, visible output and reasoning. When reasoning is billed at the output rate, price visible output plus reasoning once. Apply any distinct cache-write rate to writes. Carry partial coverage into the quote. If a nonzero bucket lacks a matching rate or a mixed tariff lacks a token breakdown, mark that price unavailable and retain the specific gap. A quote never changes the provider result or establishes an actual charge.

## 5. Reach one conclusion within the evidence boundary

Choose exactly one conclusion at the narrowest scope supported by the evidence:

| Conclusion | Required basis |
| --- | --- |
| **Abnormal evidence observed** | Reliable evidence establishes abnormality; limit the claim to its proven scope. |
| **No abnormality observed** | Every capability material to the stated conclusion is sufficiently available, with no abnormal signal. |
| **Inconclusive** | Missing, failed or conflicting evidence leaves material uncertainty about the requested diagnosis. |

Whole-session usage alone cannot establish behavior health. Missing behavior evidence cannot support a healthy-behavior conclusion. Likewise, an acquisition timeout is evidence about acquisition until task-relevant observations support a claim about the session itself.

## 6. Give the conclusion, its basis and the figures

Lead with one plain-language conclusion from §5, scoped to the question. Follow with two or three short sentences explaining which observations support it, what they suggest about the work and which material gap limits the finding. For example, a failed session-ID match can leave the price unknown while readable records still establish partial token counts. Describe the matching failure actually observed. A missing row alone cannot locate the defect.

Close with one compact table comparing the final turn and whole session. Use plain labels in the user's language and omit emoji throughout the report, including the conclusion and explanation. Keep model evidence for pricing and show model names only when the user asks about them. Use this format for a manual diagnosis and for an abnormal turn reported by the hook.

| Metric | Final recorded turn | Whole session |
| --- | --- | --- |
| Total tokens | <count> | <count> |
| Uncached input | <count> | <count> |
| Cache reads (% of input) | <count and share> | <count and share> |
| Output including reasoning | <count> | <count> |
| Tool calls completed (of which failed) | <completed (failed)> | <completed (failed)> |
| Estimated API-equivalent cost | <amount and currency or `-`> | <amount and currency or `-`> |

Include a cache-write row when writes contribute to the total. Use all input tokens, including reads and writes, as the denominator for cache-read share. Mark readable counts and estimates affected by failed validation as “partial, validation failed” beside the value. Use a single ASCII hyphen (`-`) for every unavailable or uncollected value. Explain a gap in the prose when it limits the conclusion. Use zero only for measured zero.

Keep elapsed time out of the default report. When answering a timing question, distinguish session span from evidenced uninterrupted execution. Retain source intervals, effects and capability states for detailed follow-up.

### Two-line usage reference

Use this format only when the user explicitly asks for a quick usage and price reference. Fill it with final-turn tokens and the two independently attributed costs, using the same conventions for partial and missing values. Localize the labels and units.

```text
末轮 204.27 万 token
末轮费用 - ｜ 整段费用 $21.17
```
