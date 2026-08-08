# AD小说工厂 / ADNovelFactory

[English](README.md) | [简体中文](README.zh-CN.md)

[![CI](https://github.com/n9896027/ADNovelFactory/actions/workflows/ci.yml/badge.svg)](https://github.com/n9896027/ADNovelFactory/actions/workflows/ci.yml)
[![CodeQL](https://github.com/n9896027/ADNovelFactory/actions/workflows/codeql.yml/badge.svg)](https://github.com/n9896027/ADNovelFactory/actions/workflows/codeql.yml)
[![License: Apache-2.0](https://img.shields.io/badge/License-Apache--2.0-blue.svg)](LICENSE)

ADNovelFactory 是一个原生 macOS 长篇小说生产工作台。它将选题调研、故事规划、章节生产、质量闸、跨章事实与逐章 TXT 导出放进同一个可恢复、可审计的本地项目目录。

> **当前为 0.1 alpha，仅提供源码。** 它面向有一定技术基础的 macOS 用户，不是云端写作服务、无人值守出版工具，也不保证生成文本达到出版标准。请先用短篇副本验证自己的模型、提示词、成本策略和编辑标准。

![ADNovelFactory 图标](Resources/AppIcon.png)

## 实际运行演示

下面是 2026-08-08 在本地桌面 App 中捕捉的真实运行界面。图片不含 API Key 和正文：它展示了一个男频 8 源公开榜单快照、160 条榜单观察、102 本去重作品、本地趋势统计，以及生成 3 个原创选题候选的入口。

![真实运行中的 S-1 选题调研界面，展示 8 源频道扫描、本地统计和候选生成入口](docs/images/runtime-topic-research.jpg)

榜单快照只记录公开元数据，**不能**证明市场需求、签约概率、流量、收益或模型产出质量。候选生成需要用户自行配置模型；该截图不暗示特定 Provider、模型、速度或费用。完整操作见[可复现实机演示](docs/DEMO.md)。

## 它做什么

```text
S-1 选题调研 -> 人工采用 -> S0 项目规格 -> L0 圣经
-> L0.5/L0.6 人物账本 -> L2 大纲 -> 结构闸
-> L2.7 场景节拍 -> L3 草稿 -> L4 扩容 -> L5 返工/质检
-> L6 验收 -> 最终抽检 -> TXT 成品文件夹 + SHA-256 清单
```

- **S-1 选题调研：** 有边界的七猫公开榜单矩阵（1、8 或 16 页）、本地趋势统计与 3 个原创性校验候选。
- **S0 到 L2.7 规划：** 频道、题材、字数、章节数、圣经、角色账本、大纲、哈希绑定的结构 Gate 与场景节拍。
- **L3 到 L6 生产：** 可恢复的批量任务、只重试失败章节、L4 扩容、L5 质量返工、L6 验收与最终返修队列。
- **一致性控制：** `truth.json`、世界状态、伏笔账本与一致性审查都与正文一起落盘。
- **面向交付的导出：** 逐章 TXT、导出说明与 SHA-256 manifest；缺少正式 L6 文件时会拒绝宣称成品完成。
- **模型路由：** NorthDipper 的多 Key/模型 OpenAI-compatible 通道，或本地 MLX 服务；Key 存在 macOS Keychain，不写入项目 JSON。

候选经人工采用后，会填入仍可编辑的 S0 规格表单；其中的字数与章节数约束会被后续阶段消费。下图是脱敏样例，不是生成正文。

![脱敏的 S0 项目规格界面，展示频道、类型、标签与篇幅约束](docs/images/adnovelfactory-s0.jpg)

## 快速开始

### 1. 构建并启动

```bash
git clone https://github.com/n9896027/ADNovelFactory.git
cd ADNovelFactory

swift build -c debug
./build.sh debug
open ADNovelFactory.app
```

默认构建使用 ad-hoc 签名，不创建证书、不修改系统信任，也不等同于经过公证的 macOS 正式发行版。应用项目位于 `~/ADNovelFactory`，不在源码仓库内。

### 2. 选择模型通道

在应用“设置”页配置 NorthDipper 通道，并将每个 Key 单独存入 Keychain；或启动本地 MLX：

```bash
uv venv ~/.mlx-env --python 3.12
source ~/.mlx-env/bin/activate
uv pip install mlx mlx-lm

MLX_MODEL=/absolute/path/to/model scripts/mlx_server.sh start
scripts/mlx_server.sh status
```

MLX 默认连接 `http://127.0.0.1:8080/v1`。向远程服务发送未公开内容前，请先阅读 [Provider 配置](docs/PROVIDERS.md)。

### 3. 先跑一个小项目

1. 新建项目，在 S0 填好小体量规格并保存。
2. 可选进入 **S-1 选题**，扫描有限范围的榜单，生成候选后手动采用到可编辑的 S0 表单。
3. 依次运行 L0、人物、大纲、结构闸与节拍。阅读每一份审查报告后，再允许下游继续。
4. 先生成少量 L3 章节并人工检查，再继续 L4-L6 和导出。

应用不会自动发布作品、绕过你的 Provider 成本政策，或取代编辑验收。

## 可复现验证

下列仓库检查不调用付费模型：

```bash
python3 scripts/check_repository.py
python3 -m py_compile engine/novel_engine.py engine/roster.py engine/truth.py engine/story_state.py
python3 tests/run_local_regression.py
tests/run_swift_smoke_tests.sh
swift build -c debug
bash -n build.sh scripts/mlx_server.sh
```

最新公开分支还会经过 GitHub Actions 的 Apple Silicon/Intel macOS 构建、CodeQL 与依赖审查。本地或 CI 通过只说明仓库契约可用，不等同于模型质量或第三方账单结果。

## 数据与边界

- 使用远程 Provider 时，选定动作所需的故事种子、设定、大纲或章节正文可能会发送到该服务。
- S-1 仅请求固定的七猫公开榜单页，保存有限元数据，不抓取简介、章节正文或原始 HTML。
- API Key 通过 Security.framework 写入 macOS Keychain。提交环境变量、项目目录和截图前，请自行检查敏感内容。
- 应用以本地文件为主，不运营云端项目存储、账号系统、遥测或分析服务。

分享项目或启用远程模型前，请阅读[隐私说明](PRIVACY.md)、[权限与安全边界](docs/PERMISSIONS.md)与[威胁模型](docs/THREAT_MODEL.md)。

## 文档

- [可复现实机演示](docs/DEMO.md)
- [English README](README.md)
- [完整使用指南](USER_GUIDE.md)
- [架构说明](docs/ARCHITECTURE.md)
- [项目文件格式](docs/PROJECT_FORMAT.md)
- [故障排查](docs/TROUBLESHOOTING.md)
- [发布流程](docs/RELEASING.md)
- [路线图](ROADMAP.md)
- [贡献指南](CONTRIBUTING.md)
- [安全策略](SECURITY.md)

## 当前限制

- UI 与状态读取仍以文件系统为主，超长项目的章节列表和任务日志可能偏重。
- 当前生产通道只支持 NorthDipper OpenAI-compatible 路由与本地 MLX。
- 成本是估算值，最终以 Provider 账单为准。
- GitHub 只提供源码构建；当前没有 Developer ID 签名、公证的二进制下载。

## 许可证

[Apache License 2.0](LICENSE)。第三方与参考来源见 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)。
