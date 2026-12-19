# Generated Authoring

Setup owns the coherence of the project's Rules and Skills. The public writer owns the content and acceptance of each individual blueprint output.

## Plan the set

Read each requested blueprint from the returned `source_root`, including the whole resource directory for a Skill. Read [Artifact Relationships](../../write-rules-and-skills/references/artifact-relationships.md) from that source. SmartKit provides the shared policy and Skills, and its ordinary Skill blueprints designate project extension targets by fixed name.

For each generated Rule or Skill, plan an operative English entry and its Simplified-Chinese sibling. An English-only entry in an older handoff needs its companion even when the English bytes remain valid. For a generated Skill, also pair every English supporting Markdown file authored or updated within the authorized output scope. Preserve independently owned resources outside that scope. Project-owned artifacts outside the generation requests gain mirrors when separately authored or explicitly migrated.

Use the blueprint's refresh focus, complete existing content and qualified business-project evidence to decide what to retain, revise or retire. Account for obligations, exceptions and loading routes across generated and retained artifacts. Keep shared policy with its provider, required project policy reachable when needed, and execution procedures with the responsible Skills. Wiki pages can locate evidence; verify consequential claims with their owners. Order writers so an artifact's generated dependencies are already accepted when it is checked.

## Hand one blueprint to its writer

Invoke `smartkit:write-rules-and-skills` from `source_root/skills/write-rules-and-skills/SKILL.md` with its required same-source guidance, including `smartkit:writing-for-agents`. Every request gets one Candidate, including unchanged artifacts.

Read the bundled [Simplified-Chinese mirrors](../../write-rules-and-skills/references/chinese-mirrors.md) reference from that writer. For initialization, use the frozen request's entry and `mirror` destinations. For upgrades, verify that the accepted output selection includes the corresponding pair. Freeze and hand off both exact paths, all scoped Skill supporting files and their planned mirrors. A Rule request has only the entry and its mirror.

| Setup supplies | Writer returns |
| --- | --- |
| The blueprint, its complete resources and fixed-content declarations, exact authorized paths, canonical existing content and applied project evidence. | A final `COMPLETE` for the exact Candidate, including supporting files, its fingerprint, required blueprint checks and review results. |
| A common plan with responsibilities, dependencies, qualified evidence and its limits, applicable project constraints and accepted upstream handoffs. | The accepted result against that plan, or the missing input or authority that prevents acceptance. |

During upgrades the writer edits canonical files at their accepted locations. Initialization uses the session's input bundle and `GENERATED` root. A test checkout required by a blueprint supplies validation evidence. Rendered adapters, the generated Rule index and delivered assets stay with their owners.

For `prepare-worktree-environment`, give the writer the business checkout and frozen `HEAD` separately from the Candidate root. Require the blueprint's pre-installation lifecycle evidence for the complete current fingerprint, including unchanged and scriptless Candidates. Pass full Setup's disposable worktree creation and cleanup authority through to the testing roles without asking again about the test path, branch or scoped disposal. Verify authority for preparation effects separately. Acceptance leaves the authoring location unchanged and grants no early application.

When a repository backup selects individual English files, check whether its manifest covers each new companion. For any companion outside the current selection, obtain acceptance for the exact target-relative path through `smartkit:maintain-project-config` and include it in the backup selection before inspecting and applying the authored changes. Preserve the rest of the selected scope.

For a staged or backed-up Candidate, the writer's mapped check takes its Candidate root, business-project target and all exact Candidate paths, including deleted endpoints. Supply accepted sibling paths sharing that root as `--context-path`. The target supplies other project context. The writer verifies fixed content against its frozen declaration and sources.

Resolve mirror links using destinations reachable in this Candidate, accepted sibling context or the retained target. If a later sibling mirror or its anchor is still unavailable, link to the reachable canonical destination and record the temporary fallback for reconciliation. If neither destination resolves, revisit the generation order or the owning writer’s scope before accepting the Candidate.

## Accept the complete result

Compare all handoffs with the common plan, retained project guidance and the actual changes, including new files. Verify required obligations, reachable loading routes, dependency order and agreement across artifacts. Run the selected writer's `scripts/check_candidate.py` on all surviving generated Markdown files together. For initialization, map the union of exact Candidate paths including deletions. For upgrades, check the files in their final project layout. Check links, fragments and active instructions against planned retirements even while the old files are present.

Verify every required entry pair and the mirrors of all newly authored or updated English Skill support documents. Confirm that discovery and required Rule loading select the English entries. Recheck temporary link fallbacks against the complete outputs. If the planned Chinese destination and fragment are now reachable, have the referring writer update the link and return a fresh handoff.

Return affected Candidates to their writers with the revised scope, evidence and dependencies. Refresh initialization bundles if the plan changes. Obtain a fresh `COMPLETE` for each corrected Candidate, then repeat the combined checks. Hand accepted outputs to finish or session registration only when each individual result and the whole set pass. Preserve evidence and return unresolved decisions to their owners.

During initialization, register each English entry, its Chinese mirror as a supporting output and every other accepted output for that request. During upgrades, use the complete accepted output selection for final verification and finish.
