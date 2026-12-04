# Generated Authoring

Setup plans and verifies the complete set of project Rules and Skills. Each requested blueprint, including one whose outputs remain unchanged, receives its own writer assessment and final `COMPLETE`.

## Plan coverage and loading

Load every requested immutable authoring blueprint from the returned `source_root`, including the complete directory for a Skill blueprint and the entry file for a Rule blueprint. Before planning dependencies, read [Artifact Relationships](../../write-rules-and-skills/references/artifact-relationships.md) from that same source. In this plan, SmartKit is the accepted shared provider, and its ordinary Skill blueprints identify declared project extension targets by fixed name. Retain those qualified owner facts, blueprint provenance, and applicable target-owner constraints in the common plan and writer handoff; the public contract supplies common semantics without copies in individual blueprints or a dependency on repository-local maintainer Skills.

Use each blueprint's refresh preference and writing focus to assess complete existing content against qualified project evidence. Preserve valid intent, obligations, conditions, exceptions and additions; substantive changes need a blueprint requirement, project fact or demonstrated defect.

Existing `openwiki/` pages may help locate relevant source and relationships. Verify consequential facts against current canonical sources, project policy and accepted decisions. Keep execution procedures with their Skills and retain required policy loading independently of Wiki retrieval. The Setup entry handles first Wiki generation after the configuration phase.

Plan across the blueprint requests, retained project Rules, relevant Skills, applicable SmartKit global Rules and discoverable rule-led Skills. Allocate policy primarily by when project tasks and decisions need it, ahead of conceptual grouping or its historical origin. For each artifact, establish purpose, neighboring boundaries, evidence and how readers reach its responsibilities:

- **Coverage**: preserve every required obligation, with its conditions and exceptions, under an artifact or established external owner reachable before the decision.
- **Responsibility**: keep operative meaning with its canonical owner. Generated and retained artifacts must agree; a blueprint requirement cannot be reassigned or omitted to simplify the set.
- **Overlap**: distinguish context useful to different decisions from duplicate definitions or incompatible directions. Resolve ownership while retaining necessary meaning.
- **Loading**: establish supported routes for unconditional Rules and conditional rule-led Skills. Check combined loading from task context available before the policy is read, including ordinary small changes that need the policy without naming its concern. Current conversation visibility does not establish future availability.
- **Order**: establish the generation order under the shared dependency policy and resolve any conflicting responsibility allocation before releasing writer jobs. Supply the resolved order to each writer and use it for the handoffs below.

Record the resolved allocation, generation order, refresh directions, qualified evidence and owner-dependency state in a common plan. Evidence beyond the setup fingerprint needs its source and limits. Leave each writer room to organize its Candidate within the plan and blueprint. A discovery affecting neighboring responsibilities returns to Setup; it does not widen that writer's scope.

## Author each blueprint in dependency order

Invoke the public `smartkit:write-rules-and-skills` from `source_root/skills/write-rules-and-skills/SKILL.md` and use its dependencies, including `smartkit:writing-for-agents`, from that source. Give the writer one Candidate with its exact paths, complete blueprint resources, existing project content, the common plan and the accepted handoffs it depends on. Use the business project for evidence in every maintenance mode. Read existing content from its canonical source, compare its applied target and preserve independent work.

| Operation | Writer inputs and destination |
| --- | --- |
| Upgrade | Use the installed blueprints directly. Edit the accepted project paths in local modes and the selected source entry for backed-up files in repository mode. Use the final project-relative layout for validation. |
| Initialization | The [Full Session Protocol](session-protocol.md) prepares the input bundle and designates `GENERATED` as the only Candidate root. |

The writer freezes and verifies any fixed-content declarations with their source files and keeps the check results in its handoff. Follow the blueprint's required checks. An unchanged artifact can retain its exact bytes and supporting files after assessment. When a blueprint requires a separately authorized test checkout, use it for validation evidence and keep the Candidate at its assigned destination.

For each writer checking a staged or backup Candidate, use the writer's mapped-check interface with its actual Candidate root, the business target, every exact frozen Candidate path, and the exact paths of already accepted siblings that share that Candidate root as `--context-path`. Include absent or deleted endpoints in each applicable set. Leave target-only siblings outside the mapping so their links resolve against the business project. Writers own only the approved canonical sources. Rendered adapters, delivered assets and the generated Rule index keep their existing owners.

## Reconcile the complete set

Review all handoffs together with retained project guidance against the common plan. Verify covered obligations, ownership, dependency order and loading routes. Run the selected writer's `scripts/check_candidate.py` on all surviving generated Markdown files together. For initialization, use the union of exact Candidate paths in the mapped check, including deleted endpoints. For upgrades, check the actual files at their final project paths and review links, fragments and active instructions against `retired_outputs` while those files still exist.

Return any affected Candidate to a fresh writer invocation with its updated scope, evidence and accepted dependencies. Refresh initialization input bundles when the plan changes. Require a new `COMPLETE` for every corrected Candidate and rerun the combined checks on the revised set before finish or registration. Compare the actual changed files, including new ones, against the accepted handoffs and pre-existing work.

A blocked writer, missing authority or unresolved owner decision leaves the configuration incomplete. Preserve its evidence and obtain the required input from the owner. For upgrades retain the working files for repair. For initialization use the session's cancellation and recovery procedure. A writer handoff grants no authority for downstream effects.
