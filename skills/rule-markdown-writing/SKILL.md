---
name: rule-markdown-writing
description: Use when writing, revising, or reviewing Markdown replies, reports, documents, examples, or templates in any language, including templates for multilingual output.
---

# Markdown Writing

Use CommonMark syntax as the baseline. Use extensions such as GitHub Flavored Markdown (GFM) tables when the intended viewer supports them. In a multilingual template, keep the same structure and write the headings, labels, table cells, and prose examples in the output language.

## Make the block structure explicit

Use `## Heading` for a section and `### Heading` for a subsection. Separate paragraphs with a blank line. Start a bullet with `- ` and a numbered step with a marker such as `1. `. Align a nested list, a continuation paragraph, or a fenced example under its parent item's text.

In a GFM table, separate cells with ASCII pipes. Give the header and its delimiter row the same number of cells, using `---` for each delimiter cell. Escape a pipe that belongs to a cell's text as `\|`, including inside inline code.

In prose, a visible pipe follows the template. In the change-report format with a pipe between the kind label and its explanation, write `Label | Explanation` with spaces in English and `标签｜说明` without spaces in Chinese. Other formats retain their own separators. For example, a numbered question or user-action title can use spaced ASCII pipes in both languages.

## Distinguish prose from literals

In conversation, progress updates, and final reports, use inline code for identifiers and literal data values at every mention. Keep their exact spelling and case so the reader can find a class, function, variable, configuration key, JSON field, or status value in the source. Explain what it does in the reader's language, adding a brief gloss on first use when helpful.

Enclose inline code in matching backtick runs longer than any run within the literal. If the literal starts or ends with a backtick, add one space inside each delimiter to keep the runs separate. For example, the source ``` `` `key` `` ``` displays `` `key` ``. When the content begins and ends with an ASCII space, CommonMark removes one space from each end unless the content consists entirely of spaces.

For a multiline example, open and close a fence on separate lines. Choose matching backtick or tilde fences longer than any fence inside the example. Link descriptive words using `[label](destination)`. A translated label can name the same destination; resolve relative paths and fragments from the document that contains the link.

## Mark the intended words in bold

Pair `**` directly against the text to emphasize. A space just inside either delimiter prevents it from opening or closing. When a label introduces an explanation, bold only the label and put the colon outside. Match the visible punctuation and spacing to the output language.

Punctuation at an edge makes the character just outside it matter. In `prefix**(note)**`, the opening pair follows a letter and precedes punctuation, so it cannot open the span. Write `prefix(**note**)` to emphasize the word inside the parentheses. In `**Done.**Next`, the closing pair follows punctuation and precedes a letter, so it cannot close. Write `**Done**. Next` to emphasize the word or `**Done.** Next` to include the period. A span can touch letters on the outside, as in `un**do**ing`.

At a Chinese sentence boundary such as `**结论。**后文`, the closing pair sits between `。` and `后`. Write `**结论**。后文` to emphasize the word while keeping ordinary Chinese spacing. A bold sentence can keep its punctuation when the closing pair is followed by a space, as in `**精简呈现。** 后文`.

In a structured report action menu, the bullet marker belongs to Markdown. The option letter, its period, the optional recommendation, and the colon are visible text. For example, a draft review report might offer this action.

- A. **Save** (recommended): Keep the draft for later.

The English form uses one space after the letter's period, before the parenthesized recommendation, and after the colon. In the Chinese form checked by `--action-menu`, follow the fullwidth period `．` with one space. Join the bold label, optional `（推荐）` marker, fullwidth colon `：`, and explanation without spaces. Without a recommendation, the colon follows the label directly.

## Check Chinese Markdown files

For mechanical review of Chinese in UTF-8 files, the optional [checker](scripts/check_chinese_markdown.py) runs read-only with Python 3.8 or newer. Resolve `<skill-root>` from the loaded Skill. Pass absolute paths or paths relative to your working directory.

```sh
python "<skill-root>/scripts/check_chinese_markdown.py" report.md
python "<skill-root>/scripts/check_chinese_markdown.py" --action-menu review-report.md
```

In Chinese prose and examples in `md` or `markdown` fences, the default checks simple same-line `**` pairs and extra ASCII spaces beside Chinese punctuation or between Han characters, including across simple emphasis and inline or explicit reference links. Use the default for ordinary question options and other lettered lists. For reports that use the structured action-menu format above, `--action-menu` also checks bold field labels followed by a colon and the headers of lettered Chinese action rows. A finding names its file and line. Exit 0 means no finding within these checks, 1 means findings, and 2 means usage or input failed, including when another file had findings. Review flagged text in context. A preview in the target renderer can help with complex containers, raw HTML, and nested or multiline emphasis.
