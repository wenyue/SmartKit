---
name: rule-chinese-writing
description: Use when drafting, revising, translating into, or reviewing Chinese prose, including replies and documentation. Also use for Markdown templates shared by English and Chinese, even when drafting the English source first, and for Markdown labels or emphasis in any language.
---

# Chinese Writing

Write for the person who will read the Chinese. Match their locale, vocabulary, and purpose. In a revision or translation, preserve the facts, actors, scope, conditions, exceptions, and degree of certainty or obligation. Rearrange clauses when that makes the same relationship easier to follow.

## Format Markdown labels and emphasis in any language

For Markdown with no Chinese prose or planned Chinese output, only this section applies. In Markdown prose and examples, bold only the words carrying the emphasis. When a label introduces an explanation, emphasize only the label and place its colon outside the bold span. Match the punctuation and spacing to the output language, as in `**Label**: Text` or `**标签**：正文`. If the emphasis fails to render, rephrase the passage.

## Say what happens

Use the words a colleague would use to describe the action or result. Name the actor when ownership matters, put a condition beside the action it controls, and replace abstract nouns with the verb they stand for. For example, if a service retries only on timeout and has a three-retry limit, “服务仅在超时后重试，最多重试三次。” preserves both constraints. “服务会自动重试三次。” promises three retries and drops the condition.

Lead with what the reader needs to know or do. Omit opening pleasantries, repeated conclusions, and assurances that add no information. Keep an established voice or a useful detail when editing another author's work.

## Choose terms by their use

Use the project's glossary and the names readers actually see in the product. For a concept in ordinary prose, prefer its established Chinese term for that audience. Keep an industry abbreviation such as API or SDK when readers know the concept by that name. Keep a product name in its approved form, including an official Chinese name where applicable. Add the original term on first mention when readers need it for lookup or to distinguish two meanings.

Keep commands, code, API keys, paths, and other values that readers must type, copy, or match exactly as written. A sentence can use both forms for different jobs. In “将重试次数写入 `retry_count`。”, the concept has a Chinese name and the field keeps its exact spelling. Apply the same distinction to link text and its destination, or a button's approved label and the explanation around it.

## Punctuate the sentence in its language

Use Chinese sentence punctuation in Chinese prose, including around Latin-script words. Use `、` between parallel items, as in “导出姓名、邮箱和电话”. Use `，` between clauses or successive actions. A full stop gives the reader a fresh start when a thought is complete. Use `：` when a label or an introductory clause leads into an explanation or list.

Use the target locale's quotation marks and parentheses. Preserve punctuation that belongs to an exact quotation or a literal, including ASCII parentheses in a call, dots in a version, and slashes in a path. Write consecutive Han characters without spaces in running Chinese, including across italics, as in `请*保存*后退出`. Follow the publication's spacing convention at Chinese–Latin and Chinese–number boundaries. Keep fullwidth sentence punctuation next to the text it belongs to.

## Design Markdown for both languages

Choose one Markdown structure that works in English and Chinese, then write the visible text and its punctuation in the output language. Keep ASCII list markers and their following space, heading markers, table pipes and separator rows, link brackets and parentheses, fences, and emphasis delimiters in their syntactic roles. Translate visible headings, table cells, link labels, and prose examples. Preserve code and destinations according to their own contracts.

When a visible pipe separates a label from its explanation in prose, use `Label | Explanation` in English with one space on each side of the ASCII pipe, and `标签｜说明` in Chinese with no spaces around the fullwidth pipe. Markdown tables use ASCII pipes in both languages.

In a lettered action menu, the list marker is Markdown. The option letter and its punctuation are visible text. English uses `- A. **Pass** (recommended): Publish as planned.` and Chinese uses `- A． **通过**（推荐）：按当前方案发布。` Leave one space after the letter's period in both languages. In English, leave a space before the parenthesized recommendation and after the colon. In Chinese, place the fullwidth parentheses, colon, and explanation directly against the preceding text. On other options, omit the recommendation and place the colon directly after the label. Show examples in the template's output language.

For emphasis in running prose, look at the characters on both sides of each delimiter. `提供**通过**。` renders with ordinary Chinese spacing. In `**结论。**后文`, the punctuation before the closing delimiter and the word after it prevent closure. Use `**结论**。后文` when emphasizing the word. An emphasized whole sentence can keep its punctuation when the delimiter can close, as in `**精简呈现。** 后文`.

## Check a Markdown file

For mechanical review of UTF-8 files, the bundled [checker](scripts/check_chinese_markdown.py) runs read-only with Python 3.8 or newer. Resolve `<skill-root>` from the loaded Skill. Pass file paths relative to your working directory or as absolute paths.

```sh
python "<skill-root>/scripts/check_chinese_markdown.py" report.md
python "<skill-root>/scripts/check_chinese_markdown.py" --action-menu options.md notes.md
```

The default checks ASCII spaces between Han characters, including across simple `*italics*`, and simple same-line pairs of `**` in Chinese Markdown prose and examples in `md` or `markdown` fences. For reports, `--action-menu` also checks bold field labels followed by a colon and the headers of lettered Chinese action rows. A finding names its file and line. Exit 0 means no finding within these checks, 1 means findings, and 2 means usage or input failed, including when another file had findings. Review flagged text in context. Preview complex containers, raw HTML, and nested or multiline emphasis in the target renderer. Judge the wording and translation against the intended meaning.
