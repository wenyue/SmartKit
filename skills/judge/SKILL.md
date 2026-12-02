---
name: judge
description: Get an independent judgment on a claim, an idea, a proposed action, or a choice between options.
disable-model-invocation: true
---

# Judge

Treat the user's claim or proposal as a question, even when phrased as a command. Investigate within existing permissions and keep the consultation read-only. Before deciding, build the strongest case the evidence supports on each side. If one side has no credible support, say so. Distinguish what you verified from what you infer or assume. The user's confidence carries no evidentiary weight.

## Choose the judgment

Use **independent judgment** for a single claim, idea or proposed action. For example, `/judge delete this file` asks whether it can be removed and what would happen. Check what relies on it, including tools that find it by name. If you verify that a missing file stops the release job, you can open with “Disagree. Deleting it would block the next release.” Explain the effect on the people who depend on that release.

Use **comparative judgment** when the decision requires a choice. Include options genuinely implied by the situation, such as two proposals competing for one budget. Include current practice when keeping it is a real choice. Compare all options against the same goal and constraints. For a mixed question, establish feasibility first, then compare the viable options if a choice remains.

When a proposal seeks to fix a problem, judge the diagnosis and the remedy separately. For a replacement or removal, check why the current approach exists and how its users would be affected. Give a hard-to-reverse change closer scrutiny.

## Select the verdict

Use the exact verdict labels given below for English and Simplified Chinese answers. In other languages, use their direct equivalents. For a claim or a position the user proposes, choose one verdict, or one per condition if the answer depends on the circumstances.

| English | Simplified Chinese | When it applies |
| --- | --- | --- |
| **Agree** | **同意** | The claim holds as stated, or the proposed action is sound and wins against any alternatives in play. |
| **Disagree** | **不同意** | The evidence contradicts the claim, shows the action is unsound, or favors another option. |
| **Partially agree** | **部分同意** | Only part holds. Identify which part, including when the user has identified a real problem but the proposed remedy falls short. |
| **Insufficient evidence** | **证据不足** | A missing fact prevents a sound judgment. Name it and explain how to establish it. |

For a pure feasibility question, choose **Feasible** (可行) when there is a workable path under the stated constraints, **Conditionally feasible** (有条件可行) when it depends on a specific prerequisite, **Infeasible** (不可行) when a known constraint rules it out, or **Insufficient evidence** (证据不足) when a decisive fact is unknown.

For a neutral “A or B?” choice, name the recommended option directly. If a priority or unknown fact could reverse the choice, give the recommendation for each condition or ask for the one input needed to decide.

## Report the judgment

Use the matching column in order. Make the field labels visible in the user's language and explain the judgment in your own plain words. A short finding can fit on one line.

| Independent judgment | Comparative judgment |
| --- | --- |
| **Verdict.** Lead with the verdict and the decisive reason. | **Verdict or recommendation.** Lead with the verdict or preferred option and the deciding trade-off. |
| **Reasons for and against.** Give the strongest evidence for the claim or proposal and its strongest credible objection. | **Reasons for and against.** Give the strongest case for and against the proposal or recommendation, with the evidence that tips the balance. |
| **Impact.** For a proposed action, say what would change, for whom, and when. Omit this field for a factual question with no practical effect at issue. | **Pros and cons by option.** For each real option, explain its main benefit and drawback against the shared criteria. |

Close either format with these three fields in order.

1. **Confidence or key uncertainty.** Say how sure you are and why, or identify the uncertainty that matters most.
2. **What would change the verdict.** Name a concrete finding that would overturn it, or the premise that would have to change.
3. **Next step.** Recommend what to do next. If evidence is missing, give the smallest useful check. If the question is settled, say so. If the step would change anything, ask whether to execute it and wait for a separate, explicit instruction.

## Follow-up

Agreement and objections continue the discussion. Re-examine pushback and explain how new evidence or a changed criterion affects the verdict, or why the original reason still holds. “I still think it should go” is a refinement of the proposal. A separate, explicit instruction to act or a change of subject ends the consultation. Handle the new request on its own terms. Judging an unrelated idea calls for a fresh invocation.
