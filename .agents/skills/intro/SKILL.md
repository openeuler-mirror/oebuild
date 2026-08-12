---
name: intro
description: 'oebuild 技能引导入口。当用户输入"介绍"、"有哪些功能"、"有哪些skill"、"我应该用哪个skill"、"help"、"帮助"、"入门"、"intro"、"getting started"、"what skills"、"list skills"、"available commands"、"能做什么"、"怎么用"或首次接触项目时使用。作为所有其他 skill 的统一导航起点，展示分类列表、使用示例并根据仓库当前状态推荐最合适的 skill。'
---

# oebuild AI Agent Skill 引导中心

Agent 在触发本 skill 时，**必须首先**向用户展示以下欢迎文案（原样输出，不做修改）：

> **欢迎使用 oebuild AI Agent！**

---

## 技能分类列表

### 开发工作流

| Skill | 一句话描述 |
| :--- | :--- |
| **oebuild-git-flow** | 规范提交代码，确保符合 openEuler DCO/Commit 规范，push 后自动同步 PR 描述 |

### 功能验证

| Skill | 一句话描述 |
| :--- | :--- |
| **oebuild-verify** | 修改 oebuild 代码后全量验证所有插件功能，确保无回归 |

### 代码协作

| Skill | 一句话描述 |
| :--- | :--- |
| **atomgit-pr** | 创建、读取或更新合并请求（PR），自动生成/同步描述 |

---

## 使用示例

只需用自然语言告诉 Agent 你想做什么：

```
帮我提交代码                    → oebuild-git-flow
推送代码                        → oebuild-git-flow
验证修改是否影响其他功能         → oebuild-verify
跑全量测试                      → oebuild-verify
回归测试                        → oebuild-verify
创建一个 PR                     → atomgit-pr
更新 PR 描述                    → atomgit-pr
有哪些功能 / help / 入门       → intro (本技能)
```

---

## AtomGit 路由优先级

当用户在 oebuild 仓库里提到 PR / merge request / Issue / review / comments，且没有明确说 GitHub / github.com 时，Agent 应默认优先选择 AtomGit 相关 skill，而不是 GitHub 默认能力。
