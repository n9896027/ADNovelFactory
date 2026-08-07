# ADNovelFactory / AD小说工厂

[![CI](https://github.com/n9896027/ADNovelFactory/actions/workflows/ci.yml/badge.svg)](https://github.com/n9896027/ADNovelFactory/actions/workflows/ci.yml)
[![CodeQL](https://github.com/n9896027/ADNovelFactory/actions/workflows/codeql.yml/badge.svg)](https://github.com/n9896027/ADNovelFactory/actions/workflows/codeql.yml)
[![License: Apache-2.0](https://img.shields.io/badge/License-Apache--2.0-blue.svg)](LICENSE)

![ADNovelFactory icon](Resources/AppIcon.png)

ADNovelFactory 是一个原生 macOS 长篇小说生产工作台。它把公开榜单选题调研、项目规格、世界圣经、人物卡、大纲、结构关卡、场景节拍、章节草稿、扩容、质量审查、润色、事实一致性和逐章 TXT 导出组织成可恢复的分层流水线。

> 当前状态：`0.1 alpha`。项目已经过 267 章长流程验证，但仍建议先用短篇副本测试自己的模型、提示词和成本策略。不要把界面显示的“完成”单独当作出版级验收结论。

![S0 project specification screen with an empty sanitized project](docs/images/adnovelfactory-s0.jpg)

[Issues](https://github.com/n9896027/ADNovelFactory/issues) · [Security](https://github.com/n9896027/ADNovelFactory/security) · [Roadmap](ROADMAP.md) · [Releases](https://github.com/n9896027/ADNovelFactory/releases)

## 主要能力

- S-1 七猫公开榜单矩阵（单榜/频道 8 榜/全站 16 榜）、跨榜统计和原创选题候选
- S0 项目规格与章节数量设计
- L0 世界圣经、L0.5/L0.6 分层人物账本
- L2 大纲、哈希绑定的结构审查 Gate、L2.7 场景节拍
- 可恢复的 L3/L4/L5/L6 批量任务与失败章重试
- `truth.json`、世界状态、伏笔账本和跨章一致性审查
- 最终抽检返修队列和带 SHA-256 manifest 的逐章 TXT 导出
- NorthDipper 多 Key 通道与本地 MLX 模型
- macOS Keychain 密钥保存，不把 API Key 写入项目配置

## 系统要求

- macOS 14 或更高版本
- Swift 5.9 或更高版本
- Python 3.9 或更高版本
- 可选：用于本地推理的 Apple Silicon、`uv` 与 `mlx-lm`
- CI 分别在 GitHub arm64 `macos-14` 和 Intel `macos-15-intel` 环境构建；本地脚本产生当前机器架构的 App，不自动生成 Universal 2

## 下载状态

当前只提供**源码**，没有正式签名、公证或面向普通用户发布的二进制。`./build.sh` 生成的默认 App 是 ad-hoc 本地构建，不能冒充 Developer ID 发行版。正式发布条件见 [发布流程](docs/RELEASING.md)。

## 构建运行

```bash
git clone https://github.com/n9896027/ADNovelFactory.git
cd ADNovelFactory

swift build -c debug
./build.sh debug
open ADNovelFactory.app
```

`build.sh` 默认使用 ad-hoc 签名，不会创建证书或修改系统信任。正式签名可通过已有身份显式指定：

```bash
ADNOVELFACTORY_SIGN_MODE=stable \
NOVELFACTORY_CODESIGN_ID="Developer ID Application: Example" \
./build.sh release
```

应用数据位于 `~/ADNovelFactory`，不保存在源码仓库中。

## 模型配置

### NorthDipper

在应用的“设置”页填写每个 Key 对应的模型清单，并点击“存入 Keychain”。不同 Key 使用独立的 Keychain Service。NorthDipper 是可选的第三方中转服务，本项目与其不存在隶属或背书关系，使用前请自行核对价格、隐私政策和服务条款。

### 本地 MLX

```bash
uv venv ~/.mlx-env --python 3.12
source ~/.mlx-env/bin/activate
uv pip install mlx mlx-lm

MLX_MODEL=/absolute/path/to/model scripts/mlx_server.sh start
scripts/mlx_server.sh status
```

也可以运行 `scripts/mlx_server.sh start /absolute/path/to/model`。应用默认连接 `http://127.0.0.1:8080/v1`。

## 本地验证

这些检查不调用付费模型：

```bash
python3 scripts/check_repository.py
python3 -m py_compile engine/novel_engine.py engine/roster.py engine/truth.py engine/story_state.py
python3 tests/run_local_regression.py
tests/run_swift_smoke_tests.sh
swift build -c debug
bash -n build.sh scripts/mlx_server.sh
```

## 数据与隐私

- 使用远程 Provider 时，故事种子、设定、大纲或章节正文会发送到你配置的服务端。
- 用户主动扫描选题榜单时，应用只请求固定的七猫公开榜单页；全站模式最多读取 16 个榜单页并限速，不抓取或保存简介、章节和原始 HTML。
- 使用本地 MLX 时，模型请求默认只访问 `127.0.0.1`。
- API Key 存在 macOS Keychain；也可通过运行时环境变量提供，但不要写进仓库。
- 项目目录会保存正文、审查报告、任务事件和成本估算。分享项目目录前请自行检查内容。

详见 [隐私说明](PRIVACY.md)、[权限与安全边界](docs/PERMISSIONS.md) 和 [Provider 配置](docs/PROVIDERS.md)。

## 不做什么

- 不运营云端小说存储、账号系统或项目遥测服务。
- 不捆绑模型权重、第三方 CLI、Provider 凭据或收费账号。
- 不保证模型输出达到出版质量，也不以自动评分代替人工编辑。
- 不把未签名、未公证的 App Bundle 称为正式 macOS 下载。

## 文档

- [完整使用指南](USER_GUIDE.md)
- [架构说明](docs/ARCHITECTURE.md)
- [威胁模型](docs/THREAT_MODEL.md)
- [项目文件格式](docs/PROJECT_FORMAT.md)
- [权限与安全边界](docs/PERMISSIONS.md)
- [故障排查](docs/TROUBLESHOOTING.md)
- [发布流程](docs/RELEASING.md)
- [第三方说明](THIRD_PARTY_NOTICES.md)
- [路线图](ROADMAP.md)
- [贡献指南](CONTRIBUTING.md)
- [支持范围](SUPPORT.md)
- [安全策略](SECURITY.md)

## 已知限制

- 当前 UI 和状态读取仍以文件系统为主，超长项目的日志与章节列表还有性能优化空间。
- 当前正式生产 Provider 范围为 NorthDipper OpenAI-compatible 通道和本地 MLX。
- 模型成本是估算值，不能替代 Provider 账单。
- GitHub 源码构建默认为未公证的 ad-hoc App；首次打开可能需要在系统设置中确认。
- 文件型任务日志和三个大型核心模块仍有待拆分，详见 [Roadmap](ROADMAP.md)。

## License

Apache License 2.0。详见 [LICENSE](LICENSE)。
