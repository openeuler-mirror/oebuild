# AI Agent 技能库 (Skills)

此目录包含了专为 AI Agent 设计的技能插件，用于自动化 oebuild 项目中的各种开发工作流。

## 技能清单

| 技能名称 | 分类 | 主要触发场景 (Triggers) |
| :--- | :--- | :--- |
| [intro](./intro) | 引导 | 「介绍」「有哪些功能」「help」「入门」「intro」等，作为所有 skill 的导航入口。 |
| [oebuild-git-flow](./oebuild-git-flow) | 工作流 | 提交代码、推送至个人仓库、确保符合 openEuler DCO/Commit 规范。 |
| [oebuild-verify](./oebuild-verify) | 验证 | 验证 oebuild 修改是否影响其他功能、跑全量测试、回归测试。 |
| [atomgit-pr](./atomgit-pr) | AtomGit | 管理 PR 生命周期：创建、读取上下文、更新标题/描述、生成摘要。 |

---

## 如何增加新技能

若要向本项目添加新技能，请遵循以下步骤：
1. 在 `.agents/skills/` 下创建一个新目录。
2. 添加 `SKILL.md` 文件，确保 `description` 字段采用 **if-then** 条件触发风格（包含中英双语关键词）。
3. 编写技能所需的配套脚本（Python/Bash）或库文件。
4. 更新此 `README.md` 文件，将新技能添加到清单表格中。
5. 更新 `AGENTS.md` 中对应的技能索引。
6. 更新 `intro/SKILL.md` 中的分类列表。
