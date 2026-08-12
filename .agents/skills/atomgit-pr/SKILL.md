---
name: atomgit-pr
description: "AtomGit PR 工作流工具。当用户需要在本仓库或 AtomGit 上"创建PR"、"更新PR描述"、"同步PR标题/正文"、"生成PR摘要"、"create pull request"、"open merge request"、"update PR description"、"generate PR summary"或围绕 PR 管理动作工作时调用。它负责 PR 资源的创建和维护，不负责通用代码 review；只要目标是本仓库的 PR / merge request 管理，默认优先使用本 skill，而不是 GitHub 默认能力。"
license: MIT
---

# AtomGit PR Workflow Tool

创建新 PR、提取 PR 管理上下文或更新现有 PR 描述。

在 oebuild 仓库中，只要用户提到 PR / merge request 且未明确指定 GitHub，默认视为 AtomGit 工作流并优先使用本 skill。

## 环境准备

**重要**: 在使用此 skill 前，必须先安装 AtomGit SDK 并确保环境变量已配置：

```bash
# 安装 AtomGit SDK
pip install --user -e .agents/atomgit_sdk --no-build-isolation

# 确保 ATOMGIT_TOKEN 已加载
source ~/.bashrc
```

## 获取 Fork Owner（必需）

在创建 PR 前，**必须**先通过 `git remote -v` 获取 fork owner：

```bash
git remote -v
```

输出示例：
```
origin    git@atomgit.com:YourName/oebuild.git (fetch)
origin    git@atomgit.com:YourName/oebuild.git (push)
upstream  https://atomgit.com/openeuler/oebuild (fetch)
upstream  https://atomgit.com/openeuler/oebuild (push)
```

从中提取 fork owner（即个人仓库的用户名，如 `YourName`），然后通过 `--fork-owner` 参数传递给脚本。

## 快速使用

### 创建 PR (推荐 Agent 方式)

Agent 在创建 PR 时，描述应围绕本次提交真正的审阅重点组织内容。

**PR 描述强制要求：**

1. **默认使用中文撰写**：PR 标题和正文描述均默认使用中文。
2. **超链接使用**: 对相关的 Issue、PR、技术规范或设计文档，必须使用 Markdown 超链接进行关联。
3. **深度结构化内容**:
   - **背景与动机**: 说明问题根源、业务痛点或需求背景。
   - **方案概述**: 描述解决思路、关键设计决策。
   - **技术细节**: 按模块拆解关键变更。
   - **验证结果**: 写清楚场景、方法与结果。

```bash
# 1. 获取变更信息
git diff upstream/master..HEAD

# 2. Agent 分析并生成专业描述

# 3. 创建 PR
python3 .agents/skills/atomgit-pr/scripts/pr_creation.py \
  --branch feat/my-feature \
  --fork-owner alichinese_admin \
  --title "feat: technical summary" \
  --description-file pr_description.md
```

### 基础用法

```bash
# 获取 fork owner
git remote -v

# 创建 PR
python3 .agents/skills/atomgit-pr/scripts/pr_creation.py \
  --branch feat/my-feature \
  --fork-owner alichinese_admin \
  --title "fix: specific issue" \
  --body "## Background\n...\n## Changes\n..."

# 跨仓库：直接指定目标仓库
python3 .agents/skills/atomgit-pr/scripts/pr_creation.py \
  --branch feat/my-feature \
  --fork-owner alichinese_admin \
  --owner some-org --repo some-repo \
  --body "..."
```

### 生成/更新 PR 描述

```bash
# 提取 PR 上下文
python3 .agents/skills/atomgit-pr/scripts/pr_management.py --pr 123 --fetch-info

# 更新 PR 描述
python3 .agents/skills/atomgit-pr/scripts/pr_management.py --pr 123 --update-pr description.json
```

## API 说明

### pr_creation.py

创建新的 Pull Request。

**参数**:
- `--branch`: 分支名（可选，默认当前分支）
- `--fork-owner`: Fork 仓库的 owner（**必需**）
- `--title`: PR 标题（可选，自动生成）
- `--body`: PR 描述（可选，自动生成）
- `--base`: 目标分支（默认：master）
- `--owner`: 目标仓库 owner（可选，覆盖 `config.json`）
- `--repo`: 目标仓库 repo（可选，覆盖 `config.json`）
- `--url`: AtomGit / GitCode 仓库或 PR 链接（可选，自动解析）
- `--draft`: 创建草稿 PR（可选）
- `--dry-run`: 仅显示计划，不创建

### pr_management.py

管理和维护已有 PR 的数据。

**模式**:
1. `--pr <NUM> --fetch-info`: 提取 PR 的完整上下文
2. `--pr <NUM> --update-pr <JSON>`: 将 Agent 生成的描述同步到服务器

## PR 描述格式

PR 描述**默认使用中文**撰写，常见章节包括：

- **背景与动机**：为什么要改
- **方案概述 / 技术细节**：改了什么、为什么这样改
- **验证结果（可选）**：仅在存在真实验证时写清场景、方法与结果

## 注意事项

1. **分支命名**: 建议使用 `feat/`, `fix/`, `docs/`, `refactor/` 等前缀
2. **提交信息**: 确保提交信息符合规范
3. **CI 检查**: 确保 CI 通过后再合并
