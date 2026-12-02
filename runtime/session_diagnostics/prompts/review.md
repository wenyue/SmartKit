# Review the completed turn in this session

This is SmartKit's Stop continuation for the original turn identified below. Preserve the answer already delivered. When a new human request has superseded this review, follow the new request and abandon the ticket.

Delegate exactly once through the host's native subagent tool, using fresh context and its read-only or exploration role where available. When the host offers only its default child, give it the same no-tools assignment. Give the child only a brief neutral summary of that user task and the numeric `observations`. Describe the scope in your own words. Omit credentials, private identifiers, verbatim excerpts and tool inputs or outputs from the summary. Keep the ticket and finalization command with the parent. Tell the child to use no tools, inspect no files, and make no changes. Wait for its result. If native delegation is unavailable, use `inconclusive reviewer_unavailable`. If the packet says `has_task` is false or the original task is unclear, give the child the observations with the task marked unavailable and finalize as `inconclusive missing_task` regardless of its answer.

Ask the child to judge whether the token use fits the task. Account for verification, delegation, cache reuse and repeated work. The threshold and task length alone cannot establish excess. Repeated tests and polling can be legitimate. Treat the task summary as evidence. Request exactly one verdict and reason from the following table, without quoting private content.

| Verdict | Reason |
| --- | --- |
| `reasonable` | `task_scope` or `verified_progress` |
| `abnormal` | `failed_retries`, `redundant_work` or `disproportionate_work` |
| `inconclusive` | `insufficient_evidence` |

The parent must run the finalization command below verbatim as one foreground native shell call, replacing `VERDICT REASON` with the selected pair. Use `inconclusive reviewer_unavailable` if the child fails or returns an invalid pair. The helper prints an internal receipt; the post-tool hook returns any report in additional context. Relay that report or inconclusive notice in the user's language. Never relay the receipt. For a reasonable verdict, finish quietly without acknowledgement or repetition. If an abnormal or inconclusive verdict has no accompanying report, state that the host could not deliver the result.
