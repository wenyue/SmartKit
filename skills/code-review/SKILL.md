---
name: code-review
description: "Review the changes since a fixed point (commit, branch, tag, or merge-base) along two axes: Standards (does the code follow this repo's documented coding standards?) and Spec (does the code match what the originating issue/spec asked for?). Runs both reviews in parallel sub-agents and reports them side by side. Use when the user wants to review a branch, a PR, work-in-progress changes, or asks to \"review since X\"."
---

Two-axis review of the selected committed or work-in-progress changes:

- **Standards**: does the code conform to this repo's documented coding standards?
- **Spec**: does the code faithfully implement the originating issue / spec?

Both axes run as **parallel sub-agents** so they don't pollute each other's context, then this skill aggregates their findings. Start every sub-agent with a fresh context window.

The issue tracker should have been provided to you. If not, tell the user to run `/setup-matt-pocock-skills`.

## Process

### 1. Pin the review scope

Select committed-only or work-in-progress scope. Keep the user's fixed point for a branch, PR, or range; ask if it is missing or ambiguous. Uncommitted work alone defaults to `HEAD`. Resolve the ref with `git rev-parse --verify <fixed-point>^{commit}`; stop on a bad ref. Record `HEAD` and do not stage or commit files for review.

For any scope that includes commits, capture `git log <fixed-point>..HEAD --oneline`; use an empty commit list for uncommitted work alone. For committed-only scope, capture `git diff <fixed-point>...HEAD`, excluding unrelated working-tree changes. For work-in-progress since a fixed point, use `git merge-base <fixed-point> HEAD` as `<baseline>`; for uncommitted work alone, use the recorded `HEAD`. Capture `git diff <baseline>`, `git diff --cached`, and `git diff` to cover the final tracked state and distinguish staged from unstaged changes. Include contents of relevant nonignored untracked files listed by `git ls-files --others --exclude-standard`. Retain index differences even when staged and unstaged changes cancel in the final working-tree diff.

After a full review, you may narrow step 1’s review scope only for an intermediate repair check. Compare the last reviewed snapshot with the current capture across every selected layer. Include all intervening changes and affected callers, contracts and tests. Give each reviewer their axis’s prior findings to check for resolution and regressions.

Use the full scope if the baseline or requirements changed, prior evidence is incomplete or stale, impact is uncertain or systemic, or repairs affect public contracts, lifecycle, concurrency, security or permissions. Label a limited report as interim and carry forward unresolved findings. Final acceptance still requires a full review of the corrected changes against the agreed baseline and all required verification.

Give both reviewers the same captured scope, diffs, relevant file contents, and commit list, rather than commands against a changing workspace. If the workspace changes during capture, refresh the material before dispatch. Stop as empty only when the complete selected scope is empty, including index differences and relevant untracked files for work-in-progress.

### 2. Identify the spec source

Look for the originating spec, in this order:

1. Issue references in the commit messages (`#123`, `Closes #45`, GitLab `!67`, etc.), fetched via the workflow in the tracker doc.
2. A path the user passed as an argument.
3. A spec file under `docs/`, `specs/`, or `.scratch/` matching the branch name or feature.
4. If nothing is found, ask the user where the spec is. If they say there isn't one, the **Spec** sub-agent will skip and report "no spec available".

### 3. Identify the standards sources

Search the repo for every file that documents how code should be written. When `CODING_STANDARDS.md` or `CONTRIBUTING.md` exists, it must be on the list.

On top of whatever the repo documents, the Standards axis always carries the **smell baseline** below: a fixed set of Fowler code smells (_Refactoring_, ch.3) that applies even when a repo documents nothing. Two rules bind it:

- **The repo overrides.** A documented repo standard always wins; where it endorses something the baseline would flag, suppress the smell.
- **Always a judgement call.** Each smell is a labelled heuristic ("possible Feature Envy"), never a hard violation. Like any standard here, skip anything tooling already enforces.

Each smell reads *what it is* → *how to fix*; match it against the diff:

- **Mysterious Name**: a function, variable, or type whose name doesn't reveal what it does or holds. → rename it; if no honest name comes, the design's murky.
- **Duplicated Code**: the same logic shape appears in more than one hunk or file in the change. → extract the shared shape, call it from both.
- **Feature Envy**: a method that reaches into another object's data more than its own. → move the method onto the data it envies.
- **Data Clumps**: the same few fields or params keep travelling together (a type wanting to be born). → bundle them into one type, pass that.
- **Primitive Obsession**: a primitive or string standing in for a domain concept that deserves its own type. → give the concept its own small type.
- **Repeated Switches**: the same `switch`/`if`-cascade on the same type recurs across the change. → replace with polymorphism, or one map both sites share.
- **Shotgun Surgery**: one logical change forces scattered edits across many files in the diff. → gather what changes together into one module.
- **Divergent Change**: one file or module is edited for several unrelated reasons. → split so each module changes for one reason.
- **Speculative Generality**: abstraction, parameters, or hooks added for needs the spec doesn't have. → delete it; inline back until a real need shows.
- **Message Chains**: long `a.b().c().d()` navigation the caller shouldn't depend on. → hide the walk behind one method on the first object.
- **Middle Man**: a class or function that mostly just delegates onward. → cut it, call the real target direct.
- **Refused Bequest**: a subclass or implementer that ignores or overrides most of what it inherits. → drop the inheritance, use composition.

### 4. Spawn both sub-agents in parallel

Give both sub-agents this finding classification along with their axis-specific brief: distinguish **blocking findings**, supported by evidence of a defect or unmet requirement that must be resolved for correctness, the accepted spec, or a mandatory repo standard, from **optional improvements** that do not prevent acceptance. Explain the evidence and consequence of each finding. A smell label alone does not establish a blocker; its actual effect and repo context determine whether it warrants a change.

Issue both sub-agent calls together, in the foreground, and aggregate the reports they return.

**Standards sub-agent prompt** should include:

- The captured review scope, diffs, relevant file contents, and commit list from step 1.
- The list of standards-source files you found in step 3, **plus the smell baseline from step 3** pasted in full (the sub-agent has no other access to it).
- The brief: "Report, per file/hunk where relevant, (a) every place the diff violates a documented standard: cite the standard (file + the rule); and (b) any baseline smell you spot: name it and quote the hunk. Distinguish hard violations from judgement calls: documented-standard breaches can be hard, but baseline smells are always judgement calls, and a documented repo standard overrides the baseline. Skip anything tooling enforces. Under 400 words."

**Spec sub-agent prompt** should include:

- The same captured review scope, diffs, relevant file contents, and commit list from step 1.
- The path or fetched contents of the spec.
- The brief: "Report: (a) requirements the spec asked for that are missing or partial; (b) behaviour in the diff that wasn't asked for (scope creep); (c) requirements that look implemented but where the implementation looks wrong. Quote the spec line for each finding. Under 400 words."

If the spec is missing, skip the Spec sub-agent and note this in the final report.

### 5. Aggregate

Present the two reports under `## Standards` and `## Spec` headings, verbatim or lightly cleaned. Do **not** merge or rerank findings, because the two axes are deliberately separate (see _Why two axes_).

Keep blocking findings and optional improvements distinct within each report. End with a one-line summary: counts of each category per axis, and the worst blocking issue _within each axis_ (if any). Don't pick a single winner across axes: that's the reranking the separation exists to prevent.

## Why two axes

A change can pass one axis and fail the other:

- Code that follows every standard but implements the wrong thing → **Standards pass, Spec fail.**
- Code that does exactly what the issue asked but breaks the project's conventions → **Spec pass, Standards fail.**

Reporting them separately stops one axis from masking the other.
