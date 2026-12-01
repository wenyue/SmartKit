# Authoring Decisions

## Separate readiness from permission

The workflow keeps these as independent conditions because either can be missing. A user instruction cannot make an unsupported method ready, and completed investigation does not authorize implementation. The decision table exposes the distinction without requiring a new approval when both conditions already hold.

## Carry authorization through the conversation

Questions during execution update the active plan rather than automatically reopening approval. The explicit-change and compatibility boundaries remain firm so continuity cannot silently become authority to change the accepted result.

## Use Implement when no more specific workflow governs the change

The [Implement Skill](../../../skills/implement/SKILL.md) supplies a common execution method for authorized changes across domains. More specific workflows preserve the checks and procedures their tasks need. Keeping this choice with the owner of the requested change lets bounded assignments inherit their workflow.

Permission to change a relied-on agreement remains general policy because it applies under every workflow. The workflow that carries out the change owns how it applies compatibility decisions and isolates concurrent changes. A one-sentence reminder at the point of use can keep a critical Rule requirement in view. Its full policy stays in the Rule.

## Align on commitments that others rely on

The Rule sets the depth of pre-change alignment because every execution workflow needs the same distinction. Larger work and material changes to agreements call for alignment on shared deliverables, interfaces, and handoffs. Settled constraints give the implementer room to choose internal methods.

Readability, directness, and simplicity guide those choices. A private method can add material risk or significantly increase long-term maintenance cost. Requiring acceptance for those increases leaves room for in-scope simplifications. A settled user choice keeps its approval boundary regardless of size.

## Keep ordinary lookup separate from artifact-producing research

A factual answer often needs a primary-source check, while the research Skill also creates a repository artifact and follows its own workflow. Conflating them would either discourage necessary verification or expand a small question into unrequested repository work.
