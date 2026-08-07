# AD小说工厂 使用指南

更新时间：2026-08-03

## 当前版本口径

- 应用名：AD小说工厂 / ADNovelFactory
- 本地数据目录：`~/ADNovelFactory`
- 项目目录：`~/ADNovelFactory/projects`
- 配置文件：`~/ADNovelFactory/engine_config.json`
- 当前支持的生产 provider：NorthDipper 多 Key 通道、本机 MLX
- 本地回归 provider：`regression::local-regression` 仅用于开发测试，不代表文学质量

## 启动与重启

在仓库根目录运行：

```bash
cd ADNovelFactory
./build.sh debug
open ADNovelFactory.app
```

`build.sh` 会同步更新根目录 `ADNovelFactory.app` 和 `build/ADNovelFactory.app`，避免系统打开旧包。

## API 配置

进入“设置”页：

1. 在“API总配置”里确认 NorthDipper 通道。
2. 每把 key 使用独立的 Keychain Service，例如：
   - `NovelFactoryNorthDipperAPIKey`
   - `NovelFactoryNorthDipperAPIKey_2`
   - `NovelFactoryNorthDipperAPIKey_3`
3. 在对应通道的“模型清单”填入该 key 支持的模型名。
4. 点击“存入 Keychain”保存 key。
5. 点击“检测全部API”确认可用通道。
6. 在“角色Agent”页设置每个角色使用的 `来源::模型`。

API Key 只写入 macOS Keychain，不应写进仓库或日志。

## 标准流程

### S-1 选题调研（可选）

进入“选题”页选择扫描范围：`单榜`用于快速查看一个榜单；`频道全榜`覆盖所选男/女频的 8 个有效榜单组合；`全站全榜`覆盖两个频道共 16 个榜单组合。每榜读取 5-20 本，全站最多形成 320 条观察。应用按书籍去重并记录跨榜出现次数，在本地计算题材分布、字数中位数、更新活跃度和标题信号。

多榜扫描会限速请求并逐项记录成功/失败；完成率低于 75% 时不会覆盖上一份有效快照。收藏榜和更新榜只有日榜，因此全榜模式不会请求不存在的月榜。应用只保存书名、分类、字数、热度、更新时间及榜单位置等公开元数据。

扫描后可让“选题分析师”生成 3 个原创候选。完整样本先做本地统计，模型只接收统计摘要与最多 120 本代表样本，避免大范围扫描无界放大上下文。候选采用类型白名单与全样本源标题相似度校验；点击“采用到 S0”只会填充可编辑规格，不会自动保存或开始生成。榜单快照不代表真实需求、签约、流量或收益。

### S0 项目规格

填写小说标题、故事种子、频道、主类型、题材标签、全书字数、单章 L4 字数范围、章节数策略。

S0 会影响：

- L0 圣经的类型/篇幅约束
- L2 章节地图数量
- L2.7 场景节拍
- L3 草稿厚度
- L4/L5/L6 字数硬闸
- Gate 的规格指纹

### L0 圣经

点击“生成圣经 (L0)”，生成 `L0_bible.md`。

### L0.5 人物卡

点击“人物卡”，生成基础角色卡 `L0_characters.md`。

L3 落成后可继续维护 L0.6 运行人物账本，供 L4/L5/L6 参照。

### L2 大纲

点击“生成大纲”，生成 `L2_outline.md`。

结构打回后，大纲页会进入改写/重审流程。保存改版后必须重跑结构关卡。

### Gate 结构关卡

点击“结构关卡”。通过后才允许进入 L3/L4；打回会写入 `gate.json` 并阻断下游。

可选路径：

- 按审查意见改大纲并重审。
- 人工放行当前大纲，写入 override gate。

### L2.7 场景节拍

结构通过后点击“场景节拍”，生成 `L2_7_beats.md`。它是 L3/L4 的章节级拍点合同。

### 章节队列

进入“章节”页，从大纲初始化章节队列，生成 `chapters.json`。

### L3 草稿

批量生成草稿，产物为 `L3_chN.md`。

### 事实 / 一致性

进入“事实”页：

- “初始化状态”：从 S0/L0/L2 初始化 `world.json` 和 `foreshadowing.json`。
- “重建事实档案”：从已有章节重建 `truth.json`。
- “运行一致性闸”：生成 `consistency_audit.md`。

如果已有 L3 但 truth/world/foreshadowing 为空，界面会提示先补状态档案。

### L4 扩容

批量扩容 L3，生成 `L4_chN.md` 或候选稿。L4 会受 S0 字数下限硬约束。

### L5 质量闸

批量质检 L4：

- 通过：固化为 `L5_chN.md` 并写 `L5_chN_review.md`。
- 返工：进入候选返工队列。

返工候选默认不会覆盖正式稿，需人工接受候选。

### L6 润色

L5 全部通过后批量生成 L6 候选，接受后写入 `L6_chN.md`。

### L6 最终抽检

所有章节完成 L6 后运行最终抽检。若返修，会生成终检返修队列；批量返修后重建 truth 并复跑最终抽检。

### 导出成品

所有正式 `L6_chN.md` 存在后，点击导出成品 TXT。

导出位置：

```text
~/ADNovelFactory/projects/<项目名>/finished/finished_<时间戳>/
```

目录内包含：

- 每章一个 `.txt`
- `manifest.json`
- `导出说明.txt`

## 已有项目不显示怎么办

当前版本会自动合并：

- `~/ADNovelFactory/projects_index.json`
- 旧版 `~/NovelFactory/projects_index.json`
- `~/ADNovelFactory/projects` 下真实存在的项目目录

若仍未显示，先确认项目目录里至少有 `project_spec.json`、`L0_bible.md` 或 `L2_outline.md` 之一。

## 常见阻断

### 结构打回

说明 Gate 正常工作。必须改大纲重审或人工放行。

### 缺 L2.7

结构通过后还没生成场景节拍。先点“场景节拍”。

### truth/world/foreshadowing 为空

进入“事实”页，先初始化状态；已有 L3 后再重建事实档案。

### L4/L5/L6 字数不达标

这是 S0 字数硬闸。需要重新扩容或返工，不应人工绕过。

## 本地验证

不花 API 的基础验证：

```bash
cd ADNovelFactory
python3 tests/run_local_regression.py
swift build
python3 -m py_compile engine/novel_engine.py engine/roster.py engine/truth.py engine/story_state.py
```
