# Generated Authoring

Use this during the full setup configuration session, before registration. Every current catalog blueprint receives a complete assessment, including artifacts whose fingerprints and outputs are unchanged. Setup owns coherence across the resulting project set; individual writer results cannot establish it.

## Plan coverage and loading

Load every requested immutable authoring blueprint from the frozen `source_root`, including the complete directory for a Skill blueprint and the entry file for a Rule blueprint. Before planning dependencies, read [Artifact Relationships](../../write-rules-and-skills/references/artifact-relationships.md) from that same frozen source. In this plan, SmartKit is the accepted shared provider, and its ordinary Skill blueprints identify declared project extension targets by fixed name. Retain those qualified owner facts, blueprint provenance, and applicable target-owner constraints in the common plan and writer handoff; the public contract supplies common semantics without copies in individual blueprints or a dependency on repository-local maintainer Skills.

For each generated Rule or Skill, plan an operative English entry and its Simplified-Chinese sibling. An English-only entry in an older handoff needs its companion even when the English bytes remain valid. For a generated Skill, also pair every English supporting Markdown file authored or updated within the authorized output scope. Preserve independently owned resources outside that scope. Project-owned artifacts outside the generation requests gain mirrors when separately authored or explicitly migrated.

Use each blueprint's refresh preference and writing focus to assess complete existing content against qualified project evidence. Preserve valid intent, obligations, conditions, exceptions and additions; substantive changes need a blueprint requirement, project fact or demonstrated defect.

Existing `openwiki/` pages may help locate relevant source and relationships. Verify consequential facts against current canonical sources, project policy and accepted decisions. Keep execution procedures with their Skills and retain required policy loading independently of Wiki retrieval. The Setup entry handles first Wiki generation after the configuration phase.

Plan across frozen requests, retained project Rules, relevant Skills, applicable SmartKit global Rules and discoverable rule-led Skills. Allocate policy primarily by when project tasks and decisions need it, ahead of conceptual grouping or its historical origin. For each artifact, establish purpose, neighboring boundaries, evidence and how readers reach its responsibilities:

- **Coverage**: preserve every required obligation, with its conditions and exceptions, under an artifact or established external owner reachable before the decision.
- **Responsibility**: keep operative meaning with its canonical owner. Generated and retained artifacts must agree; a blueprint requirement cannot be reassigned or omitted to simplify the set.
- **Overlap**: distinguish context useful to different decisions from duplicate definitions or incompatible directions. Resolve ownership while retaining necessary meaning.
- **Loading**: establish supported routes for unconditional Rules and conditional rule-led Skills. Check combined loading from task context available before the policy is read, including ordinary small changes that need the policy without naming its concern. Current conversation visibility does not establish future availability.
- **Order**: establish the generation order under the shared dependency policy and resolve any conflicting responsibility allocation before releasing writer jobs. Supply the resolved order to each writer and use it for the handoffs below.

Record the resolved allocation, generation order, refresh directions, qualified evidence and owner-dependency state in a common plan. Evidence beyond the setup fingerprint needs its source and limits. Leave each writer room to organize its Candidate within the plan and blueprint. A discovery affecting neighboring responsibilities returns to Setup; it does not widen that writer's scope.

## Prepare evidence and invoke the pinned writer

Run `workflow.py writer-inputs` as shown in the Skill entry. Read its `--help` for inputs, bundle fields, path resolution and mechanical checks. Use only a successful result.

The bundle copies each blueprint's complete resource scope with its relative layout and byte digests, alongside complete existing artifact bytes, including project-owned support. The request retains original source provenance. These copies neither authorize edits nor require every file to become generated output; the blueprint, ownership and writer's frozen Candidate scope determine that choice. Preparation performs no writing assessment and cannot qualify the common plan's evidence.

Invoke `smartkit:write-rules-and-skills` from `source_root/skills/write-rules-and-skills/SKILL.md` and load its required references from that same source, including `smartkit:writing-for-agents`. Use the business-project context, the immutable blueprint as accepted task/spec input, and `GENERATED` as the request root. Repository maintenance does not replace business-project evidence with the configuration repository's own layout or conventions. Resolve complete existing content from the selected authoring source and compare its applied target evidence before freezing; preserve any unadopted target changes. Supply the common plan, complete current content, qualified ownership/loading evidence and dependency state. Ambient or target-checkout writers cannot replace this pinned route.

Read the bundled [Simplified-Chinese mirrors](../../write-rules-and-skills/references/chinese-mirrors.md) reference from that pinned writer. Use the frozen request's entry and `mirror` destinations for the required pair. Include both exact paths and all scoped Skill supporting files and their planned mirrors in the writer's freeze and handoff. A Rule request has only the entry and its mirror.

For each handoff, supply the pinned writer's mapped-check inputs as follows:

| Input | Required value |
| --- | --- |
| `<candidate-root>` | `GENERATED`. |
| `<target-root>` | The immutable request's actual business-project target. |
| Candidate path list | Every exact frozen Candidate-relative path, including deleted or absent endpoints. |
| `--context-path` | Every already accepted sibling Candidate's exact frozen paths, including deleted or absent endpoints. |

Read the check entry's `--help` for the option contract. Keep the Candidate's final target-relative layout and delegate validation in the final destination namespace to the pinned writer's supported mapped-check interface. Mapping supplies read context for validation, not permission to mutate the target.

Pass the copied blueprint and its resource root as accepted task inputs. When the blueprint declares fixed content, its writer Controller accepts and freezes that declaration and its sources under the writer's generic contract, supplies the comparison command, and retains the result with the Candidate handoff. Setup transports the complete source; it does not interpret the declaration or duplicate field checks. The same blueprint and writer can be used outside setup; this session adds allocation, set reconciliation and application authority.

Each request receives exactly one Candidate under the public writer's own scope, validation, review and result protocol. Run jobs in the common plan's generation order so every referrer's checks receive its already accepted generated dependencies as context. Consume only an individual `COMPLETE` whose exact Candidate paths lie beneath `GENERATED` and satisfy that blueprint, retaining required evidence in its handoff. Blueprint readiness terminology is not a substitute.

Resolve mirror links using destinations reachable in this Candidate, accepted sibling context or the retained target. If a later sibling mirror or its anchor is still unavailable, link to the reachable canonical destination and record the temporary fallback for reconciliation. If neither destination resolves, revisit the generation order or the owning writer’s scope before accepting the Candidate.

A writer may use a separately authorized test worktree for blueprint validation. Use that checkout only to gather validation evidence for the writer handoff. Keep the Candidate under `GENERATED` and make any corrections there through the writer's scoped review workflow.

An unchanged artifact needs the same assessment and `COMPLETE`; the writer may return a verified exact copy with all supporting files that remain part of it. Matching bytes avoid target rewrites. Ownership governs retirement: omitting a recorded supporting output is not reuse.

## Reconcile before registration

Compare all generated outputs together with retained Rules and relevant Skill/global policy against the common plan. Look for lost obligations, stale evidence, conflicting owners, duplication and broken loading routes. Verify the required entry pairs and every newly authored or updated English Skill support document against its Chinese mirror. Confirm discovery and required Rule loading select the English entries. Revisit temporary link fallbacks against all accepted outputs. Where a planned Chinese destination and fragment are now reachable, obtain a fresh scoped writer handoff for the referring Candidate before registration. Confirm that generated Skill dependencies still follow the planned order. Resolve the combined result before registering anything.

As the final reconciliation gate before registration, run the pinned writer's check entry once over every surviving generated Markdown file. Supply `GENERATED`, the business target, and the union of every request's exact frozen Candidate paths, including deleted endpoints, so mapped links are checked against the complete proposed final set.

A Candidate-caused failure returns to every affected writer through a fresh invocation and requires a fresh `COMPLETE`; do not repair the Candidate in place. Repeat reconciliation and this whole-set gate after corrections until it passes.

If reconciliation changes the plan, prepare a fresh input bundle and provide relevant current handoffs to the affected writers. Every correction goes through a distinct public-writer invocation with a newly frozen single-Candidate scope; obtain a fresh `COMPLETE` for every changed Candidate, including affected earlier outputs. Leave accepted Candidates unchanged behind their handoffs. Repeat until every request and current handoff agrees with the reconciled plan.

In repository mode, accepted writer outputs remain staged under `GENERATED` through review and registration. Writers author only canonical project sources within their frozen scope, leaving direct target writes, rendered adapters, delivered assets and the generated `Project rules` section to their existing owners. Finish saves accepted sources before the ordinary target apply; it also persists selected configuration results under [Maintain Project Config](../../maintain-project-config/SKILL.md). Full-file backup selection does not enlarge writer scope or rendering ownership. This persistence belongs to setup's accepted application, not a writer's downstream permission.

Before registration, confirm each staged output still matches its accepted writer handoff. Register each final request once using its ID and every output from that handoff, including the English entry and its Chinese mirror as a supporting output; `register --help` supplies path syntax. Registration seals the complete output list and byte digests in the private session; it does not certify semantic coherence. Finish checks the exact set and digests and carries verified bytes through source saving and target application. Once all requests are registered, proceed to `finish`.

## Handle corrections and unavailable inputs

Plan-input errors can be corrected before registration while frozen evidence remains intact. A registration-input error may be corrected and retried only while that request is still unregistered and its claim was released. Inspect any reported claim/bundle cleanup residue before another operation. Bundles remain private session inputs until terminal cleanup.

A semantic correction discovered after registration begins requires cancellation and restart; neither modifying registered outputs nor replacing a registration is a correction route. Source or target drift follows the same frozen-session rule.

If the pinned source lacks `writer-inputs`, preserve its diagnostic, cancel and select an updated source through a fresh setup invocation. Do not mutate the frozen source or substitute an ambient implementation.

A writer `NEEDS_INPUT` or `BLOCKED`, missing required authority/dependency/access/role, or a necessary correction outside the frozen generation requests stops generation. Preserve the precise dependency and evidence, then cancel under [Stop and Recover](session-protocol.md#stop-and-recover); register no partial work. Use the public writer's owner-dependency/user-assistance route to obtain separately authorized canonical corrections, then restart from accepted inputs. Neither the pinned source nor installation caches are correction targets.

Authoring grants no downstream effect authority. Establish that separately under the session protocol, including cancellation when an authorized effect changes frozen target evidence.
