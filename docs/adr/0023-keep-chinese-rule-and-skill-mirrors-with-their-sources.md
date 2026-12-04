# Keep Chinese Rule and Skill Mirrors with Their Sources

Store first-party Rule and Skill translations beside their canonical English Markdown as `<stem>.zh-CN.md`. English files retain their existing loading and discovery paths. Keeping the pair together lets a project move, review, and maintain it as one artifact. A translated link follows its English destination to a Chinese mirror when one is available and to the source otherwise.

The public writer owns the shared [mirror contract](../../skills/write-rules-and-skills/references/chinese-mirrors.md). Full Setup includes the English entry and its Chinese mirror in each generated Rule or Skill handoff. It tracks both outputs and indexes only the English Rule. The public writer maintains companions for project-owned Rules and Skills when it authors them in SmartKit-enabled projects. Existing files also gain companions through an explicit migration.

SmartKit maintainers use [Write Shared Rules and Skills](../../.agents/skills/write-shared-rules-and-skills/SKILL.md) for mirror-only maintenance. This supersedes the centralized Rule and Skill mirror layout and separate translation Skill described in [ADR 0009](0009-separate-authoring-protocol-from-role-launch.md) and [ADR 0010](0010-concrete-public-authoring-and-private-shared-overrides.md).
