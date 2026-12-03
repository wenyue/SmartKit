# WenYue SmartKit

English | [简体中文](README.zh-CN.md)

WenYue SmartKit is a plugin for Codex, Cursor, GitHub Copilot, and Qoder. It provides reusable AI coding workflows and shared project guidelines to help teams set up and maintain their coding assistants. It supports Windows and Linux.

## Skills at a glance

Includes SmartKit workflows, Matt Pocock's skills, the ponytail series, Diagram Design, and OpenWiki. Each group is organized by purpose to help you find the Skill for your current task.

### Requires manual invocation

Ask for these skills by name; the assistant does not select them automatically.

| Skill | Source | What it does and when to use it |
| --- | --- | --- |
| `grill-me` | [Matt Pocock](https://github.com/mattpocock/skills) | Sharpens a plan or design through an in-depth interview and identifies unresolved decisions. |
| `what-changes` | [SmartKit](https://github.com/wenyue/SmartKit) | Reviews accumulated intended changes in a read-only scope report, then asks whether to begin implementation once open choices are resolved. |
| `judge` | [SmartKit](https://github.com/wenyue/SmartKit) | Judges a claim or proposed action in plain language, or recommends an option when you have a choice to make. |
| `to-spec` | [Matt Pocock](https://github.com/mattpocock/skills) | Synthesizes the discussion into a spec and publishes it to the project's tracker. |
| `to-tickets` | [Matt Pocock](https://github.com/mattpocock/skills) | Breaks a plan or spec into incrementally deliverable tickets with declared dependencies. |
| `review-for-humans` | [SmartKit](https://github.com/wenyue/SmartKit) | Explains supplied changes by file with simple examples and reasoned judgments, displaying groups for a human reviewer to read and continue. |
| `collect-todos` | [SmartKit](https://github.com/wenyue/SmartKit) | Saves deferred tasks in the project's configured tracker and reports what was collected; use to record side tasks and continue the current main task. |
| `write-agent` | [SmartKit](https://github.com/wenyue/SmartKit) | Creates or revises a named agent, including when to delegate to it and what it should return. |
| `handoff` | [Matt Pocock](https://github.com/mattpocock/skills) | Compacts the conversation into a handoff document for another agent or a later session. |
| `retro` | [Matt Pocock](https://github.com/mattpocock/skills) | Reviews a coding session and suggests improvements to the agent’s working environment. |
| `ask-matt` | [Matt Pocock](https://github.com/mattpocock/skills) | Recommends a skill or flow for your situation; use when unsure which one to choose. |
| `wait-what` | [Matt Pocock](https://github.com/mattpocock/skills) | Asks the assistant to explain its last answer again when it was hard to follow. |
| `teach` | [Matt Pocock](https://github.com/mattpocock/skills) | Teaches a skill or concept in the context of the current workspace. |
| `triage` | [Matt Pocock](https://github.com/mattpocock/skills) | Categorizes and verifies issues and external PRs, turning them into actionable briefs for agents. |
| `grill-with-docs` | [Matt Pocock](https://github.com/mattpocock/skills) | Sharpens a design through an interview while recording architectural decisions and domain terminology. |
| `improve-codebase-architecture` | [Matt Pocock](https://github.com/mattpocock/skills) | Scans for structural improvements, presents a visual report, and explores the target you select. |
| `to-questionnaire` | [Matt Pocock](https://github.com/mattpocock/skills) | Turns an unresolved decision into a questionnaire for someone else to supply missing information. |
| `wayfinder` | [Matt Pocock](https://github.com/mattpocock/skills) | Maps large work spanning multiple sessions into decision tickets and resolves the path to implementation. |
| `setup-project-agents` | [SmartKit](https://github.com/wenyue/SmartKit) | Initializes or upgrades project agent configuration, or updates/restores local configuration from a configuration repository, with recommendations based on local state. |
| `setup-matt-pocock-skills` | [Matt Pocock](https://github.com/mattpocock/skills) | Configures the issue tracker, triage labels, and domain docs; run before first using Matt Pocock's engineering skills. |
| `diagnose-agent-session` | [SmartKit](https://github.com/wenyue/SmartKit) | Reports token usage, tool activity and estimated cost for one named or current session. |

### User-invokable task Skills

Use these Skills for a specific task. Ask for them by name, or let the assistant select them when the task fits.

| Skill | Source | What it does and when to use it |
| --- | --- | --- |
| `maintain-project-config` | [SmartKit](https://github.com/wenyue/SmartKit) | Maintains project Agent configuration shared with the project, kept on this machine, or synchronized through a separate configuration repository. |
| `openwiki` | [OpenWiki](https://github.com/langchain-ai/openwiki) | Searches repository knowledge or generates and updates an English Wiki from source and tests. |
| `research` | [Matt Pocock](https://github.com/mattpocock/skills) | Investigates a question against trusted primary sources and saves the findings as a Markdown document in the repo. |
| `diagram-design` | [Diagram Design](https://github.com/cathrynlavery/diagram-design) | Creates architecture diagrams, flowcharts, and other HTML/SVG figures, with PNG export and diagram imports; uses the default style immediately unless a brand is configured or requested. |
| `prototype` | [Matt Pocock](https://github.com/mattpocock/skills) | Builds a throwaway prototype to check a design, state model, or interface. |
| `diagnosing-bugs` | [Matt Pocock](https://github.com/mattpocock/skills) | Diagnoses bugs or performance regressions, finds the cause, and verifies the fix. |
| `implement` | [SmartKit](https://github.com/wenyue/SmartKit) | Carries out and verifies a requested task when no dedicated workflow applies. |
| `tdd` | [Matt Pocock](https://github.com/mattpocock/skills) | Builds features or fixes bugs by writing a failing test, implementing, then refactoring. |
| `refactor-code` | [SmartKit](https://github.com/wenyue/SmartKit) | Improves the structure of one concrete code target while preserving behavior; use when that target has a specific structural problem. |
| `ponytail-audit` | [ponytail](https://github.com/DietrichGebert/ponytail) | Audits the codebase for bugs, security and load risks, missing tests, performance, and complexity; ranks findings without applying fixes. |
| `ponytail-debt` | [ponytail](https://github.com/DietrichGebert/ponytail) | Collects `shortcut:` and older `ponytail:` comments into a debt ledger with limits, revisit triggers, and upgrade paths; saves a file only when authorized. |
| `pr` | [Matt Pocock](https://github.com/mattpocock/skills) | Writes a concise PR body with a visual summary, verification evidence, and merge risks. |
| `cleanup-worktree` | [SmartKit](https://github.com/wenyue/SmartKit) | Assesses one or all linked worktrees, removes delivered or obsolete work, and brings remaining changes to PR review. |
| `write-rules-and-skills` | [SmartKit](https://github.com/wenyue/SmartKit) | Authors or revises one agent Rule or Skill; use when creating or changing reusable agent instructions. |
| `wizard` | [Matt Pocock](https://github.com/mattpocock/skills) | Generates an interactive Bash guide for steps only a human can perform, such as credentials, CI secrets, or migration cutovers. |

### Generally invoked automatically by the Agent

The Agent usually selects these supporting Skills as part of its work. You can also ask for them by name; they are listed here without separate usage sections.

| Skill | Source | What it does and when to use it |
| --- | --- | --- |
| `ponytail` | [ponytail](https://github.com/DietrichGebert/ponytail) | Favors the simplest solution that meets coding requirements, cutting unnecessary abstractions, dependencies, and code. |
| `ponytail-review` | [ponytail](https://github.com/DietrichGebert/ponytail) | Reviews changes for correctness, security, load, tests, performance, and complexity; use `code-review` for project-standard and spec compliance. |
| `code-review` | [Matt Pocock](https://github.com/mattpocock/skills) | Reviews changes since a commit, branch, or tag against both project standards and the originating spec. |
| `grilling` | [Matt Pocock](https://github.com/mattpocock/skills) | Stress-tests a plan, decision, or idea through probing questions. |
| `rename-code` | [SmartKit](https://github.com/wenyue/SmartKit) | Renames one symbol or tracked path and its real references; use for a precise rename across a repository. |
| `create-worktree` | [SmartKit](https://github.com/wenyue/SmartKit) | Prepares an isolated Git worktree; use when parallel work or existing checkout changes need protection. |
| `finish-worktree` | [SmartKit](https://github.com/wenyue/SmartKit) | Hands off work from a linked worktree through a PR, local fast-forward, or transfer to another checkout for review. |
| `codebase-design` | [Matt Pocock](https://github.com/mattpocock/skills) | Clarifies module interfaces and responsibilities to improve encapsulation, testability, and code navigation. |
| `domain-modeling` | [Matt Pocock](https://github.com/mattpocock/skills) | Defines domain terminology, maintains glossaries, and records architectural decisions. |
| `writing-for-agents` | [Matt Pocock](https://github.com/mattpocock/skills) | Writes or edits agent-facing documents with clear instructions, boundaries, and conditions for action. |
| `rule-markdown-writing` | [SmartKit](https://github.com/wenyue/SmartKit) | Writes Markdown across languages for replies, reports, and templates. Includes a checker for Chinese Markdown. |
| `rule-chinese-writing` | [SmartKit](https://github.com/wenyue/SmartKit) | Guides Chinese terminology, punctuation, and spacing in text that mixes Chinese with other scripts. |
| `cross-session-communication` | [SmartKit](https://github.com/wenyue/SmartKit) | Coordinates messages between agent sessions, preserving user intent, authorization boundaries, and evidence without blocking independent work. |

## Use SmartKit Skills

The sections below cover SmartKit Skills from the first two groups, in their overview order. Ask for a Skill by name in your message, as in the examples below. Manual-only Skills require that explicit request; user-invokable task Skills can also be selected automatically when the task fits.

### `what-changes`

Manually invoke this Skill to reconcile accumulated edits before implementation. It reports the current goals, exclusions, unresolved choices, and intended file changes without editing anything. After unresolved choices are settled, it asks whether to begin implementation.

Example: “Use `what-changes` to review the accumulated changes from this conversation; do not implement them yet.”

### `judge`

Use `judge` to get an independent, read-only answer. For a claim, it checks what the evidence supports. For an action, it explains whether it makes sense and what would happen. When you need to choose between options, it recommends one and explains the trade-off.

“`/judge` delete this file” asks whether the file can be removed and what would be affected. “`/judge` should we delete this file or merge it into the main configuration?” asks for a comparison.

### `review-for-humans`

Manually invoke this Skill to understand changes file by file, with explanations and separate judgments of reasonableness and elegance. Specify a PR, branch, or selected files. PR reviews default to skipping files the current GitHub viewer has marked viewed; local reviews, including requests without a scope, cover only unstaged changes relative to the index. You can explicitly include viewed PR files or staged local changes. It skips test files and displays complete files in groups; ask to continue for the next group, or select numbered findings to fix or suggestions to optimize.

Example: “Use `review-for-humans` to explain my unstaged changes.” Then: “Fix item 2 and continue.”

### `collect-todos`

Manually invoke this Skill to save selected deferred tasks in the project's declared tracker, then return to the main task. It checks for existing records and reports verified links. Configure the project's tracker first; the Skill does not choose a replacement destination when one is missing.

Example: “Use `collect-todos` to record the cache cleanup we discussed for later, then continue the login fix.”

### `write-agent`

Name the role and the task you want to delegate. If a Skill already defines the workflow, name it so the agent can use it.

“Use `write-agent` to create a verifier that runs our verification Skill on a completed change and reports the verdict and any failing checks.”

### `setup-project-agents`

Manually invoke this Skill to initialize or upgrade project agent configuration, or update/restore local configuration from a configuration repository. State the operation you want, or let it inspect local state read-only and recommend one before you choose:

| Local state | Recommendation |
| --- | --- |
| Usable managed configuration, including in a fresh checkout | Apply required migrations. A confirmed backup also makes repository restoration available. |
| Configuration absent or unusable, with a confirmed backup | Restore local configuration from the configuration repository. |
| Configuration absent or unusable, with no known backup and no unresolved source evidence | Initialize configuration. You can still identify an existing backup before proceeding. |
| Local configuration cannot yet be assessed, or absent/unusable configuration has an unresolved backup source | Clarify only the missing evidence needed for that recommendation; unavailable evidence does not mean no backup exists. |

For an initialized project with no required migrations, Setup skips regenerating project configuration and checks whether the repository still needs its initial OpenWiki.

Full setup checks project Rules, Skills, custom Agents, and MCP mappings, supplies missing tracker, triage-label and domain context, and prepares local CodeGraph. After configuration is ready, it automatically creates an OpenWiki if the repository lacks one. First setup establishes whether configuration is shared through the project, kept only on this machine, or backed up in a separate private repository. Existing storage choices carry forward. State an explicit limit when you only want local synchronization or a Rule-index update.

“Update or restore local configuration from the configuration repository” applies a snapshot in one direction: **configuration repository → current project**. It serves both new checkouts and existing projects. Within the selected backup scope, files may be added, overwritten or deleted; you choose whether to accept the actual differences before application. Saving local edits back to the repository is a separate operation. Restoration then checks local prerequisites without regenerating configuration, preparing services or publishing source changes; it does not complete full setup. Automatic startup synchronization is optional and defaults to off. Session startup does not discover missing configuration or ask to restore it.

Examples: “Use `setup-project-agents` to upgrade this repository's agent configuration.” Or: “Use `setup-project-agents` to restore local configuration from my configuration repository.”

### `diagnose-agent-session`

Ask for this Skill by name to get a diagnosis at any usage level. For another session, give the client and session ID. The report explains the conclusion and compares final-turn and whole-session token usage, tool activity and estimated API-equivalent cost. Missing values appear as `-`.

On Codex, Cursor, GitHub Copilot CLI and Qoder, the completion hook requests one follow-up when local counters confirm that a single completed turn exceeded 10 million tokens. The parent asks one native subagent to assess the task summary and recorded counts without using tools, selecting a read-only role when available. If the task is missing, the subagent receives the counts with “task unavailable” and the outcome is inconclusive. Your client may show the delegation.

Reasonable usage produces no diagnostic report. An unavailable subagent, an unidentified task or insufficient evidence produces a short inconclusive notice. Only an abnormal verdict triggers a Tokscale lookup, which may scan local usage records, contact pricing endpoints and update its cache. The diagnostic report follows even if pricing fails.

Example: “Use `diagnose-agent-session` to investigate tool activity and waits in the current Codex turn.”

### `maintain-project-config`

Ask to inspect, edit, back up or restore a project’s Agent configuration. The assistant can select this Skill for the requested operation. Routine edits are verified in the project. When using a personal configuration repository, save and push the selected changes.

Example: “Update this project’s Rules, verify them, and back up these changes to my configuration repository.”

### `implement`

Ask the assistant to carry out a task, directly or from a ticket or spec. It uses `implement` when the requested work has no dedicated workflow. An existing release procedure still governs a deployment, and a request to review a PR follows the review workflow.

The assistant handles straightforward work directly. It may delegate when each part can be completed and checked independently and the benefit of specialized or parallel work justifies the handoffs. It verifies the outcome in either case. When the task creates, revises, or removes a deliverable, it also considers independent review for risks such as omissions or regressions.

For example, “Check which version is actually running in each of our three test environments and tell me where it differs from the release manifest.”

### `refactor-code`

Use this Skill for one concrete code target with a known structural problem. Name the target and the problem to remove; it improves internal structure while preserving supported behavior and external contracts. An open-ended search for architecture improvements is a different task.

Example: “Use `refactor-code` to remove duplicated escape handling in `parse_record`, preserving its input order and error behavior.”

### `cleanup-worktree`

Ask “Which worktrees can I delete?” for a read-only assessment. Ask “Clean up this repository’s worktrees and open or update PRs for remaining work” to remove delivered or demonstrably obsolete work and create or reuse PRs for remaining changes. Each PR explains the goal, whether to reimplement it, and whether to merge the current version. Name a worktree to limit the scope, including after a manual merge.

### `write-rules-and-skills`

Use this Skill to author or revise one reusable Agent Rule or Skill. You can ask for it by name or let the Agent select it when the task fits. Describe the intended job, readers, and constraints. It produces one coherent artifact with required checks and quality, change, and correctness reviews; publication and installation are separate actions.

Example: “Use `write-rules-and-skills` to write a project Rule requiring verification of exported records before replacing an existing export.”

## Third-party Skills and tools

### Included Skills

SmartKit includes selected Skills from the following projects, with SmartKit-specific adaptations. They are installed with the plugin. The overview above lists the individual Skills and their sources.

| Source | Focus | License |
| --- | --- | --- |
| [Matt Pocock Skills](https://github.com/mattpocock/skills) | Planning, specifications, implementation, research, and review workflows. | [MIT](licenses/mattpocock-skills-LICENSE.txt) |
| [ponytail](https://github.com/DietrichGebert/ponytail) | Simple coding solutions, change reviews, codebase audits, and technical debt tracking. | [MIT](licenses/DietrichGebert-ponytail-LICENSE.txt) |
| [Diagram Design](https://github.com/cathrynlavery/diagram-design) | Branded diagrams, diagram imports, and HTML/SVG/PNG output. | [MIT](licenses/cathrynlavery-diagram-design-LICENSE.txt) |
| [OpenWiki](https://github.com/langchain-ai/openwiki) | Repository Wiki generation, updates, and retrieval. | [MIT](licenses/langchain-ai-openwiki-LICENSE.txt) |

Ask “Use `openwiki` to initialize this repository’s Wiki” or “Update the Wiki from the current source and tests.” Pages are written in English under `openwiki/` and follow the project’s Agent configuration storage mode: project-shared, machine-only, or the same separate configuration repository. Existing Rules, execution Skills, and ADRs retain their responsibilities.

### Tools

SmartKit configures or recommends the following tools. Full project setup prepares CodeGraph on the current machine: it installs the tool when missing, initializes or synchronizes the project's index, and verifies the running service. Setup requires authorization for those effects. Every session in an initialized SmartKit project checks CodeGraph again and reminds you when it needs attention. Tokscale is installed separately. The plugin owns the MCP configuration for CodeGraph, Playwright, and OpenWiki: at session start, SmartKit removes same-named entries from your user-level MCP configuration.

| Tool | Purpose | Installation and use |
| --- | --- | --- |
| [CodeGraph](https://github.com/colbymchenry/codegraph) | Navigates indexed code through symbols and call relationships. | Required for projects initialized by SmartKit. Full setup prepares the local installation, index and service; the plugin includes MCP configuration. Index databases remain local to each working tree. |
| [Tokscale](https://github.com/junhoyeo/tokscale) | Supplies token usage and estimated cost evidence for `diagnose-agent-session`. | Make `tokscale` available on PATH; available diagnostic data depends on the client and its recorded usage. |
| [Playwright MCP](https://github.com/microsoft/playwright-mcp) | Provides browser automation. | The plugin includes MCP configuration; the client uses `npx` to obtain and launch `@playwright/mcp`. Requires Node.js 18 or newer and `npx` on PATH. |
| [OpenWiki](https://github.com/langchain-ai/openwiki) | Searches and maintains repository Wikis. | The plugin supplies the Skill and pinned MCP launcher. Requires Node.js 22.22.0 or newer and `npx` on PATH; generation uses the coding assistant’s model session. |

Hook launchers warn on stderr when execution exceeds 0.2 seconds. Timing includes the Python preflight and handler; it preserves the original output and exit status and never blocks a task because of elapsed time.

## Install the plugin

Install your preferred coding assistant and Python 3.8 or newer first, with `python` available on PATH for SmartKit Hooks and project setup. OpenWiki requires Node.js 22.22.0 or newer; Playwright MCP requires Node.js 18 or newer. Both need `npx` on PATH. Then follow your assistant's instructions below.

### Codex

```sh
codex plugin marketplace add wenyue/SmartKit
codex plugin add smartkit@wenyue
```

After installation, open a Codex CLI session and run `/hooks` to review and trust SmartKit's Hooks. Then start a new session or run `/clear`. You can also install from the added marketplace through `/plugins`. See the [Codex plugin guide](https://learn.chatgpt.com/docs/plugins).

### Cursor

Clone the plugin into Cursor's local plugin directory:

```sh
git clone https://github.com/wenyue/SmartKit.git "$HOME/.cursor/plugins/local/smartkit"
```

Restart Cursor or run `Developer: Reload Window`, then open Customize to confirm the plugin is loaded. Your organization must allow local plugin imports. For team marketplace installation, see the [Cursor plugin guide](https://cursor.com/docs/plugins).

### GitHub Copilot CLI

```sh
copilot plugin marketplace add wenyue/SmartKit
copilot plugin install smartkit@wenyue
```

See the [Copilot plugin installation guide](https://docs.github.com/en/copilot/how-tos/copilot-cli/customize-copilot/plugins-finding-installing).

### Qoder

```sh
qoder plugin marketplace add wenyue/SmartKit
qoder plugin install smartkit@wenyue
```

These commands require plugin marketplace support to be enabled in Qoder. See the [Qoder plugin guide](https://docs.qoder.com/cli/plugins).
