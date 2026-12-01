# Authoring Decisions

## Separate readiness from permission

The workflow keeps these as independent conditions because either can be missing. A user instruction cannot make an unsupported method ready, and completed investigation does not authorize implementation. The decision table exposes the distinction without requiring a new approval when both conditions already hold.

## Carry authorization through the conversation

Questions during execution update the active plan rather than automatically reopening approval. The explicit-change and compatibility boundaries remain firm so continuity cannot silently become authority to change the accepted result.

## Put general software execution in Implement

The Rule governs readiness, authorization, changes to agreed outcomes, recovery, and verification across tasks. The [Implement Skill](../../../skills/implement/SKILL.md) applies those decisions to software interfaces, defects, and review once a software change is authorized. This keeps the detailed guidance available before code changes and avoids loading it on every advisory, research, or specialized task. A governing project or specialized workflow supplies its own execution path.

## Keep ordinary lookup separate from artifact-producing research

A factual answer often needs a primary-source check, while the research Skill also creates a repository artifact and follows its own workflow. Conflating them would either discourage necessary verification or expand a small question into unrequested repository work.
