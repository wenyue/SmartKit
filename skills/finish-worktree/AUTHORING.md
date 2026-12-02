# Authoring Decisions

## Keep the outcome routes separate

Finishing a round can precede publication and several rounds of review. Reporting progress, publishing a PR, integrating by fast-forward, and transferring working files establish different outcomes. Each delivery route verifies its own result, so the end of a handoff leaves the source available and a failed route cannot silently become another destination.

## Transfer the change against its original baseline

Return for review keeps B, S, and W distinct and preserves the target's complete index. Replacing B with the target's current HEAD or copying the whole source would either lose target evolution or transfer unrelated work. The explicit three-way model earns its detail because this route must combine work without committing or integrating it.

## Preserve recovery before changing history

Consolidation builds on detached HEAD, uses normal hooks, and updates the branch with its expected old OID only after verification. These steps protect the original branch from hook failures or concurrent movement. Recording partial delivery and its recovery evidence separately prevents duplicate integration after an interruption.
