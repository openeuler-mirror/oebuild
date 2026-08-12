---
name: oebuild-git-flow
description: "Handles Git commit and push workflow with openEuler Embedded compliance. Use when user asks to 'git commit', 'git push', '提交代码', '推送代码', 'git status', 'commit -s', 'DCO sign-off', 'check git message', 'euler compliance', '符合规范', '检查提交信息', 'Signed-off-by', or when preparing code for submission. Enforces openEuler Embedded commit message format (area: subject, body, Signed-off-by footer)."
---

# oebuild Git Workflow Guide

Automates the code commit process for the oebuild project, enforcing
openEuler Embedded specification.

## Core Specifications

### 0. Commit Scope — Only Commit What You Changed

**Do NOT blindly `git add .` and commit everything.** Before staging,
carefully inspect `git diff` and `git status` to ensure only files
related to the current task are included.

Practical rules:
1. Review `git status` output carefully.
2. Stage only the files that belong to the current task using
   `git add <specific-paths>`.
3. If unrelated files (not part of the current task) appear modified,
   skip them too unless the user asks to include them.
4. `build/`, `dist/`, `src/oebuild.egg-info/` directories should not
   appear in the staging area.

### 1. Commit Message Format

Must strictly follow this structure with exactly one blank line between
sections:

```
<area>: <subject>

<body>

<footer_tags>
```

- **Title (<area>: <subject>)**:
  - Format: `<module>: <brief description>` (e.g.,
    `bitbake: make nativesdk initialization optional`).
  - Length limit: Non-revert commits max 80 chars, revert commits max
    102 chars.
  - Subject must have at least 2 words, no trailing punctuation.
  - Exactly one space after colon.
  - No Chinese characters allowed.
- **Body**:
  - Must provide detailed description explaining "why" and "what".
  - Each line max 100 characters (unless containing URL).
  - No Chinese characters allowed.
- **Footer (Tags)**:
  - Must include `Signed-off-by: Name <email>`.
  - `Signed-off-by` must be the last line.
  - Allowed tags: `Signed-off-by`, `Closes`, `Fixes`,
    `Co-developed-by`, `Link`, `Assisted-by`.
  - Tags must start with capital letter, one space after colon.

### 2. Mandatory Requirements

- **All commits must be signed**: Use `git commit -s` (or `-m` +
  manually adding `Signed-off-by`). Ensure `Signed-off-by` line is
  last.
- **Remote repositories**:
  - `origin`: Personal fork (for pushing code).
  - `upstream`: Main project repo (for submitting Pull Requests).

## Execution Steps

### Status Determination

If user explicitly requests **local commit only** (e.g., "commit to
local", "only commit no push"), execute **only Phase 1, 2, and local
commit part of Phase 3**. Skip push to remote, PR link, and PR
description generation.

### Phase 1: Check and Summarize

```bash
cd "$(git rev-parse --show-toplevel)"

git status

git diff

git log --oneline -5
```

1. Run `git status` in the repo root directory.
2. Summarize pending changes to user.

### Phase 2: Compose Commit Message

1. Help user draft commit message (Title, Body, Footer) following
   specifications above.
2. **Validate**: Check title length, format, blank lines, and Chinese
   characters.
3. **Confirm staging scope**: Show the user which files will be
   committed, explicitly noting any excluded files.

### Phase 3: Execute Commit and Push

**Important**: Only commit files related to the current task.

1. Stage relevant files: `git add <specific-paths>` (NOT `git add .`).
2. Verify staging area: `git diff --cached --stat`.
3. Execute commit (use `-s` to auto-append `Signed-off-by`, do NOT
   manually add it):
   ```bash
   git commit -s -m "<area>: <subject>" -m "<body>"
   ```
4. If NOT "local commit only":
   - Execute `git push origin <branch>` (use `--force-with-lease` for
     amend push).
   - Get remote info: `git remote get-url origin`.
   - Check for existing PR: If the branch already has an open PR, the
     PR description needs updating. Analyze all commits in the PR and
     regenerate a complete PR description (Chinese), then update.
   - If no existing PR: Generate AtomGit PR link:
     `https://atomgit.com/<username>/oebuild/merge_requests/new?source_branch=<current-branch>`
     and compose PR description from commit message body.

## PR Description Format

PR descriptions should use **Chinese** by default, including:

```
### 背景
<why this PR is needed>

### 主要变更
<what was changed>

### 提交列表
<commit list>
```

## Common Commands Reference

| Operation | Command |
| --- | --- |
| Push to personal fork | `git push origin <branch>` |
| Force push (amend) | `git push origin <branch> --force-with-lease` |
| Signed commit | `git commit -s` |
| Undo last commit (keep changes) | `git reset --soft HEAD~1` |
| Check commit message | `git log --format="%B" -1` |

## Known Git User Information

Repository git config:
- Username: `alichinese_admin`
- Email: `lixinyu44@huawei.com`

Signed-off-by format:
```
Signed-off-by: alichinese_admin <lixinyu44@huawei.com>
```

## When to Use

- User asks to commit code
- User asks to push commits
- User asks to check commit message format
- User asks to create PR description
- User asks to fix gitlint errors

## When Not to Use

- Reading file content (use Read tool)
- Searching code (use Grep/Glob tool)
- Building oebuild (use `python3 -m build --wheel --no-isolation`)
