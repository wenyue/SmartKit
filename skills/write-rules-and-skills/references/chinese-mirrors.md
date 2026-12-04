# Simplified-Chinese mirrors

This bundled reference supports both bilingual Rule or Skill authoring and mirror-only maintenance. Read it from the selected writer's distribution. The English document is the operative source. Its Simplified-Chinese mirror is documentation beside it: `SKILL.md` pairs with `SKILL.zh-CN.md`, and `<stem>.md` with `<stem>.zh-CN.md`, including supporting Markdown in scope. Discovery and required-loading paths point to the English source.

## Establish the source and operation

Use the caller's authorized source-to-mirror mappings and exact create, update, move or delete operations. For a move, include both the old and new mirror paths. For a deletion, identify the retired source or mapping and the exact mirror to remove. A nearby file or a language suffix alone establishes no permission to write.

For each surviving mirror, read the complete final English source as documentation to translate. Leave it unchanged during translation. If its meaning cannot be translated faithfully, identify the ambiguity for its owner before completing the affected mirror.

## Preserve meaning and reading structure

Preserve every requirement, relationship, exception and degree of force. Translate headings, field labels and ordinary Markdown examples. Keep headings one-for-one at the same levels, preserve block structure, paragraph boundaries and the scope of emphasis, and rephrase sentences within a paragraph as needed for idiomatic Chinese. Preserve protected literals, including code blocks and inline code, verbatim.

## Resolve links in the final layout

Resolve each relative link from its English source first. Select the corresponding declared or existing mirror if the file and any referenced section will be reachable there in the final layout. Add qualifying anchors to mirrors within scope as described below. If a retained mirror lacks the fragment and adding it is outside scope, or if no mirror exists, use the canonical destination with its fragment. When neither destination resolves, report the broken reference to its owner. Calculate the relative path from the translated file to that destination, preserving any query and fragment. Keep destinations with a scheme, root-relative paths and self-fragments unchanged.

In requested mirrors, add or retain explicit anchors only for headings targeted by supplied English Rules or Skills, other relevant available Rule or Skill documents, or caller-specified planned Rule or Skill references. A link solely from ordinary repository documentation does not qualify. Preserve each referenced source identifier verbatim, including generated heading identifiers. Place its anchor on the translated heading line, after one space, with double quotes and an explicit closing tag. For example, a Rule linking to `#validation` requires this form in its translated destination:

```markdown
## 验证 <a id="validation"></a>
```

## Verify the resulting set

Read every completed translation for semantic completeness, natural standalone reading, consistent terminology, structure, links and anchors. For moves and deletions, check incoming links against the final layout, including references between files in the same batch. Repair links within authorized scope and report any remaining caller or owner dependency. Run required mechanical checks on the changed mirrors, correct in-scope failures and rerun. Report the changed paths, checks and unresolved ambiguity or blockers.
