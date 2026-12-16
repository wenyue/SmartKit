---
name: review-for-humans
description: Explain PRs, branches, and local changes file by file, assess their reasonableness and elegance, and help the user decide what to do next.
disable-model-invocation: true
---

# Review for Humans

Help the reader decide whether a change solves the right problem, whether its implementation earns its cost, and what to do next. Pin the evidence, explain one complete group of files, then act on the user's choice. The review request authorizes evidence capture, link preparation, and necessary source comments under the conditions below. Other repairs, delivery, and advancement require the user to select the action.

## Fix the comparison and reading order

For a PR or remote-aligned branch, read [Preparation](references/preparation.md) before selecting a workspace or gathering version evidence. It owns workspace choices, source alignment, and the authenticated viewer's file filter. For a deliberately local branch, use the comparison below and read Preparation if you need to choose a workspace to display it. For unstaged work, use the local comparison below. If a required guide is unavailable, report the gap and leave its dependent work incomplete.

| Request | Comparison and initial evidence |
| --- | --- |
| PR | Preparation verifies PR identity, pins base/head, and obtains the authenticated viewer's complete file-level Viewed filter when it applies. It verifies a worktree when the selected route needs one. |
| Branch | Pin the tip and merge-base with a reliably established comparison base. Ask for an unknown base instead of assuming `main`. |
| Local changes or no stated scope | Compare index to worktree: unstaged changes only. |
| Selected files | Restrict the applicable comparison to those paths. |

Honor explicit alternative comparisons and historical versions. PR and branch comparisons exclude local uncommitted changes unless requested. For local review, exclude staged-only files, assess only the unstaged part of partially staged files, and recognize a worktree reversal of staged content as an unstaged change. Include untracked additions only when explicitly requested. These defaults prevail over different defaults in other review guidance.

Apply the selected-file, Viewed, and local filters first. Use the repository's classification to reserve all eligible test changes, including unit, integration, and end-to-end tests, for one final test review. Only non-test changes enter main groups, file and item counts, and progress. Consult relevant tests as evidence throughout. Delivery still covers the full submitted and outgoing scope and its required checks. Earlier delivery can include tests without first reviewing them.

Use source, test definitions, and existing valid results for read-only review and Viewed-only recording. Run unit tests or complete change-set verification when the user requests them or applicable project requirements call for them. Edits follow the repair procedure below. When execution evidence is missing, identify the affected judgments and continue independently supported assessment.

Order files like GitHub's directory tree: recursively list changed files in subdirectories before direct files, preserving observed sibling order or otherwise sorting sibling directories and direct files by name. Thus `src/z/api.dart` precedes `src/a.dart`. Retain the ordered eligible list, pinned commits, complete before/after content, and PR viewer/filter evidence. For local review retain the original index baseline even when another before version is selected.

State the comparison, exclusions, and any reserved tests up front. If only tests remain, go straight to test review. If neither set has changes, finish. Omit the progress fraction in both cases. Keep known files with incomplete evidence in their respective sets, identify what is missing, and pause the affected assessment.

### Provide links to the assessed version

For SmartKit diff links, resolve `local_web` from loaded SmartKit resources and read its supported interface:

```text
python "<local_web>" --help
python "<local_web>" diff --input "<batch.json>"
```

The review request authorizes preparing diff links through the configured `local_web` preview, including remote previews, for all review and repair batches within scope. Do not ask the user to confirm the preview address, files, or audience separately. Follow host approval requirements and project access restrictions. Keep credentials private and preserve the service's authentication and access controls.

In the **first host approval request**, explain how the user's request and this Skill authorize the specific review or repair preview. State its purpose, configured destination, batch and files, and confirm that authentication and audience stay unchanged. Describe the verified mode’s data flow at generation and on access. For remote previews, `local_web` caches the worktree baseline or both snapshot versions locally and issues a signed link without uploading source. On access, the private diff is served through the configured proxy only after owner authentication. For worktree comparisons, the local service reads the live side from disk at that time. Loopback mode generates a self-contained link to the local service.

Honor any refusal. Check its stated reason against the configuration, tool behavior and permissions. Report evidence of a mistaken technical assumption or identify the missing permission. Never bypass a refusal.

Run `local_web` with the user's configuration. If the configured remote preview fails, report the failure and any confirmed cause. Override the configured mode with `--local` only if the tool supports it and the user explicitly requests a loopback link.

Supply each file's full repository-relative `path` with forward slashes and omit `title`. Capture index-based local links with the snapshot. Fixed comparisons supply the verified before commit, existing blob, or genuine absence and rename paths.

In every report, match the returned Markdown by ID and use it unchanged as the filename link. Preserve the full label, escaping, and complete URL, including the path, query, and fragment. Keep loopback addresses returned by default. Never rewrite the address or change the configuration to generate a replacement link.

Use the verified display mode from Preparation for PR reviews. Bind branch-only and local links to the exact verified display workspace without PR context. Disclose dirty or differing live contents while preserving the assessment and Viewed eligibility.

Verify that the link serves the intended comparison. If this environment cannot verify access to a returned link, include that link in the report and state only what the access check established. For a PR Snapshot, if no local link was generated or evidence shows the local display cannot render the fixed comparison (for example, it shows a diagnostic page or a different diff), disclose the limitation and use a display route verified to show the same file and fixed versions if one is available. When a required link is missing or known to show the wrong content, keep the chosen mode, fixed evidence, and supported assessment, and leave any report that still requires the link pending.

## Judge the need and what changed for callers

Read the whole scoped change and enough surrounding code to assess every eligible non-test change on both reasonableness and elegance. Include documentation, translations, and minor edits even when they need no separate explanation.

### Establish what the change must provide or preserve

Identify the obligations that govern the scenario: confirmed task outcomes and scope, applicable project rules and architectural constraints, and supported caller behavior and API promises. Trace a regression against an existing supported use, not just a difference from the old implementation. A PR title or description is a lead to independently checkable evidence, not authority for a finding or broader repair.

Keep evidence of an obligation separate from evidence of what runs. Documentation or a source comment can record a promise. A comment that describes what the code actually does does not establish that the behavior meets an independently verified requirement. Resolve any conflict by identifying the governing source and its scope. A supported public interface can be exercised within its contract even if no production caller uses it today.

### Trace what happens in the supported scenario

Follow a concrete input, action, or workload through the pinned before and after versions to an outcome. For an added capability, establish what invocation and result its contract supports and what the new implementation does. Say who experiences the consequence and under what conditions. For performance, resource cost, or operational risk, connect the operation to a supported workload, frequency, or lifetime and show its effect on users or operations. Extra work in source alone does not show a material cost.

When a helper is shared or a side effect moves, trace each affected production entry point and input path, including paths outside the diff. Check whether new work can fail where a caller previously succeeded, what persists or reaches the caller, and what happens on retry or re-entry where applicable.

For derived state, start at each input's owner. Use source references to find every relevant production entry point that updates, removes, or resets an input or its source entity. Track what each owner writes, clears, or retains and what the consumer gets in each version, including when one input changes and another retains its value. For derived state or asynchronous feedback, trace the permitted orders from availability to delivery, including intervening writes, clears, handling, interruption, or dismissal. Include the paths that mark the result as handled and the other owners that can change its inputs.

Source is enough when the path and result follow deterministically from the inspected implementation and its established dependencies. A passing test supports the observed result under the conditions, assumptions, and order it exercised. Distinguish evidence you verified from author-reported results. If runtime behavior could change a material judgment and inspection leaves it unresolved, use valid results for that scenario or the narrowest representative check permitted by the review's verification rules. If the gap remains, carry it as uncertainty rather than inferring a failure.

### Decide each axis independently

For **reasonableness**, judge the result against the required outcomes, accepted scope, supported contracts, and justified operating costs and risks. For **elegance**, spend more effort on whether the design earns its understanding and maintenance cost. Trace the purpose of each added file and each new or changed function, type, member, or piece of state, including private members. When a boundary or contract changes, establish who held the responsibility before, who depends on it now and for how long. Compare a simpler implementation under the same requirements, such as direct calls or using an existing owner. Explain the consequential trade-off, including what simplification would lose when the added complexity earns its place. Consider readability and consistency with comparable code alongside the cost of abstraction, state, branching, repetition, and defense.

Judge **Reasonable** or **Elegant** on positive evidence for that axis, not merely because no defect was found. Functional correctness and user acceptance do not establish elegance. A behavioral defect alone does not establish a structural defect. One good change does not cancel another's defect or burden.

A defect needs a demonstrated mismatch: a governing obligation, a reachable supported scenario in which it is violated, a concrete and material consequence, and evidence that the assessed change introduces, triggers, or aggravates it. This applies even if the failure is in unchanged code. An issue that predates the change and is shown to be independent belongs under independent observations below. When the established contract permits the observed behavior, a hypothetical stronger guarantee does not create a finding.

An applicable operating limit can supply the obligation. Without one, establish what the workflow needs in the supported operating scenario, then show how the change materially burdens that use and why a supported need does not justify the burden. A feasible alternative that meets the same requirements can show what cost or risk is avoidable. A cheaper or faster alternative alone does not establish a defect.

Classify a supported defect as **Unreasonable**. A violated structural obligation is also **Needs improvement** on the elegance axis. Give the same defect one M ID, one explanation, and one necessary remedy. Attach it to the responsible change. Assign severity only after establishing the defect: P0 critical/immediate, P1 serious/prompt correction, P2 normal priority, and P3 lower-impact but worth correcting. It requires Fix or explicit retention before advancement or delivery, including Viewed-only delivery. A proposal to change supported behavior needs a scope decision.

Use **Optional improvement** for a concrete alternative that preserves supported behavior and obligations and whose benefit justifies the change cost. State the current burden, the remedy, and the benefit under its M ID. Leave out personal preference and polish with little payoff.

If missing evidence could change a judgment, mark the affected axis **Uncertain**. State what is established, what is missing, and what would settle it. For example, an observed compatibility change can be certain while the policy that governs it remains unknown, or an observed maintenance burden can be real while its necessity or the safety of removing it remains unresolved. Keep this warning under its M ID, with any independently supported judgments and remedies. Uncertainty alone creates no O item, Fix scope, Optimize scope, or Optimize choice.

## Explain one complete group

Read [Report Format](references/report-format.md) in full before the first report or action menu. Apply it to ordinary, supplementary, repair, and selected-O reports. For test review and test fixes, apply only its menu conventions. Reuse its complete current content, restore it when missing, including after compaction, and reload it when it changes. It owns the opening change overview, file blocks, change labels and explanation depth, closing disclosures, and menu rendering.

Give displayed changes continuous M IDs across files and groups. Each ID belongs to one file only. Within a file, combine steps that produce one effect and give changes with independent effects separate IDs. When one logical change spans multiple files, explain each file’s contribution under its own ID and connect related contributions with file links or M references. One localization file still counts as one change item. Minor accompanying edits without findings may stay in the overview or be omitted from explanation while remaining assessed. Preserve an existing item’s file and ID through supplementary review and repair. Separately explained supporting changes take the next unused M IDs and retain their relationship to the original.

Size main groups internally. A straightforward change needing a short explanation counts as 1 unit, one needing more detail counts as 2. Finish the complete file that brings the group to at least 20 units, reset the count for the next group, and show the shorter remainder at scope end. A request to expand an explanation does not resize the group.

Report the cumulative displayed main files out of eligible non-test files, counting each once, and the actual cumulative number of displayed main change items. Supplementary items, repair items, and incidental observations add no main units or progress. Keep the fixed evidence, group membership, judgments, findings, decisions, next position, and next M ID across replies. Totals change only with scope. A newly clean worktree cannot erase eligible undisplayed changes, and review progress alone establishes neither delivery nor Viewed status.

### Report a genuinely independent observation

When necessary reading reveals a pre-existing issue, establish evidence that the change neither introduced, triggered, nor aggravated it. Give the observation its own ID in the continuous O sequence and a source link or location. Explain the evidence, impact, and recommendation or benefit under Report Format so the reader can decide whether to select it. Keep the search within the task's necessary context.

When the user later reports a symptom, even after Finish, check it against the pinned versions and necessary context. If it is an independent issue, use the observation renderer in Report Format for the item and closing in this reply. If a remedy is available, explain how to select that ID for action. Preserve the completed main review position and existing decisions.

An O item adds no main file, change item, progress, or automatic Viewed eligibility. Bulk Fix, Optimize, Ignore, or acceptance excludes O items unless explicitly selected or brought into scope. Unselected O advice creates no review or delivery gate. Once selected, an O repair needs its own evidence, checks, and two-axis re-review of the change and affected context. Keep O identities and main progress. The changes enter delivery coverage, where new findings or failed checks can block delivery.

## Offer the decision the group supports

Follow the user's current purpose. Explaining a finding, incorporating new evidence, and carrying out a selected repair are all part of the review. When the user pauses review or turns to a separate question or task, such as an independent refactor, save the review position and pending decision and leave the review menu out of that exchange. On return, act on a clear current selection, resume work already authorized, or show the current choices at the saved decision.

Whenever the next review action is the user's to choose, give them a current menu, even if only one action is available. Show it at each new decision, including the decision after a standalone repair. Replace it when the available actions, their scope or consequences, or the recommendation changes. Answer questions about a pending option directly. When the user adds context, update the assessment and apply the source-comment guidance below before replying. Keep the existing letters without repeating the menu while it still applies.

After displaying the complete group, include unresolved items from earlier groups. Close with conclusions, actual checks and limitations, pending unreasonable IDs with severity and impact, accepted trade-offs, and optional remedies and benefits. A completed, checked and re-reviewed repair uses the same decision here unless delivery or another compound action is already pending.

Pass and read-only advancement both need current version and correctness evidence, successful checks required for the current review or repair, including those explicitly requested for either, completed affected re-review, and resolution or explicit retention of pending unreasonable findings. Elegance uncertainty alone can travel as a warning. Optional improvements and unselected O advice remain optional. Investigate derivable facts first. State any fact or permission needed only for an optional action in that option. If the user selects it, ask only for what is still missing after applying their choice. If no action is available, ask for the user-owned input that would unblock it or explain the verified blocker.

When advancement is available and delivery effects remain, read [Delivery](references/delivery.md). Proactively offer **Pass** alongside the read-only choice when delivery scope is settled. Describe the selected workspace, applicable full-workspace commit, outgoing publication, Viewed effects, and subsequent advancement as supported by known conditions. **Pass** starts delivery preparation, including outstanding coverage and checks that apply only to delivery.

If **Pass** is unavailable, explain the concrete reason and offer the other applicable actions, including the read-only choice when review can advance.

| Current situation | Recommended action | Choices, in order |
| --- | --- | --- |
| Unreasonable findings remain; no optional improvement is offered | **Fix** | **Fix**; **Ignore** |
| Unreasonable findings remain; optional improvements are also offered | **Fix** | **Fix**; **Optimize**; **Ignore** |
| Only optional improvements are offered | **Optimize** | **Optimize**; **Pass**; **Continue** |
| No outstanding finding or improvement is offered | **Pass** | **Pass**; **Continue** |

List the applicable standard actions in the order for the current stage, with its recommendation first. Then append any other concrete action worth offering that serves a distinct purpose or has a materially different effect in this decision. State where Continue leads. At the last main group, replace Continue with **Review test code** if tests are reserved, or **Finish** otherwise. Pass leads to the same destination after applicable delivery. The improvement rows can include selectable O improvements under their separate scope. Preparation owns the corresponding workspace-choice table.

Render one option per applicable action type with consecutive letters and the recommendation at A. In each option name its default IDs, consequences, and effects. Consolidate available M and O remedies under Fix or Optimize while making clear which O items would require explicit selection. Offer Optimize only for a concrete, disclosed outstanding improvement. Recommendations and sole options do not select themselves.

### Interpret what the user selects

Read letters case-insensitively against the latest applicable menu. Clear natural language may select subsets and compound effects. An unambiguous option supplies its disclosed scope, including O items it explicitly selects. Merely mentioning O alternatives leaves them outside bulk M actions. Ask which IDs when several alternatives match. IDs alone specify items without selecting an action.

- **Fix** repairs selected unreasonable findings. Without a clear menu scope, bare Fix covers all displayed pending unreasonable M findings, including earlier groups.
- **Optimize** implements selected optional improvements while preserving supported behavior and contracts. Without a clear menu scope, bare Optimize covers all displayed outstanding optional M improvements, including earlier groups. **Fix and optimize** explicitly selects both remedy sets and is available in natural language.
- **Ignore** records explicitly selected items, their consequences, and the user's acceptance or decline. Clear natural-language retention suffices. Clarify ambiguous items or intent. Before closing an accepted trade-off, apply the source-comment check below. A retained item ceases to be outstanding while its assessed content and effects remain unchanged. Its judgment stands; the same accepted burden needs no fresh optimization request. Ignore alone neither advances nor waives checks.
- **Pass** prepares and completes applicable delivery, then advances or finishes under Delivery's completion and concurrency rules. Its selection explicitly retains only assessed optional items named in that choice. A request to **deliver** or **only deliver** selects the same delivery while preserving the current review position unless continuation is also selected. Delivery alone needs no routine menu entry. Neither action authorizes PR approval or merging.
- **Continue** advances to the next main group and **Review test code** starts the final test review, both without delivery. **Finish** ends the fully displayed review without delivery. Optional items may remain deferred without being declined.

In a review decision, “keep as is” means keep the behavior; it does not prohibit a necessary source comment. When the user accepts a reviewed trade-off or supplies a fact that establishes why existing behavior matters, consider what a maintainer could miss from the code and its documentation. If a verified constraint or material consequence needs explanation, add a comment beside the affected code using the repair procedure below, even while a menu choice is pending. This authorizes only the necessary explanation. Do not reopen the decision if the accepted behavior and consequences are unchanged. If the review is explicitly read-only or the user prohibits edits, record the missing explanation without editing. Clarify only if the context leaves the intended edit scope genuinely unclear.

Act on a ready selection without routine reconfirmation. A question, recommendation, or disagreement grants no new authority. Honor an explicit change of request, pause, or stop, and report completed and residual work when stopping. The user can stop or cancel without a menu option.

## Review test code once

Review all reserved test changes together against the saved comparison, even after a commit clears the local diff. Account separately for relevant repairs. Check what each test actually exercises, whether its setup, mocks, timing, and assertions would expose the failure it claims to catch, and whether its coverage justifies its upkeep.

Briefly state the scope, actual checks, and limitations. Report concrete issues in plain language with their locations, effects, and suggested fixes. Omit file blocks, M/O IDs, verdict labels, and estimates for tests and their repairs.

If issues remain, ask whether to **Fix** (recommended) or **Ignore** the described test issues. Keep this choice separate from earlier items. Apply the selection only to the issues the user chooses. For Fix, follow the repair procedure below, re-review the changed tests and affected context, and briefly report the result without restarting test review. Any non-test edits still require their usual coverage and report.

When no test issues remain open, including after explicit retention, confirm required checks and evidence are complete. Apply [Delivery](references/delivery.md) to any remaining effects, including Viewed for fully reviewed PR files. Complete pending selections within their disclosed scope. Offer **Pass** and **Finish** as applicable if further delivery needs a decision. Otherwise finish without another question.

## Check a selected repair before resuming

Carry the selected findings, supporting paths, verified reasons for corrections, accepted trade-offs, and disclosed effects into the repair. Preserve the fixed comparison, workspace, IDs, groups, saved position, and any pending compound request through the work and interruptions.

At the start of a selected repair, establish the target project's applicable verification process in the workspace being edited. Complete any required initialization or baseline checks before editing, and pause dependent edits if a required prerequisite is unavailable.

Before a repair operation can first write to a path, capture its actual file bytes or establish that the path is absent. Capture newly discovered supporting paths before their first write as well. Keep this evidence separate from the original review baseline. For `local_web`, supply a per-file `base` of `absent` for a genuinely absent path or `blob:<full OID>` for a readable Git object containing the exact pre-repair bytes. When needed, `git hash-object -w --no-filters -- <path>` in the repair workspace stores those bytes and returns the full object ID without staging or committing. If the exact blob is unavailable and cannot be stored, retain the captured bytes for comparison and proceed with any authorized edit that can be verified against them. Report the part of the repair report that requires the unavailable link as incomplete.

For a selected remedy, limit edits to that remedy and its necessary supporting changes. Inspect the diff against the authority for the edit. A source comment should accurately explain the verified constraint or accepted trade-off beside the affected code. A comment-only repair leaves behavior unchanged. Any behavior change must stay within the user’s decision.

When any repair touches a PR file not yet fully reviewed, read [Delivery](references/delivery.md) before determining whole-file Viewed eligibility.

Run required checks on the repaired contents through the project's supported verification methods. Generate the repair diff links. Before reporting, verify the two sides each link serves against the captured pre-edit contents and the re-reviewed repaired contents, including an absent side. Reuse an original review link only if it still serves that exact pair. If the pair cannot be verified, preserve the available evidence and follow the unavailable-link rule above. Reuse complete applicable guidance and retain supporting records, including full logs where available. Reuse evidence only while valid for the exact contents, dependencies, and effects; it cannot waive a required check. Pinned PR evidence describes the fixed comparison. Establish unpublished repairs separately.

Independently re-review every changed non-test file, including necessary supporting and unexpected changes, and affected previously reviewed parts. Keep tests as evidence. For repairs in the final test review, also apply its targeted re-review and reporting instructions. Give the repair its own reply covering every changed non-test file under Report Format, apart from unseen main files and without recounting main progress. A repair or optimization is complete only when checks and affected re-review confirm it. A failed or unavailable required check leaves dependent work incomplete.

After a standalone Fix, Optimize, or Ignore, return to the applicable group or test decision. If another effect was explicitly selected, continue its remaining authorized work after any required checks, dedicated repair report, and re-review. For pending delivery, use the decision below.

## Complete a selected delivery

Use [Delivery](references/delivery.md) for inventory, checks and coverage, physical effects, concurrency, and recovery. An explicit preparation request can start that work without authorizing writes. For Pass or only-deliver, preserve the original selection through supplementary review and interruptions. Disclose the concrete plan before execution. Reuse the selection's authority while the scope, destination, and effects remain within it.

Pause writes for any unresolved unreasonable finding in required coverage, including earlier findings whose assessments are reused. Newly disclosed worthwhile optional improvements in that coverage also need a decision. Apply these conditions to selected O work. The earlier Pass neither accepts later findings nor authorizes unselected repairs. Previously retained items stay resolved while their assessed contents and effects remain valid. Unselected O advice stays outside the gate. Use this table while delivery is pending:

| Current situation | Recommended action | Choices, in order |
| --- | --- | --- |
| Required coverage has unresolved unreasonable findings only | **Fix** | **Fix**; **Ignore** |
| Required coverage has unresolved unreasonable findings and optional improvements awaiting a decision | **Fix** | **Fix**; **Optimize**; **Ignore** |
| Only optional improvements in required coverage await a decision | **Optimize** | **Optimize**; **Ignore** |
| Required coverage has no unresolved finding or improvement | Complete the selected delivery | No new choice; finish prerequisites and resume automatically |

Any additional option must help resolve the pending delivery decision and preserve the original selection and its prerequisites. Fix or Optimize may resolve only some items. After checks, dedicated report, and re-review, use this table for any remaining decisions. Once findings and prerequisites are resolved, complete the original Pass or only-deliver without asking again or substituting Continue/Finish.

Preserve confirmed effects and ask for a concrete decision about changed effects outside existing authority. After applicable commit and publication complete, Pass can start the saved next group or final test review read-only while only Viewed remains, following Delivery's version and process rules. Only-deliver stays at the saved position unless continuation was selected. Report confirmed, unknown, and remaining effects, preserving incomplete delivery and its intent for supported resume.

## Worked examples

Consult the example for the decision at hand. The current review's evidence and applicable guide determine judgments and available actions.

| Situation | Example |
| --- | --- |
| Explain additions, modifications, and deletions at different depths, present independent observations, or expand an item on request | [Review group](examples/review-group.md) |
| Distinguish a proven defect from a plausible concern, judge an added boundary, or decide whether uncertainty blocks advancement | [Design judgments](examples/design-judgments.md) |
| Format a repair across supporting files, report a missing required check, or explain why **Pass** is unavailable | [Repair report](examples/repair-report.md) |
| Resume selected delivery after supplementary findings or partial Viewed recording | [Delivery follow-through](examples/delivery-follow-through.md) |
| Present a workspace choice or resolve missing Viewed evidence | [Review preparation](examples/review-preparation.md) |
