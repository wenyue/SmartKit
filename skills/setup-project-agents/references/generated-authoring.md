# Generated Authoring

Setup owns the coherence of the project's Rules and Skills. The public writer owns the content and acceptance of each individual blueprint output.

## Plan the set

Read each requested blueprint from the returned `source_root`, including the whole resource directory for a Skill. Read [Artifact Relationships](../../write-rules-and-skills/references/artifact-relationships.md) from that source. SmartKit provides the shared policy and Skills, and its ordinary Skill blueprints designate project extension targets by fixed name.

For each generated Rule or Skill, plan an operative English entry and its Simplified-Chinese sibling. An English-only entry in an older handoff needs its companion even when the English bytes remain valid. For a generated Skill, also pair every English supporting Markdown file authored or updated within the authorized output scope. Preserve independently owned resources outside that scope. Project-owned artifacts outside the generation requests gain mirrors when separately authored or explicitly migrated.

Use the blueprint's refresh focus, complete existing content and qualified business-project evidence to decide what to retain, revise or retire. Account for obligations, exceptions and loading routes across generated and retained artifacts. Keep shared policy with its provider, required project policy reachable when needed, and execution procedures with the responsible Skills. Wiki pages can locate evidence; verify consequential claims with their owners. Accept dependencies before checking their consumers.

## Decide which requests need writing

During initialization, reuse a whole accepted Candidate from a repository backup when all its outputs, including the entry, mirror and support, match the applied files under [Ownership](ownership.md). Verify against the current blueprint, fixed content, project evidence and common plan. Check the restored Markdown in place with the writer’s `scripts/check_candidate.py`. Reuse only review evidence still valid for this exact Candidate. Obtain missing checks and reviews through the writer. Do not redraft unchanged files.

Every request needs an accepted writer result and current blueprint acceptance, including the full `prepare-worktree-environment` lifecycle even for unchanged files. A receipt alone cannot supply this evidence. If a request needs writing, use one Candidate for the whole request. Never mix staged edits and reuse within a request.

## Hand one blueprint to its writer

Invoke `smartkit:write-rules-and-skills` from `source_root/skills/write-rules-and-skills/SKILL.md` with its required same-source guidance, including `smartkit:writing-for-agents`. For review of restored files use the exact applied Candidate in place, read-only. If changes are needed, return to the authoring route before any edits.

Read the bundled [Simplified-Chinese mirrors](../../write-rules-and-skills/references/chinese-mirrors.md) reference from that writer. For initialization, use the frozen request's entry and `mirror` destinations. For upgrades, verify that the accepted output selection includes the corresponding pair. Freeze and hand off both exact paths, all scoped Skill supporting files and their planned mirrors. A Rule request has only the entry and its mirror.

| Setup supplies | Writer returns |
| --- | --- |
| The blueprint, its complete resources and fixed-content declarations, exact authorized paths, canonical existing content and applied project evidence. | A final `COMPLETE` for the exact Candidate, including supporting files, its fingerprint, required blueprint checks and review results. |
| A common plan with responsibilities, dependencies, qualified evidence and its limits, applicable project constraints and accepted upstream handoffs. | The accepted result against that plan, or the missing input or authority that prevents acceptance. |
| For `prepare-worktree-environment`, the business checkout and frozen `HEAD` separately from the Candidate root. Give the testing roles full Setup's scoped permission to select, create and clean up a disposable worktree for the attempt. Verify and pass along the separate grants for preparation effects. | The blueprint's acceptance evidence for the complete current fingerprint before installation. |

During upgrades the writer edits canonical files at their accepted locations. New initialization writing uses the session’s input bundle and `GENERATED` root. A disposable worktree supplies validation evidence only. It leaves the authoring location unchanged and grants no early application. Rendered adapters, the generated Rule index and delivered assets stay with their owners.

In repository mode check that the manifest covers each new companion. For any companion outside the current selection, obtain acceptance for the exact target-relative path through `smartkit:maintain-project-config` and include it in the backup selection before inspecting and applying the authored changes. Preserve the rest of the selected scope. Settle any scope change before freezing initialization inputs.

For a staged or backed-up Candidate, the writer's mapped check takes its Candidate root, business-project target and all exact Candidate paths, including deleted endpoints. Supply accepted sibling paths sharing that root as `--context-path`. The target supplies other project context. The writer verifies fixed content against its frozen declaration and sources.

Resolve mirror links using destinations reachable in this Candidate, accepted sibling context or the retained target. If a later sibling mirror or its anchor is still unavailable, link to the reachable canonical destination and record the temporary fallback for reconciliation. If neither destination resolves, revisit the generation order or the owning writer’s scope before accepting the Candidate.

## Accept the complete result

Compare all handoffs with the common plan, retained project guidance and the actual changes, including new files. Verify required obligations, reachable loading routes, dependency order and agreement across artifacts. Run the selected writer’s `scripts/check_candidate.py` on all surviving generated Markdown together. For upgrades check the final project layout. For initialization map the union of exact Candidate paths including deletions from `GENERATED` to the business target. If any request uses `--reuse`, registration stages those files, so run this combined check after registration and before finish. Check links, fragments and active instructions against planned retirements even while the old files are present.

Verify every required entry pair and the mirrors of all newly authored or updated English Skill support documents. Confirm that discovery and required Rule loading select the English entries. Recheck temporary link fallbacks against the complete outputs. If the planned Chinese destination and fragment are now reachable, the referring writer must correct the link and return a fresh handoff.

For corrections after registration begins, cancel the session first. Return affected Candidates to their writers with the revised scope, evidence and dependencies. Refresh initialization bundles if the plan changes. Obtain a fresh `COMPLETE` for each correction and repeat combined checks. Preserve evidence and return unresolved decisions to their owners.

Finish only when individual and combined checks pass. Use the complete accepted output selection for upgrades.
