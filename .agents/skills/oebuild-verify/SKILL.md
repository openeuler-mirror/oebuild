---
name: oebuild-verify
description: "oebuild 全量功能验证。当用户需要验证 oebuild 的修改是否影响其他功能、'跑一下测试'、'验证功能'、'跑全量测试'、'verify oebuild'、'test oebuild'、'run verification'、'检查修改是否破坏其他功能'、'跑回归测试'、'regression test' 时触发。该 skill 按照依赖关系从底层到上层依次验证 oebuild 所有插件的核心功能，确保修改不会引入回归。"
---

# oebuild 全量功能验证

在修改 oebuild 代码后，按照依赖关系从底层到上层依次验证所有插件的核心功能，
确保修改不会引入回归。

## 原则

- **所有验证均在 `/tmp` 目录下进行**，验证完成后删除临时目录
- 验证目录统一为 `/tmp/oebuild-verify`

## 前置条件

- oebuild 已通过 `pip install --user -e . --no-build-isolation` 安装
- Docker 服务正在运行
- 网络可访问 AtomGit 和 Docker 镜像仓库

## 验证流程

验证分为 4 个层级，必须按顺序执行。每个层级内的测试项可并行执行。

### Tier 0: 基础环境检查

| # | 测试项 | 验证命令 | 预期结果 | 涉及插件 |
|---|--------|----------|----------|----------|
| 0.1 | oebuild 可执行 | `oebuild --version` | 输出版本号，无报错 | - |
| 0.2 | oebuild help | `oebuild -h` | 列出所有子命令，无报错 | - |
| 0.3 | Docker 服务可用 | `docker info \| head -5` | 输出 Docker 版本信息 | - |

### Tier 1: 无依赖插件（独立功能）

| # | 测试项 | 验证命令 | 预期结果 | 涉及插件 |
|---|--------|----------|----------|----------|
| 1.1 | init 创建工作空间 | `oebuild init /tmp/oebuild-verify/init-test && ls /tmp/oebuild-verify/init-test/.oebuild/ && rm -rf /tmp/oebuild-verify/init-test` | 创建 `.oebuild/` 和 `src/` 目录 | init |
| 1.2 | mplugin 列表 | `oebuild mplugin list` | 输出插件列表，无报错 | mplugin |
| 1.3 | clear help | `oebuild clear -h` | 输出帮助信息 | clear |
| 1.4 | menv 列表 | `oebuild menv list` | 输出环境列表（可为空），无报错 | menv |

### Tier 2: 依赖源码/Docker 的插件

| # | 测试项 | 验证命令 | 预期结果 | 涉及插件 |
|---|--------|----------|----------|----------|
| 2.1 | generate 列表 | `oebuild generate --list` | 列出可用平台和特性 | generate |
| 2.2 | init + generate 创建配置 | `oebuild init /tmp/oebuild-verify/gen-test && cd /tmp/oebuild-verify/gen-test && oebuild generate -p qemu-aarch64 -f mcs && cat compile.yaml && rm -rf /tmp/oebuild-verify/gen-test` | 生成 compile.yaml，包含 docker_param 和 layers | init, generate |
| 2.3 | update yocto | `cd /tmp/oebuild-verify/gen-test && oebuild update yocto` | 拉取/更新 yocto-meta-openeuler 成功 | update |
| 2.4 | update docker | `cd /tmp/oebuild-verify/gen-test && oebuild update docker` | 拉取/更新 Docker 镜像成功 | update |
| 2.5 | samples 列表 | `cd /tmp/oebuild-verify/gen-test && oebuild samples list` | 列出可用 sample 配置 | samples |
| 2.6 | manifest 创建 | `cd /tmp/oebuild-verify/gen-test && oebuild manifest create -f /tmp/oebuild-verify/test-manifest.yaml && cat /tmp/oebuild-verify/test-manifest.yaml \| head -10` | 生成 manifest 文件 | manifest |
| 2.7 | manifest 下载 | `cd /tmp/oebuild-verify/gen-test && oebuild manifest download yocto-poky` | 下载/更新指定仓库成功 | manifest |

### Tier 3: 依赖构建环境的插件（核心功能）

| # | 测试项 | 验证命令 | 预期结果 | 涉及插件 |
|---|--------|----------|----------|----------|
| 3.1 | bitbake 启动 | `cd /tmp/oebuild-verify/build && oebuild bitbake` | 容器启动，进入交互式 shell | bitbake |
| 3.2 | bitbake 构建轻量任务 | `cd /tmp/oebuild-verify/build && oebuild bitbake zlib` | 构建 zlib 成功（无报错退出） | bitbake |
| 3.3 | bitbake-getvar | `cd /tmp/oebuild-verify/build && oebuild bitbake-getvar MACHINE` | 输出 MACHINE 变量值 | bitbake-getvar |
| 3.4 | oe-pkgdata-util | `cd /tmp/oebuild-verify/build && oebuild oe-pkgdata-util lookup-pkg zlib` | 输出包名映射信息 | oe-pkgdata-util |
| 3.5 | docker-save 帮助 | `oebuild docker-save -h` | 输出帮助信息 | docker-save |

### Tier 3.5: 依赖完整镜像的插件（需先构建 openeuler-image，再启动 QEMU）

**前置条件**：必须按顺序完成以下步骤，每一步依赖上一步的产物或运行状态：
1. `oebuild bitbake openeuler-image` → 构建完整镜像（耗时 1-3 小时）
2. `oebuild runqemu` → 启动镜像，获得运行时 OS（deploy-target/undeploy-target 的必要前提）
3. 设置虚拟机密码 → 使 deploy-target/undeploy-target 可通过 SSH 连接
4. deploy-target / undeploy-target → 在运行时 OS 上部署/回收包

| # | 测试项 | 验证命令 | 预期结果 | 涉及插件 |
|---|--------|----------|----------|----------|
| 3.5.1 | 构建完整镜像（前置） | `cd /tmp/oebuild-verify/build && oebuild bitbake openeuler-image` | 构建成功，生成 rootfs 和 kernel | bitbake |
| 3.5.2 | runqemu 启动（依赖 3.5.1） | `cd /tmp/oebuild-verify/build && oebuild runqemu` | QEMU 启动成功，进入虚拟机 | runqemu |
| 3.5.3 | 设置虚拟机密码（依赖 3.5.2） | 在 QEMU 虚拟机内执行 `echo 'root:openEuler@123' \| chpasswd` | 密码设置成功 | - |
| 3.5.4 | deploy-target 部署（依赖 3.5.2+3.5.3） | `cd /tmp/oebuild-verify/build && oebuild deploy-target busybox root@192.168.7.2` | 部署 busybox 到目标机成功，输入密码 `openEuler@123` | deploy-target |
| 3.5.5 | undeploy-target 回收（依赖 3.5.2+3.5.3） | `cd /tmp/oebuild-verify/build && oebuild undeploy-target busybox root@192.168.7.2` | 回收 busybox 成功，输入密码 `openEuler@123` | undeploy-target |

> **注意**：
> - deploy-target 和 undeploy-target 操作的是运行时 OS，必须先通过 runqemu 启动镜像并获得可 SSH 访问的虚拟机，否则无法执行。
> - openeuler-image 镜像默认 IP 为 `192.168.7.2`，deploy-target 使用该地址连接。
> - 虚拟机默认无密码，需先在 QEMU 内执行 `echo 'root:openEuler@123' | chpasswd` 设置密码。
> - deploy-target 和 undeploy-target 执行时会提示输入密码，统一使用 `openEuler@123`。
> - 测试部署包使用 busybox。

### Tier 4: 高级功能（可选，需特定环境）

| # | 测试项 | 验证命令 | 预期结果 | 涉及插件 |
|---|--------|----------|----------|----------|
| 4.1 | generate --nativesdk | `oebuild generate --nativesdk` | 生成 nativesdk 配置 | generate |
| 4.2 | generate --gcc | `oebuild generate --gcc` | 生成 GCC 工具链配置 | generate |
| 4.3 | toolchain 帮助 | `oebuild toolchain -h` | 输出帮助信息 | toolchain |
| 4.4 | mugentest 帮助 | `oebuild mugentest -h` | 输出帮助信息 | mugentest |

## 执行方式

### 初始化验证环境

```bash
mkdir -p /tmp/oebuild-verify
```

### 快速验证（推荐）

仅执行 Tier 0 + Tier 1 + Tier 2，验证无依赖和轻量依赖插件：

```bash
# Tier 0
oebuild --version && echo "0.1 PASS"
oebuild -h > /dev/null && echo "0.2 PASS"
docker info > /dev/null 2>&1 && echo "0.3 PASS"

# Tier 1
oebuild init /tmp/oebuild-verify/init-test && ls /tmp/oebuild-verify/init-test/.oebuild/ && rm -rf /tmp/oebuild-verify/init-test && echo "1.1 PASS"
oebuild mplugin list && echo "1.2 PASS"
oebuild clear -h > /dev/null && echo "1.3 PASS"
oebuild menv list && echo "1.4 PASS"

# Tier 2
oebuild generate --list && echo "2.1 PASS"
oebuild init /tmp/oebuild-verify/gen-test && cd /tmp/oebuild-verify/gen-test && oebuild generate -p qemu-aarch64 -f mcs && echo "2.2 PASS"
oebuild update yocto && echo "2.3 PASS"
oebuild samples list && echo "2.5 PASS"
```

### 全量验证

执行所有 Tier，包括需要构建环境的 Tier 3 和 Tier 3.5：

```bash
# 在快速验证基础上，继续执行 Tier 3
cd /tmp/oebuild-verify/build
oebuild bitbake zlib && echo "3.2 PASS"
oebuild bitbake-getvar MACHINE && echo "3.3 PASS"
oebuild oe-pkgdata-util lookup-pkg zlib && echo "3.4 PASS"

# Tier 3.5: 需要先构建完整镜像（耗时 1-3 小时）
oebuild bitbake openeuler-image && echo "3.5.1 PASS"
oebuild runqemu && echo "3.5.2 PASS"
# 在 QEMU 虚拟机内设置密码（虚拟机 IP: 192.168.7.2）
# 在 QEMU shell 中执行: echo 'root:openEuler@123' | chpasswd
oebuild deploy-target busybox root@192.168.7.2 && echo "3.5.4 PASS"
oebuild undeploy-target busybox root@192.168.7.2 && echo "3.5.5 PASS"
```

### 清理验证环境

```bash
rm -rf /tmp/oebuild-verify
```

### 针对性验证

当修改涉及特定插件时，仅验证该插件及其下游依赖：

| 修改的模块 | 必须验证的测试项 |
|-----------|----------------|
| `util.py` / `const.py` | Tier 0 + Tier 1 全部 + Tier 2.1 + Tier 3.1-3.4 |
| `docker_proxy.py` | Tier 0.3 + Tier 2.3-2.4 + Tier 3.1-3.2 |
| `parse_param.py` / `parse_env.py` | Tier 2.1 + Tier 3.1-3.4 |
| `bashrc.py` | Tier 3.1-3.2 |
| `local_conf.py` | Tier 2.1 + Tier 3.1-3.2 |
| `in_container.py` | Tier 3.1-3.4 |
| `in_host.py` | Tier 3.1（需 host 模式配置） |
| `com_target.py` | Tier 3.5.1 + Tier 3.5.3-3.5.4（需完整镜像） |
| `deploy/` | Tier 3.5.1 + Tier 3.5.3-3.5.4（需完整镜像） |
| `run_qemu/` | Tier 3.5.1 + Tier 3.5.2（需完整镜像） |
| `generate/` | Tier 2.1-2.2 |
| `feature_resolver.py` | Tier 2.1-2.2 |
| `workflows/` | 仅检查语法，不执行 |

## 结果判定

- **PASS**: 命令正常退出（exit code 0），输出符合预期
- **FAIL**: 命令报错退出，或输出不符合预期
- **SKIP**: 前置条件不满足（如无构建目录、无 Docker 镜像等），标记为跳过并说明原因

## 注意事项

1. 所有验证在 `/tmp/oebuild-verify` 目录下进行，验证完成后 `rm -rf /tmp/oebuild-verify` 清理
2. Tier 3 的测试项会启动 Docker 容器，执行后需清理：`oebuild clear docker`
3. bitbake 构建轻量任务（3.2）需要较长时间，建议设置超时（如 10 分钟）
4. bitbake 构建完整镜像（3.5.1）耗时 1-3 小时，建议仅在需要验证 runqemu / deploy-target 时执行
5. runqemu（3.5.2）需要 QEMU 和 tap 网卡配置，可能需要 sudo 权限
6. deploy-target（3.5.4）和 undeploy-target（3.5.5）需要可 SSH 访问的目标机器；使用 QEMU 虚拟机时需先启动 QEMU 并确保 SSH 可达

## 当不适合使用

- 用户只是想了解 oebuild 功能（使用 intro skill）
- 用户要提交代码（使用 oebuild-git-flow skill）
- 用户要创建 PR（使用 atomgit-pr skill）
