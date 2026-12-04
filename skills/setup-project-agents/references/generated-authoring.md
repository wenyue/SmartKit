# Generated Authoring

Setup owns the coherence of the project's Rules and Skills. The public writer owns the content and acceptance of each individual blueprint output.

## Plan the set

Read each requested blueprint from the returned `source_root`, including the whole resource directory for a Skill. Read [Artifact Relationships](../../write-rules-and-skills/references/artifact-relationships.md) from that source. SmartKit provides the shared policy and Skills, and its ordinary Skill blueprints designate project extension targets by fixed name.

Use the blueprint's refresh focus, complete existing content and qualified business-project evidence to decide what to retain, revise or retire. Account for obligations, exceptions and loading routes across generated and retained artifacts. Keep shared policy with its provider, required project policy reachable when needed, and execution procedures with the responsible Skills. Wiki pages can locate evidence; verify consequential claims with their owners. Order writers so an artifact's generated dependencies are already accepted when it is checked.

## Hand one blueprint to its writer

Invoke `smartkit:write-rules-and-skills` from `source_root/skills/write-rules-and-skills/SKILL.md` with its required same-source guidance, including `smartkit:writing-for-agents`. Every request gets one Candidate, including unchanged artifacts.

| Setup supplies | Writer returns |
| --- | --- |
| The blueprint, its complete resources and fixed-content declarations, exact authorized paths, canonical existing content and applied project evidence. | A final `COMPLETE` for the exact Candidate, including supporting files, its fingerprint, required blueprint checks and review results. |
| A common plan with responsibilities, dependencies, qualified evidence and its limits, applicable project constraints and accepted upstream handoffs. | The accepted result against that plan, or the missing input or authority that prevents acceptance. |

During upgrades the writer edits canonical files at their accepted locations. Initialization uses the session's input bundle and `GENERATED` root. A test checkout required by a blueprint supplies validation evidence. Rendered adapters, the generated Rule index and delivered assets stay with their owners.

For a staged or backed-up Candidate, the writer's mapped check takes its Candidate root, business-project target and all exact Candidate paths, including deleted endpoints. Supply accepted sibling paths sharing that root as `--context-path`. The target supplies other project context. The writer verifies fixed content against its frozen declaration and sources.

## Accept the complete result

Compare all handoffs with the common plan, retained project guidance and the actual changes, including new files. Verify required obligations, reachable loading routes, dependency order and agreement across artifacts. Run the selected writer's `scripts/check_candidate.py` on all surviving generated Markdown files together. For initialization, map the union of exact Candidate paths including deletions. For upgrades, check the files in their final project layout. Check links, fragments and active instructions against planned retirements even while the old files are present.

Return affected Candidates to their writers with the revised scope, evidence and dependencies. Refresh initialization bundles if the plan changes. Obtain a fresh `COMPLETE` for each corrected Candidate, then repeat the combined checks. Hand accepted outputs to finish or session registration only when each individual result and the whole set pass. Preserve evidence and return unresolved decisions to their owners.
