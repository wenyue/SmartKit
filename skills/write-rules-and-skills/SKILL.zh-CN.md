---
name: write-rules-and-skills
description: 编写、修订 Rule 与 Agent Skill，或维护其简体中文镜像。
---

# 编写 Rule 与 Skill

编写和修订英文指导时，Author 和 Quality Reviewer 都须遵循 **`smartkit:writing-for-agents`**。Author 据此设计读者完成任务的路径，Quality 据此独立判断这条路径是否可用。指导以够用为度：在日常使用中，具备相应能力的读者应当几乎都能准确、一致地理解要点。即使需要多写几句，也要保留已接受的结果、会影响决策的边界，以及读者理解它们所需的解释。

Candidate 和镜像映射都只涵盖归该 Rule 或 Skill 所有的文件。Skill 的 `AUTHORING.md` 属于它的配套 Markdown 文档。即使 Rule 或 Skill 链接到项目 ADR，或两者在同一次变更中修订，项目 ADR 也不纳入 Candidate 或镜像映射。

如果只需维护已定稿英文源文件的镜像，直接参见[镜像维护](#maintain-mirrors-of-final-english-sources)。本工作流不授予任何下游发布、安装、范围外翻译、提交或其他权限。

## 确立一个 Candidate 及其设计

每次编写、修订或重写英文指导的请求产出一个 **Candidate**：一份 Rule 或 Skill 及其范围内的配套资源。当前 Agent 担任 Controller；阅读 [Controller 契约](references/controller.zh-CN.md)，确立请求、权限、证据和完成条件。一位常驻 [Author](references/author.zh-CN.md) 负责设计和编写，并持续承担后续修复。将写作任务交给 Author 前，核对你与用户是否已达到这项任务所需的对齐深度。

在任何项目中，默认给实际生效的英文入口以及范围内编写或修订的每份英文配套 Markdown 文档配上同目录的简体中文镜像。修订只有英文版的产物时补上缺少的镜像，已有镜像则随源文件同步更新。遵循用户在所有者权限内明确指定的例外，或所有者规定的其他要求。冻结 Candidate 前，确认每个路径的所有权和写入权限，包括拟写入镜像位置上已存在的文件。

对于双语 Candidate，Controller 将完整的[简体中文镜像](references/chinese-mirrors.zh-CN.md)参考文档提供给 Author 和各位 Reviewer，并将源文件、镜像的确切路径及其操作一起冻结。Author 在英文文本稳定后翻译，并在检查前同步后续修复。

重写时，从工件当前的目标和必要约束出发，重新考虑内容、结构和机制，包括文件布局和 Skill 元数据。有依据时保留合理的选择；仅润色现有句子不算完成重写。重写本 Skill 时，本次调用由其完整的写入前指令治理。

目标 Skill 有 `AUTHORING.md` 时先阅读它。只有当某个有意的取舍很可能被后来的编写者撤销、且误撤代价高昂时，才创建或更新这份记录。显而易见或容易撤回的选择不必记录。记录决定及其理由；只有值得记住时才补充备选方案或后果。正常使用目标 Skill 时不加载这份记录。

## 审查完整且通过检查的版本

完整初稿通过必要检查后，取得三项判断：

| 视角 | 问题 |
| --- | --- |
| [Quality](references/quality-reviewer.zh-CN.md) | 预期读者能否顺利理解和使用它？ |
| [Change](references/change-reviewer.zh-CN.md) | 变更是否保留了应保留的含义，或有意修改了应修改的含义？ |
| [Correctness](references/correctness-reviewer.zh-CN.md) | 它是否满足真实请求，规定的行为能否奏效？ |

Reviewer 遵循[公共行为要求](references/reviewer.zh-CN.md)及各自的专业契约。他们指出有证据支持的缺陷；Author 选择修复方式。Controller 选择所需的独立身份，让所有判断对应同一版本，并将属于用户决定的问题交给用户。Correctness 判断是否需要观察实际行为。需要时，由 Correctness 委派 [Runner](references/runner.zh-CN.md) 执行有界任务，并在返回 `PASS` 前评估实际结果。

## 以证据完成交接

在约定的迭代预算内重复编写、检查和审查。验收标准保持不变；可选改进不必延迟交付已经通过验收的结果。只有同一份最终 Candidate 通过全部必要检查和全部三项审查，才能返回 `COMPLETE`。否则返回 `NEEDS_INPUT` 或 `BLOCKED`，指出未解决的依赖，并保留证据。

按 [Controller 的最终交接清单](references/controller.zh-CN.md#finalize-and-hand-off)组织回复。

## 维护已定稿英文源文件的镜像 <a id="maintain-mirrors-of-final-english-sources"></a>

请求仅涉及简体中文镜像时，使用本 Skill 随附的完整[简体中文镜像](references/chinese-mirrors.zh-CN.md)参考文档。一个请求可涵盖单份或多份产物。写入前明确已授权的源文件与镜像映射，以及确切的创建、更新、移动或删除操作。拟写入的位置如有其他所有者的文件，保留该文件并报告缺少的权限。

保留英文源文件原样。直接按参考文档操作，核对最终译文和链接，运行必要检查，并报告变更路径、结果及尚未解决的依赖。仅维护镜像的请求到此结束，无需创建编写 Candidate 或召集其 Reviewer。
