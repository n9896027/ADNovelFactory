# Runtime Walkthrough / 实机演示

[English README](../README.md) | [中文 README](../README.zh-CN.md)

This is a reproducible local walkthrough, not a benchmark or a guarantee of creative quality. It shows what a contributor can inspect before asking a paid model to write a long project.

以下是可复现的本地操作说明，不是性能跑分，也不保证创作质量。它展示的是：在让付费模型承担长篇生成前，贡献者可以检查什么。

## Captured Desktop State

![ADNovelFactory running the bounded S-1 topic-research workflow](images/runtime-topic-research.jpg)

The screenshot was captured locally on 2026-08-08 from a sanitized test project. It contains no API key and no manuscript body. The visible snapshot completed all 8 male-channel sources, recorded 160 observations, deduplicated them to 102 titles, and exposed the action to generate three validated original candidates.

图片于 2026-08-08 在脱敏测试项目的本地 App 中截取，不含 API Key 和正文。可见快照完成了男频 8 个来源的扫描，记录 160 条观察并去重为 102 本作品，随后可生成 3 个经过校验的原创候选。

These are properties of that one recorded run. Public ranking metadata is neither a demand forecast nor a revenue, signing, or quality claim.

这些数字只描述这一次记录的运行，不是市场需求、收入、签约或质量结论。

## Reproduce the UI Flow

1. Build and open the app using the [Quick Start](../README.md#quick-start).
2. Create a small project, or select an existing non-sensitive test project.
3. Open **S-1 Research / 选题**.
4. Select **Channel matrix / 频道全榜**, choose a channel, and set a bounded per-source count.
5. Click **Scan rankings / 扫描榜单**. The collector uses allowlisted public ranking routes and reports source coverage.
6. Review statistics and source coverage. A run below 75% source coverage cannot overwrite the last valid snapshot.
7. Configure a NorthDipper route or local MLX, then click **Generate original candidates / 生成原创候选**.
8. Review the three candidates and manually choose **Adopt into S0 / 采用到 S0**. Adoption only populates the editable form; it does not save S0 or begin L0.

Do not test with an API key or manuscript you cannot afford to disclose to the selected provider. Do not treat a candidate as cleared for publication without your own editorial and rights review.

不要用无法接受披露给所选 Provider 的 API Key 或正文来测试。候选生成完成也不等于可以发布；仍需自行进行编辑与权利审查。

## Reproduce the Repository Checks

```bash
python3 scripts/check_repository.py
python3 -m py_compile engine/novel_engine.py engine/roster.py engine/truth.py engine/story_state.py
python3 tests/run_local_regression.py
tests/run_swift_smoke_tests.sh
swift build -c debug
./build.sh debug
```

The regression suite uses deterministic local fixtures and does not make paid model calls. The GitHub workflow repeats the relevant build and regression work on Apple Silicon and Intel macOS, alongside CodeQL and dependency review.

回归测试使用确定性的本地样本，不调用付费模型。GitHub 工作流会在 Apple Silicon 与 Intel macOS 上重复关键构建和回归检查，并运行 CodeQL 与依赖审查。

## What the Demo Does Not Prove

- It does not prove that a ranking snapshot predicts sales, traffic, contracts, or reader demand.
- It does not prove that a configured provider will be available, fast, private, or inexpensive.
- It does not prove that generated material is original enough for publication or free of rights risk.
- It does not replace human review of outline gates, quality reports, fact conflicts, or exported text.

- 它不证明榜单快照可以预测销量、流量、签约或读者需求。
- 它不证明 Provider 一定可用、快速、私密或便宜。
- 它不证明生成内容可以直接出版，或不存在权利风险。
- 它不能替代对大纲 Gate、质检报告、事实冲突和导出文本的人工审阅。
