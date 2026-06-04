# Vibe Coding 防护

当实现主要来自 agent 辅助、大段自然语言提示、快速原型转生产，或短时间产生大规模多文件改动时，使用这份清单。

## 常见失败模式

| 失败模式 | 文档防护 |
| --- | --- |
| 代码能跑一次，但没人理解所有权 | 增加子系统说明：owner 文件、入口点、测试 |
| spec 写一套，生成代码做另一套 | 以当前代码对齐文档，并记录被拒绝的旧假设 |
| API 或 schema 悄悄漂移 | 更新路由/schema 文档，并加入验证命令 |
| prompt 漏掉安全要求 | 文档明确鉴权、输入校验、密钥处理、必跑扫描/测试 |
| 依赖膨胀 | 记录新增依赖、使用原因、初始化位置 |
| 大范围多文件改动但测试薄弱 | 写明 `已验证` 命令和剩余测试缺口 |
| agent 在同一区域反复犯错 | 增加短项目记忆规则，并链接到更深的 gotcha/runbook |
| 生成代码绕过领域 review | 标记该区域后续变更必须经过人类或领域专家 review |

## 最小复核问题

- 未来维护者不重读完整 diff，也能解释新行为吗？
- 公共契约、数据契约和状态修改边界是否已经写清楚？
- 测试或 smoke check 是否覆盖了最高风险的生成代码路径？
- 密钥、私有数据、鉴权流程、迁移和外部调用是否被明确处理？
- 文档是否写下了为什么选择这种方案，而不只是写“改了什么”？
- 是否只有一个清晰的权威文档，还是新制造了多个真相源？

## 实用规则

- 把“感觉”转成契约：输入、输出、边界、验证命令。
- 任务和文档都要小到人类能 review。
- 把 AI 生成代码当作外部贡献：读懂、测试、review，并记录非显然部分。
- 和 agent 迭代时使用频繁 commit 或保存点。
- 鉴权、支付、数据丢失、迁移、不可逆操作、核心业务规则，不要只靠 agent 自动改完就合入。
- 框架行为可能变化时，优先查官方文档。

## 资料锚点

- Google 文档指南强调：文档应说明如何上手、测试、调试、发布，并把已实现设计决策保存为历史档案，而不是留下半真半假的说明：https://google.github.io/styleguide/docguide/best_practices.html
- GitHub Copilot 指南建议拆解复杂任务、提供明确需求和例子，并验证生成代码的准确性、安全性、可读性和可维护性：https://docs.github.com/en/enterprise-cloud@latest/copilot/get-started/best-practices
- GitHub coding agent 任务指南建议使用仓库级和路径级说明，并提醒复杂、领域重、敏感或大范围设计一致性任务不能轻率交给 agent：https://docs.github.com/en/copilot/tutorials/cloud-agent/get-the-best-results
- Anthropic 大型代码库实践说明：当代码变更需要安全审查或文档更新时，使用聚焦 skill 加载对应流程很有效：https://claude.com/blog/how-claude-code-works-in-large-codebases-best-practices-and-where-to-start
- Devplan 的 spec-driven workflow 区分输入规格与输出规格，例如 research、plan、coding notes、review feedback 和 findings：https://docs.devplan.com/dev/spec-driven-dev/
- TechTarget 的安全讨论强调：prompt 中要明确安全要求，避免输入 secrets/PII，并用 code review/testing 控制风险：https://www.techtarget.com/searchsecurity/tip/Vibe-coding-security-risks-and-how-to-mitigate-them
- RapidNative 的 vibe coding 风险指南强调：可维护性、安全、人类 review、小 prompt、checkpoint、测试/扫描，以及知道什么时候不该 vibe coding：https://www.rapidnative.com/blogs/vibe-coding-risks-best-practices
- 社区技能 `documentation-and-adrs` 强调记录决策、API 变化和未来 agent 需要的上下文：https://github.com/addyosmani/agent-skills/blob/main/skills/documentation-and-adrs/SKILL.md
- 社区技能 `agents-project-memory` 强调保持 `AGENTS.md`/`CLAUDE.md`/`CODEX.md` 项目记忆简短，并把长规则移动到链接文档：https://eliteai.tools/agent-skills/agents-project-memory
