# oebuild Agent Guide

> oebuild: openEuler Embedded workspace generator and build tool

## 项目结构

```
oebuild/
├── src/oebuild/              # 核心源码
│   ├── app/plugins/          # 命令插件（bitbake, generate, deploy, run_qemu 等）
│   ├── app/conf/             # 配置文件（plugins.yaml）
│   ├── docker_proxy.py       # Docker 容器管理
│   ├── util.py               # 工具函数
│   ├── configure.py          # 构建配置管理
│   ├── parse_param.py        # 参数解析
│   ├── version.py            # 版本号
│   └── const.py              # 常量定义
├── workflows/                # Jenkins 流水线
│   ├── jenkinsfile_release   # 版本发布流水线
│   └── jenkinsfile_gate      # 门禁流水线
├── .agents/skills/           # Agent 技能库
├── config.json               # AtomGit API 配置
├── pyproject.toml            # 项目配置
└── setup.py                  # 构建脚本
```

## 编码规范

### Python 风格

- Target: Python 3.8+
- 遵循项目现有代码风格

### Commit 规范（openEuler DCO）

```
<area>: <subject>          # max 80 chars, no Chinese, no trailing punctuation

<body>                     # explain "why" and "what", max 100 chars/line, no Chinese

Signed-off-by: Name <email>  # 必须，使用 git commit -s
```

## 关键约定

### 提交范围

- 只暂存和提交本次任务相关的文件，禁止 `git add .`
- 使用 `git add <specific-paths>` 精确暂存
- 提交前用 `git diff --cached --stat` 确认暂存范围

### 远端约定

- `origin`: 个人 fork（用于 push）
- `upstream`: 主仓库 openEuler/oebuild（用于 PR）

### 新增技能时的必改文件

新增 skill 时，以下文件**必须同步更新**：

1. **`AGENTS.md`**（本文件）— 更新「Agent 技能索引」中对应分类的表格
2. **`.agents/skills/README.md`** — 更新技能清单表格和分类说明
3. **`.agents/skills/intro/SKILL.md`** — 更新技能分类列表和使用示例

## Agent 技能索引

所有技能位于 `.agents/skills/` 目录，每个技能包含 `SKILL.md` 定义触发条件和工作流。

### 引导

| 技能 | 触发场景 |
|------|---------|
| [intro](.agents/skills/intro) | 「介绍」「help」「有哪些功能」「入门」 |

### 工作流

| 技能 | 触发场景 |
|------|---------|
| [oebuild-git-flow](.agents/skills/oebuild-git-flow) | git commit、git push、DCO sign-off、提交规范 |

### 验证

| 技能 | 触发场景 |
|------|---------|
| [oebuild-verify](.agents/skills/oebuild-verify) | 验证修改是否影响其他功能、跑全量测试、回归测试 |

### AtomGit 协作

| 技能 | 触发场景 |
|------|---------|
| [atomgit-pr](.agents/skills/atomgit-pr) | 创建 PR、更新 PR 描述、生成 PR 摘要 |

> 详见 `.agents/skills/README.md` 获取完整的分类说明和使用指南。
