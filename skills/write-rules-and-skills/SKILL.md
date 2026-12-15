---
name: write-rules-and-skills
description: Write and revise Rules and Agent Skills, or maintain their Simplified-Chinese mirrors.
---

# Write Rules and Skills

For English authoring and revision, the Author and the Quality Reviewer each apply **`smartkit:writing-for-agents`**. It guides how the Author designs the reader's path through the task and how Quality independently assesses that path. Aim for the minimum guidance that makes ordinary capable readers very likely to share the intended understanding in normal use. Preserve accepted outcomes, consequential boundaries, and the explanations readers need even when they take more words.

Limit Candidates and mirror mappings to files owned by the Rule or Skill. A Skill's `AUTHORING.md` counts as supporting Markdown. Project ADRs stay outside both scopes even when the Rule or Skill links to them or you revise them in the same change.

For requests limited to mirrors of final English sources, go directly to [mirror maintenance](#maintain-mirrors-of-final-english-sources). This workflow grants no downstream publishing, installation, out-of-scope translation, commit, or other authority.

## Establish one Candidate and its design

Each request to author, revise or rewrite English guidance produces one **Candidate**: a Rule or Skill and its scoped supporting resources. The active Agent is the Controller; read the [Controller contract](references/controller.md) to establish the request, authority, evidence, and completion conditions. One resident [Author](references/author.md) owns the design and writing through repairs. Before assigning the writing to the Author, check that you and the user share the understanding this task requires.

In every project, pair the operative English entry and each English supporting Markdown file written or revised in scope with a Simplified-Chinese sibling by default. Create missing mirrors when revising an English-only artifact and update existing ones with their sources. Honor an explicit user exception within the owner's permissions or a different requirement from the owner. Establish ownership and write authority for each path, including any existing file at a proposed mirror destination, before freezing the Candidate.

For a bilingual Candidate, the Controller supplies the complete [Simplified-Chinese mirrors](references/chinese-mirrors.md) reference to the Author and Reviewers and freezes the exact source and mirror paths and operations together. The Author translates the stable English text and synchronizes any later repair before checks.

For a rewrite, reconsider content, structure, and mechanisms from the artifact's current goals and necessary constraints, including file layout and Skill metadata. Retain sound choices when justified; polishing existing sentences alone does not complete a rewrite. When rewriting this Skill, its complete pre-write instructions govern the current invocation.

Read a target Skill's `AUTHORING.md` when present. Create or update it only for a deliberate trade-off that a future writer is likely to undo and whose accidental reversal would be costly. Skip obvious or easily reversed choices. Record the decision and reason; add alternatives or consequences only when worth remembering. Ordinary use of the target does not load this record.

## Review a complete, checked version

After a complete draft passes required checks, obtain three judgments:

| Perspective | Question |
| --- | --- |
| [Quality](references/quality-reviewer.md) | Can the intended reader understand and use it well? |
| [Change](references/change-reviewer.md) | Does the change preserve or deliberately revise the right meaning? |
| [Correctness](references/correctness-reviewer.md) | Does it fulfill the actual request, and will its prescribed behavior work? |

Reviewers apply the [common conduct](references/reviewer.md) and their professional contracts. They identify evidenced defects; the Author chooses the repair. The Controller selects the required independent identities, keeps judgments tied to the same version, and routes user-owned questions. Correctness decides whether behavior needs observation and, when it does, commissions a bounded [Runner](references/runner.md) and evaluates the results before returning `PASS`.

## Close with evidence

Repeat writing, checks, and review within the agreed iteration budget. Keep acceptance standards fixed; optional improvements need not delay an accepted result. Return `COMPLETE` only when all required checks and all three reviews pass on the same final Candidate. Otherwise return `NEEDS_INPUT` or `BLOCKED`, identify the unresolved dependency, and preserve evidence.

Use the [Controller's final handoff checklist](references/controller.md#finalize-and-hand-off) to assemble the response.

## Maintain mirrors of final English sources

When the request concerns only Simplified-Chinese mirrors, use the complete [Simplified-Chinese mirrors](references/chinese-mirrors.md) reference from this Skill. A request can cover one artifact or a batch. Establish the authorized source-to-mirror mappings and exact create, update, move or delete operations before writing. Preserve independently owned files at conflicting destinations and report the missing authority.

Keep the English sources unchanged. Apply the reference directly, verify the resulting translations and links, run required checks and report changed paths, results and unresolved dependencies. The mirror-only request ends here without creating an authoring Candidate or convening its Reviewers.
