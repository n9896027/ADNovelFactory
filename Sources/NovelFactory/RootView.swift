import SwiftUI

struct RootView: View {
    @StateObject private var model = AppModel()
    @State private var selectedTab = 0  // 10=选题 0=S0 1=圣经 2=人物 3=大纲 4=审查 5=事实 6=章节 7=设置 8=节拍 9=运行
    @State private var settingsSection = 0
    @State private var providerKeyDrafts: [String: String] = [:]

    var body: some View {
        NavigationSplitView {
            // 左：项目列表
            List(selection: Binding(
                get: { model.currentProject?.id },
                set: { id in
                    if let id, let entry = model.projects.first(where: { $0.id == id }) {
                        model.switchToProject(entry)
                    }
                }
            )) {
                Section {
                    Button {
                        model.newProject()
                    } label: {
                        Label("新建项目", systemImage: "plus.circle.fill")
                            .font(.body.weight(.medium))
                    }
                    .buttonStyle(.borderless)
                }

                Section("已有项目") {
                    ForEach(model.projects) { entry in
                        HStack {
                            VStack(alignment: .leading, spacing: 2) {
                                Text(entry.title)
                                    .font(.body)
                                Text(entry.progress.rawValue)
                                    .font(.caption2)
                                    .foregroundStyle(.secondary)
                            }
                            Spacer()
                        }
                        .tag(entry.id)
                        .contextMenu {
                            Button(role: .destructive) {
                                model.deleteProject(entry)
                            } label: {
                                Label("删除", systemImage: "trash")
                            }
                        }
                    }
                }
            }
            .toolbar {
                ToolbarItem {
                    Button {
                        model.newProject()
                    } label: {
                        Label("新建项目", systemImage: "plus")
                    }
                }
            }
            .navigationTitle("小说工厂")
            .frame(minWidth: 200)
        } detail: {
            // 右：主工作区（中栏控制 + 右栏内容）
            HSplitView {
            // 左栏：项目信息 + 种子输入 + 动作
            ScrollView {
            VStack(alignment: .leading, spacing: Theme.gap) {
                Text("小说工厂")
                    .font(.title2.weight(.bold))
                Text("S0 · 项目规格 + L0-L6 流水线")
                    .font(.caption).foregroundStyle(.secondary)

                Card(title: "项目", icon: "books.vertical") {
                    TextField("小说标题（可空）", text: $model.title)
                        .textFieldStyle(.roundedBorder)
                }

                Card(title: "故事种子", icon: "leaf") {
                    TextEditor(text: $model.seed)
                        .font(.body)
                        .frame(minHeight: 100)
                        .overlay(RoundedRectangle(cornerRadius: 6).stroke(Theme.hairline))
                }

                projectSpecControls(compact: true)

                HStack(spacing: 8) {
                    Button {
                        model.saveProjectSpec()
                    } label: {
                        Label("保存规格", systemImage: "tray.and.arrow.down")
                            .frame(maxWidth: .infinity)
                    }
                    .disabled(model.running)

                    if model.specHasUnsavedChanges {
                        Text("未保存")
                            .font(.caption2.weight(.semibold))
                            .foregroundStyle(.orange)
                    }
                }

                Button(action: model.generateBible) {
                    HStack {
                        if model.running { ProgressView().controlSize(.small) }
                        Text(model.running ? "生成中…" : "生成圣经 (L0)")
                            .frame(maxWidth: .infinity)
                    }
                }
                .buttonStyle(.borderedProminent)
                .controlSize(.large)
                .disabled(model.running)

                // M2 动作组
                HStack(spacing: 8) {
                    Button(action: model.generateCharacters) {
                        Text("人物卡")
                    }
                    .disabled(model.running || model.bibleText.isEmpty)
                    .controlSize(.regular)

                    Button(action: model.generateOutline) {
                        Text("生成大纲")
                    }
                    .disabled(model.running || model.bibleText.isEmpty || model.outlineRevisionMode)
                    .controlSize(.regular)

                    Button {
                        model.reviewStructure()
                        selectedTab = 4
                    } label: {
                        Text("结构关卡")
                    }
                    .disabled(model.running || model.outlineText.isEmpty || (model.outlineRevisionMode && model.outlineHasUnsavedChanges))
                    .controlSize(.regular)

                    Button {
                        model.generateBeats()
                        selectedTab = 8
                    } label: {
                        Text("场景节拍")
                    }
                    .disabled(model.running || !model.structureGateOpen)
                    .controlSize(.regular)
                }

                if model.chapterGateBlocked {
                    gateBlockControls
                }

                Card(title: "本次会话成本", icon: "yensign.circle") {
                    HStack {
                        Text(String(format: "￥%.4f", model.sessionCNY))
                            .font(.title3.monospacedDigit().weight(.semibold))
                        Spacer()
                        if let e = model.lastElapsed {
                            Text(String(format: "%.1fs", e)).font(.caption).foregroundStyle(.secondary)
                        }
                    }
                    if !model.lastModel.isEmpty {
                        Text(model.lastModel).font(.caption2).foregroundStyle(.secondary).lineLimit(1)
                    }
                }

                Spacer()
                Text(model.status)
                    .font(.caption).foregroundStyle(.secondary)
                    .fixedSize(horizontal: false, vertical: true)
            }
            .padding(Theme.pad)
            }
            .frame(minWidth: 300, idealWidth: 340, maxWidth: 420)

            // 右栏：tab 切换
            VStack(alignment: .leading, spacing: 8) {
                HStack {
                    Picker("", selection: $selectedTab) {
                        Text("选题").tag(10)
                        Text("S0 规格").tag(0)
                        Text("L0 圣经").tag(1)
                        Text("人物").tag(2)
                        Text("大纲").tag(3)
                        Text("节拍").tag(8)
                        Text("审查").tag(4)
                        Text("事实").tag(5)
                        Text("章节").tag(6)
                        Text("运行").tag(9)
                        Text("设置").tag(7)
                    }
                    .pickerStyle(.segmented)
                    .frame(maxWidth: 680)
                    Spacer()
                    if let dir = model.projectDir {
                        Button {
                            NSWorkspace.shared.open(URL(fileURLWithPath: dir))
                        } label: { Label("打开项目目录", systemImage: "folder") }
                        .controlSize(.small)
                    }
                }
                if model.schedulerRunState.batchAction == "batch_l3_draft",
                   !model.schedulerRunState.runID.isEmpty {
                    let completed = model.schedulerRunState.succeeded
                    let active = model.schedulerRunState.activeChapters ?? []
                    let parallel = model.schedulerRunState.parallelism ?? active.count
                    VStack(alignment: .leading, spacing: 5) {
                        HStack(spacing: 8) {
                            Label("L3 批量草稿", systemImage: "bolt.horizontal.circle.fill")
                                .font(.caption.weight(.semibold))
                            Text("全书 \(model.schedulerTotalChapterCount) 章")
                                .font(.caption.monospacedDigit())
                                .foregroundStyle(.secondary)
                            Spacer()
                            Text("成功 \(completed) · 失败 \(model.schedulerRunState.failed) · 进行中 \(model.schedulerRunState.running) · 待重试 \(model.schedulerRunState.pending) · 并发 \(parallel) 路")
                                .font(.caption.monospacedDigit())
                                .foregroundStyle(.secondary)
                        }
                        ProgressView(value: model.schedulerRunState.progressPercent ?? 0)
                        HStack(spacing: 8) {
                            if !active.isEmpty {
                                ProgressView()
                                    .controlSize(.small)
                                Text("生成中：第 " + active.map(String.init).joined(separator: "、") + " 章")
                                    .font(.caption2)
                            }
                            Text(model.schedulerHeartbeatText)
                                .font(.caption2)
                                .foregroundStyle(model.schedulerHeartbeatIsStale ? .orange : .secondary)
                                .lineLimit(2)
                        }
                    }
                    .padding(8)
                    .background(Theme.accent.opacity(0.08))
                    .overlay(RoundedRectangle(cornerRadius: 6).stroke(Theme.accent.opacity(0.3)))
                    .cornerRadius(6)
                }
                ScrollView {
                    Group {
                        if selectedTab == 10 {
                            topicResearchView
                        } else if selectedTab == 0 {
                            specDetailView
                        } else if selectedTab == 1 {
                            Text(model.bibleText.isEmpty ? "（还没有圣经）" : model.bibleText)
                        } else if selectedTab == 2 {
                            characterView
                        } else if selectedTab == 3 {
                            outlineView
                        } else if selectedTab == 8 {
                            beatsView
                        } else if selectedTab == 4 {
                            reviewDashboardView
                        } else if selectedTab == 5 {
                            truthDashboardView
                        } else if selectedTab == 6 {
                            chapterListView
                        } else if selectedTab == 9 {
                            runLedgerView
                        } else {
                            settingsView
                        }
                    }
                    .font(.body)
                    .foregroundStyle(currentTabIsEmpty ? .secondary : .primary)
                    .textSelection(.enabled)
                    .frame(maxWidth: .infinity, alignment: .leading)
                }
            }
            .padding(Theme.pad)
            .frame(minWidth: 360)
            }
            .frame(minWidth: 760)
        }
        .navigationSplitViewStyle(.balanced)
    }

    private var currentTabIsEmpty: Bool {
        switch selectedTab {
        case 10: return model.topicResearchSnapshot == nil && model.topicCandidates.isEmpty
        case 0: return false
        case 1: return model.bibleText.isEmpty
        case 2: return model.characterText.isEmpty
        case 3: return model.outlineText.isEmpty
        case 8: return !model.beatsFinalReady && !model.beatsPartial
        case 4: return model.structureReview.isEmpty && model.l5ReviewedChapters.isEmpty
        case 5: return model.truthArchive.facts.isEmpty && model.truthArchive.conflicts.isEmpty && model.consistencyAuditText.isEmpty
        case 7: return false
        default: return false
        }
    }

    private func editSpec(_ mutate: (inout ProjectSpec) -> Void) {
        var spec = model.projectSpec
        mutate(&spec)
        model.projectSpec = spec
        model.projectSpec = model.draftProjectSpec
    }

    @ViewBuilder
    var topicResearchView: some View {
        VStack(alignment: .leading, spacing: 14) {
            HStack(alignment: .firstTextBaseline) {
                VStack(alignment: .leading, spacing: 3) {
                    Text("S-1 选题调研")
                        .font(.title3.weight(.semibold))
                    Text("公开榜单元数据 · 本地统计 · 原创候选")
                        .font(.caption)
                        .foregroundStyle(.secondary)
                }
                Spacer()
                if let snapshot = model.topicResearchSnapshot {
                    Text(snapshot.fetchedAt)
                        .font(.caption2.monospacedDigit())
                        .foregroundStyle(.secondary)
                }
            }

            HStack(spacing: 10) {
                Picker("范围", selection: $model.topicResearchScope) {
                    Text("单榜").tag("single")
                    Text("频道全榜").tag("channel")
                    Text("全站全榜").tag("site")
                }
                .pickerStyle(.segmented)
                .frame(width: 250)

                Picker("频道", selection: $model.topicResearchChannel) {
                    Text("男频").tag("boy")
                    Text("女频").tag("girl")
                }
                .pickerStyle(.segmented)
                .frame(width: 150)
                .disabled(model.topicResearchScope == "site")

                Stepper("每榜 \(model.topicResearchLimit) 本", value: $model.topicResearchLimit, in: 5...20, step: 5)
                    .frame(width: 140)

                Text(model.topicResearchScope == "single" ? "1 个榜单" :
                     model.topicResearchScope == "channel" ? "8 个榜单，最多 160 条" : "16 个榜单，最多 320 条")
                    .font(.caption)
                    .foregroundStyle(.secondary)

                Spacer()
            }

            HStack(spacing: 10) {
                if model.topicResearchScope == "single" {
                    Picker("榜单", selection: $model.topicResearchRanking) {
                        Text("新书榜").tag("new")
                        Text("大热榜").tag("hot")
                        Text("完结榜").tag("over")
                        Text("收藏榜").tag("collect")
                        Text("更新榜").tag("update")
                    }
                    .frame(width: 220)

                    Picker("周期", selection: $model.topicResearchPeriod) {
                        Text("日榜").tag("date")
                        Text("月榜").tag("month")
                    }
                    .pickerStyle(.segmented)
                    .frame(width: 150)
                    .disabled(["collect", "update"].contains(model.topicResearchRanking))

                    if ["collect", "update"].contains(model.topicResearchRanking) {
                        Text("该榜单仅提供日榜")
                            .font(.caption)
                            .foregroundStyle(.secondary)
                    }
                }

                Spacer()

                Button {
                    model.scanTopicMarket()
                } label: {
                    if model.topicResearchRunning {
                        ProgressView().controlSize(.small)
                    } else {
                        Label("扫描榜单", systemImage: "chart.bar.doc.horizontal")
                    }
                }
                .buttonStyle(.borderedProminent)
                .disabled(model.running || model.topicResearchRunning || model.topicCandidatesRunning)

                Button {
                    model.scanTopicMarket(force: true)
                } label: {
                    Image(systemName: "arrow.clockwise")
                }
                .help("忽略 30 分钟缓存并刷新")
                .disabled(model.running || model.topicResearchRunning || model.topicCandidatesRunning)
            }
            .onChange(of: model.topicResearchRanking) { _, value in
                if ["collect", "update"].contains(value) {
                    model.topicResearchPeriod = "date"
                }
            }

            if let snapshot = model.topicResearchSnapshot {
                let stats = snapshot.stats
                HStack(spacing: 10) {
                    topicMetric("去重样本", "\(stats.sampleSize) 本", icon: "books.vertical")
                    topicMetric("榜单观察", "\(stats.observationCount) 条", icon: "list.number")
                    topicMetric("数据源", "\(stats.sourceCount) 个", icon: "square.stack.3d.up")
                    topicMetric("跨榜出现", String(format: "%.1f%%", stats.crossListShare * 100), icon: "arrow.triangle.merge")
                    topicMetric("字数中位", ProjectSpec.formatWords(stats.medianWordCount), icon: "textformat.123")
                }

                HStack(alignment: .top, spacing: 16) {
                    VStack(alignment: .leading, spacing: 8) {
                        Text("题材分布")
                            .font(.headline)
                        ForEach(Array(stats.genres.prefix(6))) { genre in
                            HStack(spacing: 8) {
                                Text(genre.name)
                                    .frame(width: 90, alignment: .leading)
                                    .lineLimit(1)
                                ProgressView(value: genre.share)
                                Text("\(genre.count)")
                                    .font(.caption.monospacedDigit())
                                    .foregroundStyle(.secondary)
                                    .frame(width: 28, alignment: .trailing)
                            }
                        }
                    }
                    .frame(maxWidth: .infinity, alignment: .leading)

                    VStack(alignment: .leading, spacing: 8) {
                        Text("标题信号")
                            .font(.headline)
                        ForEach(stats.titleSignals.sorted(by: { $0.value > $1.value }), id: \.key) { item in
                            HStack {
                                Text(item.key)
                                Spacer()
                                Text("\(item.value) 本")
                                    .font(.caption.monospacedDigit())
                                    .foregroundStyle(.secondary)
                            }
                        }
                    }
                    .frame(maxWidth: .infinity, alignment: .leading)
                }
                .padding(.vertical, 4)

                HStack {
                    Text("榜单样本")
                        .font(.headline)
                    Text("\(snapshot.scopeLabel ?? "单榜") · \(snapshot.channelLabel) · \(snapshot.rankingLabel) · \(snapshot.periodLabel)")
                        .font(.caption)
                        .foregroundStyle(.secondary)
                    Spacer()
                    Button {
                        model.generateTopicCandidates()
                    } label: {
                        if model.topicCandidatesRunning {
                            ProgressView().controlSize(.small)
                        } else {
                            Label("生成原创候选", systemImage: "sparkles")
                        }
                    }
                    .buttonStyle(.borderedProminent)
                    .disabled(model.running || model.topicResearchRunning || model.topicCandidatesRunning)
                }

                LazyVStack(spacing: 0) {
                    ForEach(snapshot.entries) { book in
                        HStack(spacing: 10) {
                            Text("\(book.bestRank ?? book.rank)")
                                .font(.caption.monospacedDigit().weight(.semibold))
                                .foregroundStyle((book.bestRank ?? book.rank) <= 3 ? Theme.accent : .secondary)
                                .frame(width: 26, alignment: .trailing)
                            Text("×\(book.appearanceCount ?? 1)")
                                .font(.caption2.monospacedDigit())
                                .foregroundStyle((book.appearanceCount ?? 1) > 1 ? Theme.accent : .secondary)
                                .frame(width: 32, alignment: .trailing)
                            if let url = URL(string: book.url) {
                                Link(book.title, destination: url)
                                    .lineLimit(1)
                                    .frame(maxWidth: .infinity, alignment: .leading)
                            } else {
                                Text(book.title)
                                    .lineLimit(1)
                                    .frame(maxWidth: .infinity, alignment: .leading)
                            }
                            Text([book.category, book.subcategory].filter { !$0.isEmpty }.joined(separator: " / "))
                                .font(.caption)
                                .foregroundStyle(.secondary)
                                .frame(width: 130, alignment: .leading)
                                .lineLimit(1)
                            Text(book.wordCountLabel.isEmpty ? "-" : book.wordCountLabel)
                                .font(.caption.monospacedDigit())
                                .foregroundStyle(.secondary)
                                .frame(width: 70, alignment: .trailing)
                            Text(book.heatLabel.isEmpty ? "-" : book.heatLabel)
                                .font(.caption.monospacedDigit())
                                .frame(width: 70, alignment: .trailing)
                            Text(book.updatedAt.isEmpty ? "-" : book.updatedAt)
                                .font(.caption2.monospacedDigit())
                                .foregroundStyle(.secondary)
                                .frame(width: 132, alignment: .trailing)
                        }
                        .padding(.vertical, 7)
                        Divider()
                    }
                }

                if let sources = snapshot.sources, !sources.isEmpty {
                    DisclosureGroup("数据源明细（\(sources.filter { $0.error == nil }.count)/\(sources.count) 成功）") {
                        VStack(alignment: .leading, spacing: 6) {
                            ForEach(sources, id: \.id) { source in
                                HStack {
                                    Image(systemName: source.error == nil ? "checkmark.circle.fill" : "exclamationmark.triangle.fill")
                                        .foregroundStyle(source.error == nil ? Color.green : Color.red)
                                    Text(source.label)
                                    Spacer()
                                    Text(source.error ?? "\(source.entryCount ?? 0) 条")
                                        .font(.caption)
                                        .foregroundStyle(.secondary)
                                        .lineLimit(1)
                                }
                            }
                        }
                        .padding(.top, 8)
                    }
                }

                if !model.topicCandidates.isEmpty {
                    Text("原创立项候选")
                        .font(.headline)
                        .padding(.top, 4)
                    ForEach(model.topicCandidates) { candidate in
                        topicCandidateCard(candidate)
                    }
                }

                DisclosureGroup("调研报告") {
                    Text(model.topicResearchText)
                        .font(.callout)
                        .frame(maxWidth: .infinity, alignment: .leading)
                        .padding(.top, 8)
                }

                Label("只保存公开榜单元数据，不抓取简介、章节或原始网页；排名快照不代表需求、签约或收益。", systemImage: "shield.lefthalf.filled")
                    .font(.caption)
                    .foregroundStyle(.secondary)
            } else {
                ContentUnavailableView("暂无榜单快照", systemImage: "chart.bar.doc.horizontal")
            }
        }
        .frame(maxWidth: .infinity, alignment: .leading)
    }

    @ViewBuilder
    func topicMetric(_ title: String, _ value: String, icon: String) -> some View {
        VStack(alignment: .leading, spacing: 5) {
            Label(title, systemImage: icon)
                .font(.caption)
                .foregroundStyle(.secondary)
            Text(value)
                .font(.title3.monospacedDigit().weight(.semibold))
        }
        .padding(10)
        .frame(maxWidth: .infinity, alignment: .leading)
        .background(Color.primary.opacity(0.045))
        .overlay(RoundedRectangle(cornerRadius: 6).stroke(Theme.hairline))
        .cornerRadius(6)
    }

    @ViewBuilder
    func topicCandidateCard(_ candidate: TopicCandidate) -> some View {
        Card {
            VStack(alignment: .leading, spacing: 9) {
                HStack(alignment: .firstTextBaseline) {
                    Text(candidate.title)
                        .font(.title3.weight(.semibold))
                    Text(NovelTaxonomy.label(for: candidate.primaryGenre))
                        .font(.caption)
                        .foregroundStyle(Theme.accent)
                    Spacer()
                    Button {
                        model.adoptTopicCandidate(candidate)
                        selectedTab = 0
                    } label: {
                        Label("采用到 S0", systemImage: "arrow.right.circle.fill")
                    }
                    .buttonStyle(.borderedProminent)
                }
                Text(candidate.coreHook)
                    .font(.body.weight(.medium))
                Text(candidate.seed)
                    .foregroundStyle(.secondary)
                    .fixedSize(horizontal: false, vertical: true)

                HStack(alignment: .top, spacing: 18) {
                    VStack(alignment: .leading, spacing: 5) {
                        Text("核心机制")
                            .font(.caption.weight(.semibold))
                            .foregroundStyle(.secondary)
                        Text(candidate.mechanism)
                            .font(.callout)
                    }
                    .frame(maxWidth: .infinity, alignment: .leading)
                    VStack(alignment: .leading, spacing: 5) {
                        Text("前三章承诺")
                            .font(.caption.weight(.semibold))
                            .foregroundStyle(.secondary)
                        ForEach(candidate.openingPlan, id: \.self) { line in
                            Text("· " + line)
                                .font(.callout)
                        }
                    }
                    .frame(maxWidth: .infinity, alignment: .leading)
                }

                if !candidate.risks.isEmpty {
                    Text("风险：" + candidate.risks.joined(separator: "；"))
                        .font(.caption)
                        .foregroundStyle(.orange)
                }
            }
        }
    }

    @ViewBuilder
    var specDetailView: some View {
        let spec = model.draftProjectSpec
        VStack(alignment: .leading, spacing: 12) {
            HStack(alignment: .top, spacing: 10) {
                specMetric("频道", spec.audienceChannel.label, icon: "person.2")
                specMetric("主类型", spec.primaryGenreLabel, icon: "books.vertical")
                specMetric("章节", "\(spec.resolvedChapterCount) 章", icon: "list.number")
                specMetric("L3/L4", "\(spec.l3Summary) / \(spec.l4Summary)", icon: "text.alignleft")
            }

            projectSpecControls(compact: false)

            VStack(alignment: .leading, spacing: 6) {
                Text("后续联动")
                    .font(.caption.weight(.semibold))
                    .foregroundStyle(.secondary)
                Text("L0 会把频道、类型、篇幅写入圣经；L2 必须按 \(spec.resolvedChapterCount) 章搭章节地图；Gate 会绑定规格指纹；L3 目标 \(spec.l3Summary) 字，L4 目标 \(spec.l4Summary) 字。")
                    .font(.caption)
                    .foregroundStyle(.secondary)
                    .fixedSize(horizontal: false, vertical: true)
                Text("规格指纹：\(String(spec.specFingerprint.prefix(12))) · 分类库 \(spec.sourceTaxonomyVersion)")
                    .font(.caption2.monospaced())
                    .foregroundStyle(.secondary)
            }
            .padding(.top, 2)
        }
        .frame(maxWidth: .infinity, alignment: .leading)
    }

    @ViewBuilder
    func projectSpecControls(compact: Bool) -> some View {
        let spec = model.draftProjectSpec
        let regression = spec.mode == .regression
        Card(title: "S0 项目规格", icon: "slider.horizontal.3") {
            VStack(alignment: .leading, spacing: 10) {
                Picker("模式", selection: Binding(
                    get: { model.projectSpec.mode },
                    set: { newValue in editSpec { $0.mode = newValue } }
                )) {
                    ForEach(ProjectSpecMode.allCases) { mode in
                        Text(mode.label).tag(mode)
                    }
                }
                .pickerStyle(.segmented)

                Picker("频道", selection: Binding(
                    get: { model.projectSpec.audienceChannel },
                    set: { newValue in editSpec { $0.audienceChannel = newValue } }
                )) {
                    ForEach(AudienceChannel.allCases) { channel in
                        Text(channel.label).tag(channel)
                    }
                }
                .pickerStyle(.segmented)

                HStack {
                    Text("主类型")
                        .font(.caption)
                        .foregroundStyle(.secondary)
                    Spacer()
                    Picker("", selection: Binding(
                        get: { model.projectSpec.primaryGenre },
                        set: { newValue in model.selectPrimaryGenre(newValue) }
                    )) {
                        ForEach(NovelTaxonomy.primaryGenres) { option in
                            Text(option.label).tag(option.id)
                        }
                    }
                    .pickerStyle(.menu)
                    .frame(maxWidth: compact ? 190 : 260)
                }

                VStack(alignment: .leading, spacing: 6) {
                    Text("题材标签")
                        .font(.caption)
                        .foregroundStyle(.secondary)
                    tagGrid(options: NovelTaxonomy.genreTags, selected: model.projectSpec.genreTags, compact: compact) { id in
                        model.toggleGenreTag(id)
                    }
                }

                VStack(alignment: .leading, spacing: 6) {
                    Text("调性")
                        .font(.caption)
                        .foregroundStyle(.secondary)
                    toneGrid(compact: compact)
                }

                Divider()

                Stepper(value: Binding(
                    get: { model.projectSpec.targetTotalWords },
                    set: { newValue in editSpec { $0.targetTotalWords = newValue } }
                ), in: regression ? 3_000...15_000 : 30_000...5_000_000, step: regression ? 1_000 : 10_000) {
                    HStack {
                        Text("全书字数")
                        Spacer()
                        Text(ProjectSpec.formatWords(spec.targetTotalWords))
                            .font(.body.monospacedDigit().weight(.semibold))
                    }
                }

                HStack(spacing: 10) {
                    Stepper(value: Binding(
                        get: { model.projectSpec.l4Words.min },
                        set: { newValue in editSpec { $0.l4Words.min = newValue } }
                    ), in: regression ? 800...5_000 : 1_500...50_000, step: regression ? 100 : 500) {
                        Text("L4下限 \(ProjectSpec.formatWords(spec.l4Words.min))")
                    }
                    Stepper(value: Binding(
                        get: { model.projectSpec.l4Words.max },
                        set: { newValue in editSpec { $0.l4Words.max = newValue } }
                    ), in: regression ? 1_000...6_000 : 2_000...60_000, step: regression ? 100 : 500) {
                        Text("上限 \(ProjectSpec.formatWords(spec.l4Words.max))")
                    }
                }
                .font(.caption)

                Picker("章节数", selection: Binding(
                    get: { model.projectSpec.chapterCount.mode },
                    set: { newValue in editSpec { $0.chapterCount.mode = newValue } }
                )) {
                    ForEach(ChapterCountMode.allCases) { mode in
                        Text(mode.label).tag(mode)
                    }
                }
                .pickerStyle(.segmented)

                if spec.chapterCount.mode == .locked {
                    Stepper(value: Binding(
                        get: { model.projectSpec.chapterCount.value },
                        set: { newValue in editSpec { $0.chapterCount.value = newValue } }
                    ), in: regression ? 3...10 : 1...800, step: 1) {
                        Text("锁定 \(spec.resolvedChapterCount) 章")
                    }
                }

                HStack(spacing: 8) {
                    Label(spec.chapterFormulaSummary, systemImage: "function")
                    Spacer()
                    Label("L3 \(spec.l3Summary)", systemImage: "doc.text")
                }
                .font(.caption)
                .foregroundStyle(.secondary)
                .lineLimit(2)
            }
        }
    }

    @ViewBuilder
    func tagGrid(options: [GenreOption], selected: [String], compact: Bool, toggle: @escaping (String) -> Void) -> some View {
        let columns = [GridItem(.adaptive(minimum: compact ? 78 : 96), spacing: 6)]
        LazyVGrid(columns: columns, alignment: .leading, spacing: 6) {
            ForEach(options) { option in
                tagButton(label: option.label, selected: selected.contains(option.id)) {
                    toggle(option.id)
                }
            }
        }
    }

    @ViewBuilder
    func toneGrid(compact: Bool) -> some View {
        let columns = [GridItem(.adaptive(minimum: compact ? 62 : 78), spacing: 6)]
        LazyVGrid(columns: columns, alignment: .leading, spacing: 6) {
            ForEach(NovelTaxonomy.toneTags, id: \.self) { tag in
                tagButton(label: tag, selected: model.projectSpec.toneTags.contains(tag)) {
                    model.toggleToneTag(tag)
                }
            }
        }
    }

    @ViewBuilder
    func tagButton(label: String, selected: Bool, action: @escaping () -> Void) -> some View {
        Button(action: action) {
            HStack(spacing: 4) {
                Image(systemName: selected ? "checkmark.circle.fill" : "circle")
                    .font(.caption2.weight(.semibold))
                Text(label)
                    .font(.caption)
                    .lineLimit(1)
            }
            .frame(maxWidth: .infinity, minHeight: 24)
        }
        .buttonStyle(.borderless)
        .padding(.horizontal, 6)
        .padding(.vertical, 3)
        .background(selected ? Theme.accent.opacity(0.16) : Color.primary.opacity(0.05))
        .foregroundStyle(selected ? Theme.accent : .secondary)
        .overlay(RoundedRectangle(cornerRadius: 6).stroke(selected ? Theme.accent.opacity(0.26) : Theme.hairline))
        .cornerRadius(6)
    }

    @ViewBuilder
    func specMetric(_ title: String, _ value: String, icon: String) -> some View {
        VStack(alignment: .leading, spacing: 6) {
            Label(title, systemImage: icon)
                .font(.caption2.weight(.semibold))
                .foregroundStyle(.secondary)
            Text(value)
                .font(.body.weight(.semibold))
                .lineLimit(2)
                .fixedSize(horizontal: false, vertical: true)
        }
        .padding(10)
        .frame(maxWidth: .infinity, alignment: .leading)
        .background(Color.primary.opacity(0.045))
        .overlay(RoundedRectangle(cornerRadius: 6).stroke(Theme.hairline))
        .cornerRadius(6)
    }

    @ViewBuilder
    var characterView: some View {
        VStack(alignment: .leading, spacing: 10) {
            HStack {
                Text(model.characterText.isEmpty ? "L0.5/L0.6 人物卡尚未生成" : "L0.5 基础卡 + L0.6 运行人物账本")
                    .font(.caption.weight(.semibold))
                    .foregroundStyle(.secondary)
                Spacer()
                Button {
                    model.rebuildCharacterLedgerFromL3()
                } label: {
                    HStack(spacing: 4) {
                        if model.characterLedgerRunning {
                            ProgressView().controlSize(.small)
                        }
                        Text("从L3刷新运行卡")
                    }
                }
                .disabled(model.running || model.characterText.isEmpty || !model.hasAnyL3)

                Button {
                    model.generateCharacters()
                } label: {
                    HStack(spacing: 4) {
                        if model.running {
                            ProgressView().controlSize(.small)
                        }
                        Text(model.characterText.isEmpty ? "生成人物卡" : "重新生成")
                    }
                }
                .disabled(model.running || model.bibleText.isEmpty)
            }

            Text(model.characterText.isEmpty ? "（还没有人物角色卡）" : model.characterText)
                .font(.system(.body, design: .monospaced))
                .textSelection(.enabled)
        }
        .frame(maxWidth: .infinity, alignment: .leading)
    }

    @ViewBuilder
    var outlineView: some View {
        VStack(alignment: .leading, spacing: 10) {
            HStack(spacing: 8) {
                Text(model.outlineVersionSummary.isEmpty ? "大纲尚未生成" : model.outlineVersionSummary)
                    .font(.caption.weight(.semibold))
                    .foregroundStyle(.secondary)
                if model.outlineRevisionMode {
                    Text(model.outlineCanSaveRevision ? "编辑中" : "待修改")
                        .font(.caption.weight(.semibold))
                        .padding(.horizontal, 6)
                        .padding(.vertical, 2)
                        .background(Color.orange.opacity(0.16))
                        .foregroundStyle(.orange)
                        .cornerRadius(4)
                    if model.outlineRewritePendingSave {
                        Text("AI改稿待保存")
                            .font(.caption.weight(.semibold))
                            .padding(.horizontal, 6)
                            .padding(.vertical, 2)
                            .background(Color.blue.opacity(0.14))
                            .foregroundStyle(.blue)
                            .cornerRadius(4)
                    }
                    if model.outlineRewriteBlockedByAudit {
                        Text("内部自审未过")
                            .font(.caption.weight(.semibold))
                            .padding(.horizontal, 6)
                            .padding(.vertical, 2)
                            .background(Color.red.opacity(0.14))
                            .foregroundStyle(.red)
                            .cornerRadius(4)
                    }
                }
                Spacer()
                if !model.outlineText.isEmpty {
                    if model.outlineRevisionMode {
                        Button {
                            model.rewriteOutlineGlobal()
                        } label: {
                            HStack(spacing: 4) {
                                if model.rewritingOutlineGlobal {
                                    ProgressView().controlSize(.small)
                                }
                                Text("AI 严格全局改写")
                            }
                        }
                        .disabled(model.running || model.structureReview.isEmpty)

                        Button("保存改版") {
                            model.saveOutlineRevision()
                        }
                        .disabled(model.running || !model.outlineCanSaveRevision)

                        Button("保存并重审") {
                            model.saveOutlineRevisionAndReview()
                            selectedTab = 4
                        }
                        .buttonStyle(.borderedProminent)
                        .disabled(model.running || !model.outlineCanSaveRevision)

                        Button("取消") {
                            model.cancelOutlineRevision()
                        }
                        .disabled(model.running)
                    } else {
                        Button("编辑大纲") {
                            model.beginOutlineRevision()
                        }
                        .disabled(model.running)

                        Button("回滚上一版") {
                            model.rollbackOutlineToPreviousVersion()
                        }
                        .disabled(model.running || !model.outlineHasArchivedVersions)

                        Button {
                            model.rewriteOutlineGlobal()
                        } label: {
                            HStack(spacing: 4) {
                                if model.rewritingOutlineGlobal {
                                    ProgressView().controlSize(.small)
                                }
                                Text("AI 严格全局改写")
                            }
                        }
                        .buttonStyle(.borderedProminent)
                        .disabled(model.running || model.structureReview.isEmpty)
                    }
                }
            }

            if model.outlineRewriteBlockedByAudit && model.outlineRewritePendingSave {
                Text("自审未过，但当前改写稿已保留，可先保存为改版再继续手改或重审。")
                    .font(.caption)
                    .foregroundStyle(.orange)
            }

            if !model.outlineVersionLines.isEmpty {
                VStack(alignment: .leading, spacing: 3) {
                    ForEach(model.outlineVersionLines, id: \.self) { line in
                        Text(line)
                            .font(.caption2)
                            .foregroundStyle(.secondary)
                    }
                    ForEach(model.outlineVersionRecords, id: \.self) { line in
                        Text(line)
                            .font(.caption2.monospaced())
                            .foregroundStyle(.secondary.opacity(0.82))
                    }
                }
                .padding(.bottom, 4)
            }

            if !model.outlineCandidateDiffText.isEmpty {
                VStack(alignment: .leading, spacing: 6) {
                    HStack {
                        Label("候选 diff", systemImage: "arrow.left.arrow.right")
                            .font(.caption.weight(.semibold))
                        Spacer()
                        Text("保存=接受，取消=拒绝")
                            .font(.caption2)
                            .foregroundStyle(.secondary)
                    }
                    Text(model.outlineCandidateDiffText)
                        .font(.system(.caption, design: .monospaced))
                        .textSelection(.enabled)
                        .padding(10)
                        .frame(maxWidth: .infinity, alignment: .leading)
                        .background(Color.primary.opacity(0.045))
                        .overlay(RoundedRectangle(cornerRadius: 6).stroke(Theme.hairline))
                        .cornerRadius(6)
                }
            }

            if !model.reviewIssues.isEmpty {
                VStack(alignment: .leading, spacing: 6) {
                    HStack {
                        Text("结构必改")
                            .font(.caption.weight(.semibold))
                            .foregroundStyle(.red)
                        Spacer()
                        Text("命中 \(model.flaggedOutlineBlockCount) 段")
                            .font(.caption2)
                            .foregroundStyle(.secondary)
                    }
                    ForEach(model.reviewIssues) { issue in
                        HStack(alignment: .top, spacing: 6) {
                            Text("#\(issue.id)")
                                .font(.caption2.monospacedDigit().weight(.semibold))
                                .foregroundStyle(.red)
                            Text(issue.text)
                                .font(.caption)
                                .foregroundStyle(.secondary)
                        }
                    }
                }
                .padding(10)
                .background(Color.red.opacity(0.06))
                .overlay(RoundedRectangle(cornerRadius: 6).stroke(Color.red.opacity(0.22)))
                .cornerRadius(6)
            }

            if model.outlineBlocks.isEmpty {
                Text(model.outlineText.isEmpty ? "（还没有大纲）" : model.outlineText)
            } else {
                VStack(alignment: .leading, spacing: 6) {
                    ForEach(model.outlineBlocks) { block in
                        if !block.text.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty {
                            outlineBlockView(block)
                        }
                    }
                }
            }
        }
        .frame(maxWidth: .infinity, alignment: .leading)
    }

    @ViewBuilder
    func outlineBlockView(_ block: OutlineBlock) -> some View {
        let flagged = !block.issueIDs.isEmpty
        VStack(alignment: .leading, spacing: 6) {
            if flagged {
                HStack(spacing: 6) {
                    ForEach(block.issueIDs, id: \.self) { issueID in
                        Text("#\(issueID)")
                            .font(.caption2.monospacedDigit().weight(.semibold))
                            .padding(.horizontal, 5)
                            .padding(.vertical, 2)
                            .background(Color.red.opacity(0.14))
                            .foregroundStyle(.red)
                            .cornerRadius(4)
                    }
                    Spacer()
                    if model.outlineRevisionMode {
                        Button {
                            model.rewriteOutlineBlock(block)
                        } label: {
                            HStack(spacing: 4) {
                                if model.rewritingOutlineBlockID == block.id {
                                    ProgressView().controlSize(.small)
                                }
                                Text("AI 改写")
                            }
                        }
                        .controlSize(.small)
                        .disabled(model.running)
                    }
                }
            }

            if model.outlineRevisionMode {
                TextEditor(text: Binding(
                    get: { model.outlineBlocks.first(where: { $0.id == block.id })?.text ?? block.text },
                    set: { model.updateOutlineBlock(id: block.id, text: $0) }
                ))
                .font(.system(.body, design: .monospaced))
                .frame(minHeight: flagged ? 86 : 48)
                .padding(6)
                .overlay(RoundedRectangle(cornerRadius: 6).stroke(flagged ? Color.red.opacity(0.45) : Theme.hairline))
            } else {
                Text(block.text)
                    .font(.system(.body, design: .monospaced))
                    .textSelection(.enabled)
            }
        }
        .padding(flagged ? 8 : 2)
        .frame(maxWidth: .infinity, alignment: .leading)
        .background(flagged ? Color.red.opacity(0.055) : Color.clear)
        .overlay(
            RoundedRectangle(cornerRadius: 6)
                .stroke(flagged ? Color.red.opacity(0.28) : Color.clear)
        )
        .cornerRadius(6)
    }

    @ViewBuilder
    var beatsView: some View {
        VStack(alignment: .leading, spacing: 10) {
            HStack(spacing: 10) {
                Label("L2.7 场景节拍", systemImage: "rectangle.stack.badge.play")
                    .font(.headline)
                Spacer()
                if model.beatsRunning {
                    Button {
                        model.pauseBeatsGeneration()
                    } label: {
                        Label(model.beatsPauseRequested ? "正在暂停" : "本批后暂停", systemImage: "pause.fill")
                    }
                    .buttonStyle(.bordered)
                    .disabled(model.beatsPauseRequested)
                } else {
                    Button {
                        model.generateBeats()
                    } label: {
                        Label(model.beatsPartial ? "继续自动生成" : (model.beatsFinalReady ? "重新生成" : "自动生成"),
                              systemImage: model.beatsPartial ? "play.fill" : "wand.and.stars")
                    }
                    .buttonStyle(.borderedProminent)
                    .disabled(model.running || !model.structureGateOpen)
                }
            }

            if model.beatsPartial || model.beatsFinalReady || model.beatsRunning {
                VStack(alignment: .leading, spacing: 6) {
                    HStack {
                        Text(model.beatsProgressText)
                            .font(.caption.monospacedDigit())
                        Spacer()
                        Text("\(Int((model.beatsProgress * 100).rounded()))%")
                            .font(.caption.monospacedDigit())
                            .foregroundStyle(.secondary)
                    }
                    ProgressView(value: model.beatsProgress, total: 1)
                }
            }

            HStack(alignment: .top, spacing: 8) {
                Image(systemName: model.structureGateOpen ? "checkmark.seal.fill" : "lock.fill")
                    .foregroundStyle(model.structureGateOpen ? .green : .orange)
                Text(model.structureGateOpen ? "结构关卡已通过，可生成场景节拍；L3/L4 会把每章节拍作为硬骨架。" : model.chapterGateBlockMessage)
                    .font(.caption)
                    .foregroundStyle(.secondary)
                    .fixedSize(horizontal: false, vertical: true)
            }
            .padding(8)
            .background(Color.primary.opacity(0.045))
            .overlay(RoundedRectangle(cornerRadius: 6).stroke(Theme.hairline))
            .cornerRadius(6)

            Text(model.beatsText.isEmpty ? "（还没有 L2.7 场景节拍）" : ((model.beatsPartial ? "（最近生成批次）\n\n" : "（末尾预览）\n\n") + model.beatsText))
                .font(.system(.body, design: .monospaced))
                .textSelection(.enabled)
                .padding(10)
                .frame(maxWidth: .infinity, alignment: .leading)
                .background(Color.primary.opacity(0.045))
                .overlay(RoundedRectangle(cornerRadius: 6).stroke(Theme.hairline))
                .cornerRadius(6)
        }
        .frame(maxWidth: .infinity, alignment: .leading)
    }

    @ViewBuilder
    var reviewDashboardView: some View {
        VStack(alignment: .leading, spacing: 16) {
            structureReviewSection

            Divider()

            l5ReviewSection

            Divider()

            l6FinalSection
        }
        .frame(maxWidth: .infinity, alignment: .leading)
    }

    @ViewBuilder
    var structureReviewSection: some View {
        VStack(alignment: .leading, spacing: 8) {
            HStack(spacing: 8) {
                Label("结构关卡", systemImage: "checklist.checked")
                    .font(.headline)
                Spacer()
                if !model.structureVerdict.isEmpty {
                    Text(model.structureVerdict)
                        .font(.caption.weight(.semibold))
                        .padding(.horizontal, 7)
                        .padding(.vertical, 3)
                        .background((model.structureVerdict == "通过" ? Color.green : Color.red).opacity(0.14))
                        .foregroundStyle(model.structureVerdict == "通过" ? .green : .red)
                        .cornerRadius(4)
                }
                if model.structureGateOverridden {
                    Text("已人工放行")
                        .font(.caption.weight(.semibold))
                        .padding(.horizontal, 7)
                        .padding(.vertical, 3)
                        .background(Color.orange.opacity(0.16))
                        .foregroundStyle(.orange)
                        .cornerRadius(4)
                }
            }

            if model.chapterGateBlocked {
                gateBlockControls
            }

            Text(model.structureReview.isEmpty ? "（还没有结构审查报告）" : model.structureReview)
                .font(.system(.body, design: .monospaced))
                .textSelection(.enabled)
                .padding(10)
                .frame(maxWidth: .infinity, alignment: .leading)
                .background(Color.primary.opacity(0.045))
                .overlay(RoundedRectangle(cornerRadius: 6).stroke(Theme.hairline))
                .cornerRadius(6)
        }
        .frame(maxWidth: .infinity, alignment: .leading)
    }

    @ViewBuilder
    var l5ReviewSection: some View {
        VStack(alignment: .leading, spacing: 10) {
            HStack(alignment: .center, spacing: 10) {
                Label("L5 质量闸", systemImage: "doc.text.magnifyingglass")
                    .font(.headline)
                Spacer()
                Button {
                    model.batchFixChapters()
                } label: {
                    HStack(spacing: 4) {
                        if model.l5FixBatchRunning {
                            ProgressView().controlSize(.small)
                        }
                        Text("批量返工候选")
                    }
                }
                .disabled(model.running || !model.chapterGateOpen || model.l5FixCandidates.isEmpty)

                Button {
                    model.batchReviewChapters()
                } label: {
                    HStack(spacing: 4) {
                        if model.l5BatchRunning {
                            ProgressView().controlSize(.small)
                        }
                        Text("批量L5质检")
                    }
                }
                .buttonStyle(.borderedProminent)
                .disabled(model.running || !model.chapterGateOpen || !model.allChaptersL3Done || model.l5ReviewCandidates.isEmpty)
            }

            HStack(alignment: .top, spacing: 8) {
                Image(systemName: model.allChaptersL3Done ? "checkmark.seal.fill" : "lock.fill")
                    .foregroundStyle(model.allChaptersL3Done ? .green : .orange)
                VStack(alignment: .leading, spacing: 3) {
                    Text(model.l5GateMessage)
                    Text(model.l5ReportSummary)
                }
                .font(.caption)
                .foregroundStyle(.secondary)
                .fixedSize(horizontal: false, vertical: true)
            }
            .padding(8)
            .background(Color.primary.opacity(0.045))
            .overlay(RoundedRectangle(cornerRadius: 6).stroke(Theme.hairline))
            .cornerRadius(6)

            if model.l5ReviewedChapters.isEmpty {
                Text("（还没有 L5 审查明细）")
                    .font(.body)
                    .foregroundStyle(.secondary)
                    .padding(.vertical, 6)
            } else {
                VStack(alignment: .leading, spacing: 6) {
                    ForEach(model.l5ReviewedChapters) { ch in
                        HStack(spacing: 8) {
                            Text("第 \(ch.id) 章")
                                .font(.body.weight(.semibold))
                            Text(ch.title)
                                .foregroundStyle(.secondary)
                                .lineLimit(1)
                            Spacer()
                            Text(ch.status.rawValue)
                                .font(.caption)
                                .padding(.horizontal, 6)
                                .padding(.vertical, 2)
                                .background(statusColor(ch.status).opacity(0.2))
                                .foregroundStyle(statusColor(ch.status))
                                .cornerRadius(4)
                            Button(model.selectedL5ReviewChapterID == ch.id ? "正在查看" : "查看明细") {
                                model.loadL5Review(ch)
                            }
                            .controlSize(.small)
                        }
                        .padding(8)
                        .background(model.selectedL5ReviewChapterID == ch.id ? Theme.accent.opacity(0.10) : Color.primary.opacity(0.05))
                        .overlay(RoundedRectangle(cornerRadius: 6).stroke(model.selectedL5ReviewChapterID == ch.id ? Theme.accent.opacity(0.28) : Theme.hairline))
                        .cornerRadius(6)
                    }
                }
            }

            l5ReviewDetailView
        }
        .frame(maxWidth: .infinity, alignment: .leading)
    }

    @ViewBuilder
    var l6FinalSection: some View {
        VStack(alignment: .leading, spacing: 10) {
            HStack(alignment: .center, spacing: 10) {
                Label("L6 成品闸", systemImage: "sparkles")
                    .font(.headline)
                Spacer()
                Button {
                    model.batchPolishChapters()
                } label: {
                    HStack(spacing: 4) {
                        if model.l6BatchRunning {
                            ProgressView().controlSize(.small)
                        }
                        Text("批量L6候选")
                    }
                }
                .disabled(model.running || !model.chapterGateOpen || !model.allChaptersL5Passed || model.l6PolishCandidates.isEmpty)

                Button {
                    model.runFinalQualityAudit()
                } label: {
                    HStack(spacing: 4) {
                        if model.finalAuditRunning {
                            ProgressView().controlSize(.small)
                        }
                        Text("最终抽检")
                    }
                }
                .buttonStyle(.borderedProminent)
                .disabled(model.running || !model.chapterGateOpen || !model.allChaptersL6Done)
                .keyboardShortcut("f", modifiers: [.command, .shift])

                Button {
                    model.refreshFinalRepairPlan()
                } label: {
                    HStack(spacing: 4) {
                        if model.finalRepairPlanRunning {
                            ProgressView().controlSize(.small)
                        }
                        Text("返修队列")
                    }
                }
                .disabled(model.running || model.finalAuditText.isEmpty)

                Button {
                    model.batchFinalRepairChapters()
                } label: {
                    HStack(spacing: 4) {
                        if model.finalRepairBatchRunning {
                            ProgressView().controlSize(.small)
                        }
                        Text("批量终检返修")
                    }
                }
                .disabled(model.running || !model.chapterGateOpen || !model.allChaptersL6Done || model.openFinalRepairTasks.isEmpty)
                .keyboardShortcut("r", modifiers: [.command, .shift])

                Button {
                    model.exportFinishedTxt()
                } label: {
                    HStack(spacing: 4) {
                        if model.exportFinishedRunning {
                            ProgressView().controlSize(.small)
                        }
                        Image(systemName: "square.and.arrow.down")
                        Text("导出TXT")
                    }
                }
                .disabled(model.running || !model.allChaptersL6Done)
                .keyboardShortcut("e", modifiers: [.command, .shift])
            }

            HStack(alignment: .top, spacing: 8) {
                Image(systemName: model.allChaptersL6Done ? "checkmark.seal.fill" : "lock.fill")
                    .foregroundStyle(model.allChaptersL6Done ? .green : .orange)
                Text(model.l6GateMessage)
                    .font(.caption)
                    .foregroundStyle(.secondary)
                    .fixedSize(horizontal: false, vertical: true)
            }
            .padding(8)
            .background(Color.primary.opacity(0.045))
            .overlay(RoundedRectangle(cornerRadius: 6).stroke(Theme.hairline))
            .cornerRadius(6)

            VStack(alignment: .leading, spacing: 8) {
                HStack(spacing: 8) {
                    Image(systemName: model.openFinalRepairTasks.isEmpty ? "checkmark.circle" : "wrench.and.screwdriver")
                        .foregroundStyle(model.openFinalRepairTasks.isEmpty ? .green : .orange)
                    Text(model.finalRepairSummary)
                        .font(.caption)
                        .foregroundStyle(.secondary)
                    Spacer()
                }
                if !model.openFinalRepairTasks.isEmpty {
                    ForEach(model.openFinalRepairTasks.prefix(12)) { task in
                        VStack(alignment: .leading, spacing: 4) {
                            HStack(spacing: 6) {
                                Text("第 \(task.chapter) 章")
                                    .font(.caption.weight(.semibold))
                                Text(task.severity)
                                    .font(.caption2.weight(.semibold))
                                    .padding(.horizontal, 5)
                                    .padding(.vertical, 1)
                                    .background(Color.orange.opacity(0.20))
                                    .foregroundStyle(.orange)
                                    .cornerRadius(3)
                                Text(task.summary)
                                    .font(.caption)
                                    .lineLimit(1)
                                Spacer()
                            }
                            Text(task.detail)
                                .font(.caption2)
                                .foregroundStyle(.secondary)
                                .lineLimit(2)
                        }
                        .padding(8)
                        .background(Color.primary.opacity(0.04))
                        .cornerRadius(6)
                    }
                }
            }
            .padding(8)
            .background(Color.primary.opacity(0.035))
            .overlay(RoundedRectangle(cornerRadius: 6).stroke(Theme.hairline))
            .cornerRadius(6)

            if !model.exportFinishedText.isEmpty {
                VStack(alignment: .leading, spacing: 8) {
                    HStack(spacing: 8) {
                        Label("最近导出", systemImage: "folder.badge.plus")
                            .font(.caption.weight(.semibold))
                        Spacer()
                    }
                    Text(model.exportFinishedText)
                        .font(.system(.caption, design: .monospaced))
                        .textSelection(.enabled)
                        .frame(maxWidth: .infinity, alignment: .leading)
                }
                .padding(8)
                .background(Color.primary.opacity(0.035))
                .overlay(RoundedRectangle(cornerRadius: 6).stroke(Theme.hairline))
                .cornerRadius(6)
            }

            Text(model.finalAuditText.isEmpty ? "（还没有最终抽检报告）" : model.finalAuditText)
                .font(.system(.body, design: .monospaced))
                .textSelection(.enabled)
                .padding(10)
                .frame(maxWidth: .infinity, alignment: .leading)
                .background(Color.primary.opacity(0.045))
                .overlay(RoundedRectangle(cornerRadius: 6).stroke(Theme.hairline))
                .cornerRadius(6)
        }
        .frame(maxWidth: .infinity, alignment: .leading)
    }

    @ViewBuilder
    var truthDashboardView: some View {
        VStack(alignment: .leading, spacing: 16) {
            HStack(alignment: .center, spacing: 10) {
                Label("事实 / 一致性", systemImage: "checkmark.shield")
                    .font(.headline)
                Spacer()
                Button {
                    model.refreshTruthArchive()
                } label: {
                    HStack(spacing: 4) {
                        if model.truthPanelRunning && !model.running {
                            ProgressView().controlSize(.small)
                        }
                        Text("刷新事实档案")
                    }
                }
                .disabled(model.truthPanelRunning)

                Button {
                    model.initializeStoryStateForPanel()
                } label: {
                    HStack(spacing: 4) {
                        if model.truthPanelRunning && !model.running {
                            ProgressView().controlSize(.small)
                        }
                        Text("初始化状态")
                    }
                }
                .disabled(model.truthPanelRunning)

                Button {
                    model.rebuildTruthArchiveFromLatestChapters()
                } label: {
                    HStack(spacing: 4) {
                        if model.truthPanelRunning && model.running {
                            ProgressView().controlSize(.small)
                        }
                        Text("重建事实档案")
                    }
                }
                .disabled(model.running || !model.hasAnyL3)

                Button {
                    model.runConsistencyAuditForPanel()
                } label: {
                    HStack(spacing: 4) {
                        if model.truthPanelRunning && model.running {
                            ProgressView().controlSize(.small)
                        }
                        Text("运行一致性闸")
                    }
                }
                .buttonStyle(.borderedProminent)
                .disabled(model.running)
            }

            if model.stateArchiveNeedsAttention {
                stateArchiveAttentionCard
            }

            LazyVGrid(columns: [GridItem(.adaptive(minimum: 130), spacing: 10)], alignment: .leading, spacing: 10) {
                specMetric("事实", "\(model.truthArchive.facts.count) 条", icon: "tray.full")
                specMetric("冲突", "\(model.unresolvedTruthConflicts.count) 未解决", icon: "exclamationmark.triangle")
                specMetric("P0/P1/P2", "\(model.truthConflictSeverityCounts["P0", default: 0]) / \(model.truthConflictSeverityCounts["P1", default: 0]) / \(model.truthConflictSeverityCounts["P2", default: 0])", icon: "flag")
                specMetric("章节摘要", "\(model.truthArchive.chapters.count) 章", icon: "list.bullet.rectangle")
                specMetric("世界规则", "\(model.worldState.entries.count) 条", icon: "globe.asia.australia")
                specMetric("伏笔", "\(model.foreshadowingState.entries.count) 条", icon: "bookmark")
            }

            storyStateSection

            Divider()

            consistencyReportSection

            Divider()

            truthConflictSection

            Divider()

            truthChapterSection

            Divider()

            truthFactSection
        }
        .frame(maxWidth: .infinity, alignment: .leading)
    }

    @ViewBuilder
    var stateArchiveAttentionCard: some View {
        Card(title: "状态档案待补齐", icon: "exclamationmark.triangle") {
            VStack(alignment: .leading, spacing: 10) {
                Text("当前项目的事实/世界/伏笔档案还不完整，后续 L4/L5/L6 与横切一致性闸可能缺少约束。")
                    .font(.caption)
                    .foregroundStyle(.secondary)
                    .fixedSize(horizontal: false, vertical: true)

                VStack(alignment: .leading, spacing: 6) {
                    ForEach(model.stateArchiveAttentionItems, id: \.self) { item in
                        Label(item, systemImage: "circle.fill")
                            .font(.caption)
                            .foregroundStyle(.orange)
                            .fixedSize(horizontal: false, vertical: true)
                    }
                }

                HStack(spacing: 8) {
                    Button {
                        model.initializeStoryStateForPanel()
                    } label: {
                        Label("初始化状态", systemImage: "map")
                    }
                    .disabled(model.truthPanelRunning)

                    Button {
                        model.rebuildTruthArchiveFromLatestChapters()
                    } label: {
                        Label("重建事实档案", systemImage: "arrow.triangle.2.circlepath")
                    }
                    .disabled(model.running || !model.hasAnyL3)

                    Button {
                        model.runConsistencyAuditForPanel()
                    } label: {
                        Label("运行一致性闸", systemImage: "scope")
                    }
                    .disabled(model.running)

                    Spacer()

                    Text("建议先做：\(model.stateArchivePrimaryActionLabel)")
                        .font(.caption.weight(.semibold))
                        .foregroundStyle(.secondary)
                }
            }
        }
    }

    @ViewBuilder
    var storyStateSection: some View {
        VStack(alignment: .leading, spacing: 10) {
            HStack {
                Label("世界 / 伏笔", systemImage: "map")
                    .font(.headline)
                Spacer()
                Text(model.foreshadowingStatusSummary)
                    .font(.caption.weight(.semibold))
                    .foregroundStyle(.secondary)
                    .lineLimit(1)
            }

            HStack(alignment: .top, spacing: 10) {
                storyStateList(
                    title: "world.json",
                    icon: "globe",
                    entries: Array(model.sortedWorldEntries.prefix(80)),
                    emptyText: "（暂无世界规则；可先运行状态拆分或刷新事实档案）",
                    showsStatus: false
                )

                storyStateList(
                    title: "foreshadowing.json",
                    icon: "bookmark",
                    entries: Array(model.sortedForeshadowingEntries.prefix(80)),
                    emptyText: "（暂无伏笔计划；L2.5 坑清单会写入这里）",
                    showsStatus: true
                )
            }
        }
        .frame(maxWidth: .infinity, alignment: .leading)
    }

    @ViewBuilder
    func storyStateList(title: String, icon: String, entries: [StoryStateEntry], emptyText: String, showsStatus: Bool) -> some View {
        VStack(alignment: .leading, spacing: 8) {
            HStack {
                Label(title, systemImage: icon)
                    .font(.subheadline.weight(.semibold))
                Spacer()
                Text("\(entries.count) 条")
                    .font(.caption.weight(.semibold))
                    .foregroundStyle(.secondary)
            }

            if entries.isEmpty {
                Text(emptyText)
                    .font(.caption)
                    .foregroundStyle(.secondary)
                    .frame(maxWidth: .infinity, alignment: .leading)
                    .padding(10)
                    .background(Color.primary.opacity(0.035))
                    .overlay(RoundedRectangle(cornerRadius: 6).stroke(Theme.hairline))
                    .cornerRadius(6)
            } else {
                VStack(alignment: .leading, spacing: 6) {
                    ForEach(entries) { entry in
                        storyStateEntryRow(entry, showsStatus: showsStatus)
                    }
                }
            }
        }
        .frame(maxWidth: .infinity, alignment: .topLeading)
    }

    @ViewBuilder
    func storyStateEntryRow(_ entry: StoryStateEntry, showsStatus: Bool) -> some View {
        VStack(alignment: .leading, spacing: 5) {
            HStack(alignment: .top, spacing: 8) {
                Text(entry.group.isEmpty ? "state" : entry.group)
                    .font(.caption2.weight(.semibold))
                    .padding(.horizontal, 6)
                    .padding(.vertical, 2)
                    .background(Theme.accent.opacity(0.12))
                    .foregroundStyle(Theme.accent)
                    .cornerRadius(4)

                if showsStatus {
                    Text(entry.status.isEmpty ? "planned" : entry.status)
                        .font(.caption2.weight(.semibold))
                        .padding(.horizontal, 6)
                        .padding(.vertical, 2)
                        .background(foreshadowingStatusColor(entry.status).opacity(0.14))
                        .foregroundStyle(foreshadowingStatusColor(entry.status))
                        .cornerRadius(4)
                }

                Text(entry.key)
                    .font(.body.weight(.semibold))
                    .fixedSize(horizontal: false, vertical: true)
                Spacer()
            }

            if !entry.value.isEmpty {
                Text(entry.value)
                    .font(.caption)
                    .foregroundStyle(.secondary)
                    .lineLimit(6)
                    .fixedSize(horizontal: false, vertical: true)
            }

            HStack(spacing: 8) {
                if !entry.source.isEmpty {
                    Label(entry.source, systemImage: "doc.text")
                }
                if !entry.chapters.isEmpty {
                    Label(chapterList(entry.chapters), systemImage: "number")
                }
            }
            .font(.caption2)
            .foregroundStyle(.secondary)
        }
        .padding(8)
        .frame(maxWidth: .infinity, alignment: .leading)
        .background(Color.primary.opacity(0.035))
        .overlay(RoundedRectangle(cornerRadius: 6).stroke(Theme.hairline))
        .cornerRadius(6)
    }

    @ViewBuilder
    var consistencyReportSection: some View {
        VStack(alignment: .leading, spacing: 8) {
            HStack {
                Label("横切一致性闸", systemImage: "scope")
                    .font(.headline)
                Spacer()
                if !model.consistencyVerdict.isEmpty {
                    Text(model.consistencyVerdict)
                        .font(.caption.weight(.semibold))
                        .padding(.horizontal, 7)
                        .padding(.vertical, 3)
                        .background((model.consistencyVerdict == "通过" ? Color.green : Color.red).opacity(0.14))
                        .foregroundStyle(model.consistencyVerdict == "通过" ? .green : .red)
                        .cornerRadius(4)
                }
            }

            Text(model.consistencyAuditText.isEmpty ? "（还没有一致性闸报告）" : model.consistencyAuditText)
                .font(.system(.body, design: .monospaced))
                .textSelection(.enabled)
                .padding(10)
                .frame(maxWidth: .infinity, alignment: .leading)
                .background(Color.primary.opacity(0.045))
                .overlay(RoundedRectangle(cornerRadius: 6).stroke(Theme.hairline))
                .cornerRadius(6)
        }
        .frame(maxWidth: .infinity, alignment: .leading)
    }

    @ViewBuilder
    var truthConflictSection: some View {
        VStack(alignment: .leading, spacing: 8) {
            HStack {
                Label("冲突待审", systemImage: "exclamationmark.bubble")
                    .font(.headline)
                Spacer()
                Text("共 \(model.truthArchive.conflicts.count) 条")
                    .font(.caption.weight(.semibold))
                    .foregroundStyle(.secondary)
            }

            if model.truthArchive.conflicts.isEmpty {
                Text("（暂无冲突记录）")
                    .foregroundStyle(.secondary)
            } else {
                VStack(alignment: .leading, spacing: 8) {
                    ForEach(model.sortedTruthConflicts) { conflict in
                        truthConflictRow(conflict)
                    }
                }
            }
        }
        .frame(maxWidth: .infinity, alignment: .leading)
    }

    @ViewBuilder
    func truthConflictRow(_ conflict: TruthConflict) -> some View {
        VStack(alignment: .leading, spacing: 6) {
            HStack(alignment: .top, spacing: 8) {
                Text(conflict.severity.uppercased())
                    .font(.caption2.monospacedDigit().weight(.semibold))
                    .padding(.horizontal, 6)
                    .padding(.vertical, 2)
                    .background(truthSeverityColor(conflict.severity).opacity(0.16))
                    .foregroundStyle(truthSeverityColor(conflict.severity))
                    .cornerRadius(4)
                Text(conflict.key)
                    .font(.body.weight(.semibold))
                    .fixedSize(horizontal: false, vertical: true)
                Spacer()
                Text(conflict.status)
                    .font(.caption2.weight(.semibold))
                    .padding(.horizontal, 6)
                    .padding(.vertical, 2)
                    .background(truthStatusColor(conflict.status).opacity(0.14))
                    .foregroundStyle(truthStatusColor(conflict.status))
                    .cornerRadius(4)
            }

            if !conflict.value.isEmpty {
                Text(conflict.value)
                    .font(.body)
                    .fixedSize(horizontal: false, vertical: true)
            }
            if !conflict.evidence.isEmpty {
                Text(conflict.evidence)
                    .font(.caption)
                    .foregroundStyle(.secondary)
                    .fixedSize(horizontal: false, vertical: true)
            }

            HStack(spacing: 8) {
                if !conflict.source.isEmpty {
                    Label(conflict.source, systemImage: "doc.text")
                }
                if !conflict.chapters.isEmpty {
                    Label(chapterList(conflict.chapters), systemImage: "number")
                }
            }
            .font(.caption2)
            .foregroundStyle(.secondary)
        }
        .padding(10)
        .frame(maxWidth: .infinity, alignment: .leading)
        .background(truthSeverityColor(conflict.severity).opacity(conflict.status == "resolved" ? 0.035 : 0.055))
        .overlay(RoundedRectangle(cornerRadius: 6).stroke(truthSeverityColor(conflict.severity).opacity(conflict.status == "resolved" ? 0.12 : 0.26)))
        .cornerRadius(6)
    }

    @ViewBuilder
    var truthChapterSection: some View {
        VStack(alignment: .leading, spacing: 8) {
            HStack {
                Label("章节事实摘要", systemImage: "list.bullet.rectangle")
                    .font(.headline)
                Spacer()
                Text("\(model.truthArchive.chapters.count) 章")
                    .font(.caption.weight(.semibold))
                    .foregroundStyle(.secondary)
            }

            if model.truthArchive.chapters.isEmpty {
                Text("（暂无章节摘要）")
                    .foregroundStyle(.secondary)
            } else {
                VStack(alignment: .leading, spacing: 8) {
                    ForEach(model.sortedTruthChapterKeys, id: \.self) { key in
                        if let chapter = model.truthArchive.chapters[key] {
                            truthChapterRow(id: key, chapter: chapter)
                        }
                    }
                }
            }
        }
        .frame(maxWidth: .infinity, alignment: .leading)
    }

    @ViewBuilder
    func truthChapterRow(id: String, chapter: TruthChapter) -> some View {
        VStack(alignment: .leading, spacing: 6) {
            HStack(spacing: 8) {
                Text("第 \(id) 章")
                    .font(.body.weight(.semibold))
                Text(chapter.title.isEmpty ? "未命名" : chapter.title)
                    .foregroundStyle(.secondary)
                    .lineLimit(1)
                Spacer()
                if !chapter.source.isEmpty {
                    Text(chapter.source)
                        .font(.caption2)
                        .foregroundStyle(.secondary)
                }
            }

            HStack(alignment: .top, spacing: 12) {
                truthMiniField("POV", chapter.pov)
                truthMiniField("时间", chapter.timeAnchor)
                truthMiniField("地点", chapter.location)
            }

            if !chapter.exitState.isEmpty {
                Text(chapter.exitState)
                    .font(.caption)
                    .foregroundStyle(.secondary)
                    .fixedSize(horizontal: false, vertical: true)
            }
        }
        .padding(10)
        .frame(maxWidth: .infinity, alignment: .leading)
        .background(Color.primary.opacity(0.045))
        .overlay(RoundedRectangle(cornerRadius: 6).stroke(Theme.hairline))
        .cornerRadius(6)
    }

    @ViewBuilder
    func truthMiniField(_ title: String, _ value: String) -> some View {
        VStack(alignment: .leading, spacing: 2) {
            Text(title)
                .font(.caption2.weight(.semibold))
                .foregroundStyle(.secondary)
            Text(value.isEmpty ? "—" : value)
                .font(.caption)
                .lineLimit(2)
        }
        .frame(maxWidth: .infinity, alignment: .leading)
    }

    @ViewBuilder
    var truthFactSection: some View {
        VStack(alignment: .leading, spacing: 8) {
            HStack {
                Label("事实档案", systemImage: "tray.full")
                    .font(.headline)
                Spacer()
                Text("显示前 \(min(model.sortedTruthFacts.count, 120)) / \(model.sortedTruthFacts.count)")
                    .font(.caption.weight(.semibold))
                    .foregroundStyle(.secondary)
            }

            if model.truthArchive.facts.isEmpty {
                Text("（暂无事实记录）")
                    .foregroundStyle(.secondary)
            } else {
                VStack(alignment: .leading, spacing: 6) {
                    ForEach(Array(model.sortedTruthFacts.prefix(120))) { fact in
                        truthFactRow(fact)
                    }
                }
            }
        }
        .frame(maxWidth: .infinity, alignment: .leading)
    }

    @ViewBuilder
    func truthFactRow(_ fact: TruthFact) -> some View {
        VStack(alignment: .leading, spacing: 4) {
            HStack(alignment: .top, spacing: 8) {
                Text(fact.category)
                    .font(.caption2.weight(.semibold))
                    .padding(.horizontal, 6)
                    .padding(.vertical, 2)
                    .background(Theme.accent.opacity(0.12))
                    .foregroundStyle(Theme.accent)
                    .cornerRadius(4)
                Text(fact.key)
                    .font(.body.weight(.semibold))
                Spacer()
                if !fact.chapters.isEmpty {
                    Text(chapterList(fact.chapters))
                        .font(.caption2)
                        .foregroundStyle(.secondary)
                }
            }
            if !fact.value.isEmpty {
                Text(fact.value)
                    .font(.body)
                    .fixedSize(horizontal: false, vertical: true)
            }
            if !fact.evidence.isEmpty || !fact.source.isEmpty {
                Text([fact.source, fact.evidence].filter { !$0.isEmpty }.joined(separator: " · "))
                    .font(.caption)
                    .foregroundStyle(.secondary)
                    .fixedSize(horizontal: false, vertical: true)
            }
        }
        .padding(8)
        .frame(maxWidth: .infinity, alignment: .leading)
        .background(Color.primary.opacity(0.035))
        .overlay(RoundedRectangle(cornerRadius: 6).stroke(Theme.hairline))
        .cornerRadius(6)
    }

    @ViewBuilder
    var chapterListView: some View {
        VStack(alignment: .leading, spacing: 12) {
            if model.chapterGateBlocked {
                gateBlockControls
            }
            if model.chapters.isEmpty {
                VStack(spacing: 12) {
                    Text("还没有章节队列")
                        .foregroundStyle(.secondary)
                    if !model.outlineText.isEmpty {
                        Button("从大纲初始化章节") {
                            model.initChaptersFromOutline()
                        }
                        .buttonStyle(.borderedProminent)
                    }
                }
                .frame(maxWidth: .infinity, maxHeight: .infinity)
            } else {
                HStack {
                    Text("共 \(model.chapters.count) 章")
                        .font(.headline)
                    Spacer()
                    Button {
                        model.batchGenerateDraftChapters()
                    } label: {
                        HStack(spacing: 4) {
                            if model.l3BatchRunning {
                                ProgressView().controlSize(.small)
                            }
                            Text("批量生成草稿")
                        }
                    }
                    .disabled(model.running || !model.chapterGateOpen || model.chapters.allSatisfy { $0.status != .pending })

                    Button {
                        model.batchExpandChapters()
                    } label: {
                        HStack(spacing: 4) {
                            if model.l4BatchRunning {
                                ProgressView().controlSize(.small)
                            }
                            Text("批量L4扩容")
                        }
                    }
                    .disabled(model.running || !model.chapterGateOpen || model.l4ExpandCandidates.isEmpty)

                    Button {
                        model.batchFixChapters()
                    } label: {
                        HStack(spacing: 4) {
                            if model.l5FixBatchRunning {
                                ProgressView().controlSize(.small)
                            }
                            Text("批量返工候选")
                        }
                    }
                    .disabled(model.running || !model.chapterGateOpen || model.l5FixCandidates.isEmpty)

                    Button {
                        model.batchReviewChapters()
                        selectedTab = 4
                    } label: {
                        HStack(spacing: 4) {
                            if model.l5BatchRunning {
                                ProgressView().controlSize(.small)
                            }
                            Text("批量L5质检")
                        }
                    }
                    .buttonStyle(.borderedProminent)
                    .disabled(model.running || !model.chapterGateOpen || !model.allChaptersL3Done || model.l5ReviewCandidates.isEmpty)

                    Button {
                        model.batchPolishChapters()
                        selectedTab = 4
                    } label: {
                        HStack(spacing: 4) {
                            if model.l6BatchRunning {
                                ProgressView().controlSize(.small)
                            }
                            Text("批量L6候选")
                        }
                    }
                    .disabled(model.running || !model.chapterGateOpen || !model.allChaptersL5Passed || model.l6PolishCandidates.isEmpty)
                    .keyboardShortcut("6", modifiers: [.command, .shift])
                }
                .padding(.bottom, 4)

                HStack(alignment: .top, spacing: 8) {
                    Image(systemName: model.allChaptersL3Done ? "checkmark.seal.fill" : "lock.fill")
                        .foregroundStyle(model.allChaptersL3Done ? .green : .orange)
                    Text(model.l5GateMessage)
                        .font(.caption)
                        .foregroundStyle(.secondary)
                        .fixedSize(horizontal: false, vertical: true)
                }
                .padding(8)
                .background(Color.primary.opacity(0.045))
                .overlay(RoundedRectangle(cornerRadius: 6).stroke(Theme.hairline))
                .cornerRadius(6)

                ForEach(model.chapters) { ch in
                    HStack(spacing: 12) {
                        VStack(alignment: .leading, spacing: 4) {
                            HStack {
                                Text("第 \(ch.id) 章")
                                    .font(.body.weight(.semibold))
                                Text(ch.title)
                                    .font(.body)
                                    .foregroundStyle(.secondary)
                            }
                            Text(ch.task)
                                .font(.caption)
                                .foregroundStyle(.secondary)
                                .lineLimit(1)
                        }
                        Spacer()
                        Text(ch.status.rawValue)
                            .font(.caption)
                            .padding(.horizontal, 6)
                            .padding(.vertical, 2)
                            .background(statusColor(ch.status).opacity(0.2))
                            .foregroundStyle(statusColor(ch.status))
                            .cornerRadius(4)

                        if model.hasL5Review(ch) {
                            Button("报告") {
                                model.loadL5Review(ch)
                                selectedTab = 4
                            }
                            .controlSize(.small)
                        }

                        if ch.status == .pending {
                            Button("写草稿") {
                                model.generateChapterDraft(ch)
                            }
                            .controlSize(.small)
                            .disabled(model.running || !model.chapterGateOpen)
                        } else if ch.status == .draftDone {
                            Button("扩容") {
                                model.generateChapterExpanded(ch)
                            }
                            .controlSize(.small)
                            .disabled(model.running || !model.chapterGateOpen)
                        } else if ch.status == .expandDone {
                            Button("L5质检") {
                                model.reviewChapter(ch)
                                selectedTab = 4
                            }
                            .controlSize(.small)
                            .disabled(model.running || !model.chapterGateOpen || !model.allChaptersL3Done)
                        } else if ch.status == .needsFix {
                            Button("返工") {
                                model.fixChapter(ch)
                            }
                            .controlSize(.small)
                            .disabled(model.running || !model.chapterGateOpen)
                        } else if ch.status == .fixed {
                            Button("复审") {
                                model.reviewChapter(ch)
                                selectedTab = 4
                            }
                            .controlSize(.small)
                            .disabled(model.running || !model.chapterGateOpen || !model.allChaptersL3Done)
                        } else if ch.status == .reviewed {
                            Button("L6润色") {
                                model.polishChapter(ch)
                            }
                            .controlSize(.small)
                            .disabled(model.running || !model.chapterGateOpen)
                        }
                    }
                    .padding(8)
                    .background(Color.primary.opacity(0.05))
                    .cornerRadius(6)
                }

                l5ReviewDetailView
            }
        }
        .frame(maxWidth: .infinity, alignment: .leading)
    }

    @ViewBuilder
    var runLedgerView: some View {
        VStack(alignment: .leading, spacing: 16) {
            HStack(spacing: 10) {
                Label("运行 / 成本", systemImage: "chart.bar.doc.horizontal")
                    .font(.headline)
                Spacer()
                Button("暂停") {
                    model.pauseSchedulerRun()
                }
                .disabled(!model.schedulerCanPause)
                Button("继续/重试失败") {
                    model.resumeSchedulerRun()
                }
                .disabled(!model.schedulerCanResume)
                Button("刷新") {
                    model.refreshRunEvents()
                }
                .disabled(model.currentProject == nil)
            }

            HStack(alignment: .top, spacing: 10) {
                specMetric("事件", "\(model.runEvents.count) 条", icon: "list.bullet.clipboard")
                specMetric("失败/拦截", "\(model.failedRunEvents.count) 条", icon: "exclamationmark.triangle")
                specMetric("成本", String(format: "￥%.4f", model.runLedgerTotalCNY), icon: "yensign.circle")
                specMetric("耗时", String(format: "%.1fs", model.runLedgerElapsed), icon: "timer")
            }

            HStack(alignment: .firstTextBaseline, spacing: 8) {
                Label("预算上限", systemImage: "creditcard")
                    .font(.caption.weight(.semibold))
                    .foregroundStyle(.secondary)
                TextField("留空=不限", text: $model.schedulerBudgetLimitText)
                    .textFieldStyle(.roundedBorder)
                    .frame(width: 120)
                Text(model.schedulerBudgetHint)
                    .font(.caption)
                    .foregroundStyle(.secondary)
                    .fixedSize(horizontal: false, vertical: true)
                Spacer()
            }
            .padding(8)
            .background(Color.primary.opacity(0.04))
            .overlay(RoundedRectangle(cornerRadius: 6).stroke(Theme.hairline))
            .cornerRadius(6)

            VStack(alignment: .leading, spacing: 8) {
                Label("上下文 / 检查", systemImage: "doc.text.magnifyingglass")
                    .font(.headline)
                HStack(spacing: 8) {
                    Picker("目标", selection: Binding(
                        get: { model.contextPreviewTargetAction },
                        set: { model.contextPreviewTargetAction = $0 }
                    )) {
                        Text("L3草稿").tag("gen_chapter_draft")
                        Text("L4扩容").tag("gen_chapter_expanded")
                        Text("L5质检").tag("review_chapter")
                        Text("L5返工").tag("fix_chapter")
                        Text("L6润色").tag("polish_chapter")
                        Text("终检返修").tag("fix_final_repair_chapter")
                    }
                    .frame(width: 160)
                    TextField("章", text: $model.contextPreviewChapterText)
                        .textFieldStyle(.roundedBorder)
                        .frame(width: 70)
                    Button("生成预览") {
                        model.runContextPreview()
                    }
                    .disabled(model.currentProject == nil || model.contextPreviewRunning)
                    Button("运行检查") {
                        model.runCheckerReport()
                    }
                    .disabled(model.currentProject == nil || model.checkerReportRunning)
                    Spacer()
                }
                Text(model.contextPreviewText.isEmpty ? "（暂无 context_preview.md）" : model.contextPreviewText)
                    .font(.system(.caption, design: .monospaced))
                    .foregroundStyle(model.contextPreviewText.isEmpty ? .secondary : .primary)
                    .textSelection(.enabled)
                    .frame(maxWidth: .infinity, alignment: .leading)
                    .padding(8)
                    .background(Color.primary.opacity(0.035))
                    .overlay(RoundedRectangle(cornerRadius: 6).stroke(Theme.hairline))
                    .cornerRadius(6)
                Text(model.checkerReportText.isEmpty ? "（暂无 checker_report.md）" : model.checkerReportText)
                    .font(.system(.caption, design: .monospaced))
                    .foregroundStyle(model.checkerReportText.isEmpty ? .secondary : .primary)
                    .textSelection(.enabled)
                    .frame(maxWidth: .infinity, alignment: .leading)
                    .padding(8)
                    .background(Color.primary.opacity(0.035))
                    .overlay(RoundedRectangle(cornerRadius: 6).stroke(Theme.hairline))
                    .cornerRadius(6)
            }

            VStack(alignment: .leading, spacing: 8) {
                HStack(spacing: 8) {
                    Label("可恢复任务", systemImage: "arrow.clockwise.circle")
                        .font(.headline)
                    Spacer()
                    Button("归因报告") {
                        model.runBatchDiagnosisReport()
                    }
                    .controlSize(.small)
                    .disabled(model.currentProject == nil || model.batchDiagnosisRunning)
                }
                Text(model.schedulerSummaryText)
                    .font(.caption)
                    .foregroundStyle(.secondary)
                    .fixedSize(horizontal: false, vertical: true)
                VStack(alignment: .leading, spacing: 6) {
                    HStack(spacing: 8) {
                        Label("长任务心跳", systemImage: "waveform.path.ecg")
                            .font(.caption.weight(.semibold))
                            .foregroundStyle(model.schedulerHeartbeatIsStale ? .orange : .secondary)
                        Spacer()
                        if model.schedulerHeartbeatIsStale {
                            Text("可能卡住")
                                .font(.caption2.weight(.semibold))
                                .foregroundStyle(.orange)
                        }
                    }
                    Text(model.schedulerHeartbeatText)
                        .font(.caption)
                        .foregroundStyle(model.schedulerHeartbeatIsStale ? .orange : .secondary)
                        .fixedSize(horizontal: false, vertical: true)
                }
                .padding(8)
                .background(Color.primary.opacity(0.04))
                .overlay(RoundedRectangle(cornerRadius: 6).stroke(model.schedulerHeartbeatIsStale ? Color.orange.opacity(0.35) : Theme.hairline))
                .cornerRadius(6)
                if model.recentSchedulerTasks.isEmpty {
                    Text("（暂无 tasks.jsonl 记录）")
                        .foregroundStyle(.secondary)
                } else {
                    ForEach(model.recentSchedulerTasks.prefix(12)) { task in
                        schedulerTaskRow(task)
                    }
                }
                Text(model.batchDiagnosisText.isEmpty ? "（暂无 batch_diagnosis.md）" : model.batchDiagnosisText)
                    .font(.system(.caption, design: .monospaced))
                    .foregroundStyle(model.batchDiagnosisText.isEmpty ? .secondary : .primary)
                    .textSelection(.enabled)
                    .frame(maxWidth: .infinity, alignment: .leading)
                    .padding(8)
                    .background(Color.primary.opacity(0.035))
                    .overlay(RoundedRectangle(cornerRadius: 6).stroke(Theme.hairline))
                    .cornerRadius(6)
            }

            VStack(alignment: .leading, spacing: 8) {
                Label("按模型成本", systemImage: "cpu")
                    .font(.headline)
                if model.costByModelRows.isEmpty {
                    Text("（暂无成本事件）")
                        .foregroundStyle(.secondary)
                } else {
                    ForEach(Array(model.costByModelRows.prefix(12).enumerated()), id: \.offset) { _, row in
                        HStack(spacing: 8) {
                            Text(row.model)
                                .font(.body.monospaced())
                                .lineLimit(1)
                            Spacer()
                            Text("\(row.count) 次")
                                .font(.caption)
                                .foregroundStyle(.secondary)
                            Text(String(format: "￥%.4f", row.cny))
                                .font(.body.monospacedDigit().weight(.semibold))
                        }
                        .padding(8)
                        .background(Color.primary.opacity(0.04))
                        .overlay(RoundedRectangle(cornerRadius: 6).stroke(Theme.hairline))
                        .cornerRadius(6)
                    }
                }
            }

            VStack(alignment: .leading, spacing: 8) {
                Label("最近事件", systemImage: "clock.arrow.circlepath")
                    .font(.headline)
                if model.recentRunEvents.isEmpty {
                    Text("（暂无 events.jsonl 记录）")
                        .foregroundStyle(.secondary)
                } else {
                    ForEach(model.recentRunEvents) { event in
                        runEventRow(event)
                    }
                }
            }
        }
        .frame(maxWidth: .infinity, alignment: .leading)
    }

    @ViewBuilder
    func runEventRow(_ event: RunEvent) -> some View {
        VStack(alignment: .leading, spacing: 5) {
            HStack(spacing: 8) {
                Text(event.status)
                    .font(.caption2.weight(.semibold))
                    .padding(.horizontal, 6)
                    .padding(.vertical, 2)
                    .background(runStatusColor(event.status).opacity(0.16))
                    .foregroundStyle(runStatusColor(event.status))
                    .cornerRadius(4)
                Text(event.action)
                    .font(.body.weight(.semibold))
                if !event.stage.isEmpty {
                    Text(event.stage)
                        .font(.caption.monospaced())
                        .foregroundStyle(.secondary)
                }
                if !event.chapter.isEmpty {
                    Text("第 \(event.chapter) 章")
                        .font(.caption)
                        .foregroundStyle(.secondary)
                }
                Spacer()
                Text(String(format: "%.1fs", event.elapsed))
                    .font(.caption.monospacedDigit())
                    .foregroundStyle(.secondary)
                Text(String(format: "￥%.4f", event.cost?.cny ?? 0))
                    .font(.caption.monospacedDigit())
                    .foregroundStyle(event.pricingUnknown ? .orange : .secondary)
            }

            HStack(spacing: 8) {
                if !event.provider.isEmpty {
                    Label(event.provider, systemImage: "server.rack")
                }
                if !event.model.isEmpty {
                    Label(event.model, systemImage: "cpu")
                }
                if let wordCount = event.wordCount {
                    if let range = event.wordRange, range.min > 0 {
                        Label("\(wordCount) / \(range.min)-\(range.max)字", systemImage: "textformat.size")
                    } else {
                        Label("\(wordCount)字", systemImage: "textformat.size")
                    }
                }
                if !event.verdict.isEmpty {
                    Label(event.verdict, systemImage: "checklist")
                }
            }
            .font(.caption2)
            .foregroundStyle(.secondary)

            if event.fallbackUsed || !event.fallbackSummary.isEmpty {
                Label(event.fallbackSummary.isEmpty ? "已启用 provider fallback" : event.fallbackSummary,
                      systemImage: "arrow.triangle.2.circlepath")
                    .font(.caption)
                    .foregroundStyle(.orange)
                    .fixedSize(horizontal: false, vertical: true)
            }

            if !event.error.isEmpty {
                Text(event.error)
                    .font(.caption)
                    .foregroundStyle(.red)
                    .fixedSize(horizontal: false, vertical: true)
            }
        }
        .padding(8)
        .background(Color.primary.opacity(0.04))
        .overlay(RoundedRectangle(cornerRadius: 6).stroke(runStatusColor(event.status).opacity(event.status == "ok" ? 0.12 : 0.28)))
        .cornerRadius(6)
    }

    @ViewBuilder
    func schedulerTaskRow(_ task: SchedulerTaskItem) -> some View {
        VStack(alignment: .leading, spacing: 5) {
            HStack(spacing: 8) {
                Text(task.status)
                    .font(.caption2.weight(.semibold))
                    .padding(.horizontal, 6)
                    .padding(.vertical, 2)
                    .background(runStatusColor(task.status).opacity(0.16))
                    .foregroundStyle(runStatusColor(task.status))
                    .cornerRadius(4)
                Text(task.batchAction)
                    .font(.body.weight(.semibold))
                    .lineLimit(1)
                Text(task.stage)
                    .font(.caption.monospaced())
                    .foregroundStyle(.secondary)
                Text("第 \(task.chapterID) 章")
                    .font(.caption)
                    .foregroundStyle(.secondary)
                Spacer()
                Text(task.ts)
                    .font(.caption2)
                    .foregroundStyle(.secondary)
            }
            HStack(spacing: 8) {
                if !task.taskAction.isEmpty {
                    Label(task.taskAction, systemImage: "gearshape")
                }
                if !task.artifact.isEmpty {
                    Label(task.artifact, systemImage: "doc")
                }
            }
            .font(.caption2)
            .foregroundStyle(.secondary)
            if !task.error.isEmpty {
                Text(task.error)
                    .font(.caption)
                    .foregroundStyle(.red)
                    .fixedSize(horizontal: false, vertical: true)
            } else if !task.note.isEmpty {
                Text(task.note)
                    .font(.caption)
                    .foregroundStyle(.secondary)
                    .fixedSize(horizontal: false, vertical: true)
            }
        }
        .padding(8)
        .background(Color.primary.opacity(0.04))
        .overlay(RoundedRectangle(cornerRadius: 6).stroke(runStatusColor(task.status).opacity(0.22)))
        .cornerRadius(6)
    }

    func runStatusColor(_ status: String) -> Color {
        switch status {
        case "ok", "succeeded": return .green
        case "blocked", "pending", "running", "paused", "pause_requested", "budget_blocked": return .orange
        case "failed": return .red
        case "invalidated": return .purple
        default: return .secondary
        }
    }

    @ViewBuilder
    var settingsView: some View {
        VStack(alignment: .leading, spacing: 16) {
            HStack(alignment: .center, spacing: 10) {
                Label("Agent / API", systemImage: "gearshape.2")
                    .font(.headline)
                Spacer()
                Button("重新载入") {
                    model.loadEngineSettings()
                }
                .disabled(model.engineSettingsRunning)

                Button("保存设置") {
                    model.saveEngineSettings()
                }
                .buttonStyle(.borderedProminent)
                .disabled(model.engineSettingsRunning)

                Button {
                    model.pingEngineSettings()
                } label: {
                    HStack(spacing: 4) {
                        if model.engineSettingsRunning {
                            ProgressView().controlSize(.small)
                        }
                        Text("Ping")
                    }
                }
                .disabled(model.engineSettingsRunning)

                Button("检测全部API") {
                    model.probeAllEnabledProviders()
                }
                .disabled(model.engineSettingsRunning)
            }

            HStack(alignment: .top, spacing: 10) {
                specMetric("通道", "\(model.configuredModelOptions.count) 个模型", icon: "point.3.connected.trianglepath.dotted")
                specMetric("Provider", "\(model.apiProviderIDs.count) 个来源", icon: "server.rack")
                specMetric("Ping", model.enginePingText.isEmpty ? "未检测" : model.enginePingText, icon: "waveform.path.ecg")
            }

            Picker("", selection: $settingsSection) {
                Text("API总配置").tag(0)
                Text("角色Agent").tag(1)
            }
            .pickerStyle(.segmented)
            .frame(maxWidth: 360)

            if settingsSection == 0 {
                apiConfigSection
            } else {
                agentModelSection
            }
        }
        .frame(maxWidth: .infinity, alignment: .leading)
    }

    @ViewBuilder
    var apiConfigSection: some View {
        VStack(alignment: .leading, spacing: 12) {
            Card(title: "配置总览", icon: "rectangle.grid.2x2") {
                VStack(alignment: .leading, spacing: 10) {
                    Picker("默认 provider", selection: Binding(
                        get: { model.engineConfig.provider },
                        set: { model.engineConfig.provider = $0 }
                    )) {
                        ForEach(model.apiProviderIDs, id: \.self) { id in
                            Text(model.providerBinding(id).wrappedValue.label).tag(id)
                        }
                    }
                    .pickerStyle(.segmented)

                    Text("配置文件：\(model.engineConfigPath)")
                        .font(.caption2.monospaced())
                        .foregroundStyle(.secondary)
                        .textSelection(.enabled)
                }
            }

            ForEach(model.apiProviderIDs, id: \.self) { id in
                providerConfigCard(id)
            }

            Button {
                model.addNorthDipperProvider()
            } label: {
                Label("新增 NorthDipper Key 通道", systemImage: "plus.circle")
            }
            .buttonStyle(.bordered)

            if !model.providerProbeText.isEmpty {
                Card(title: "API 探测结果", icon: "checklist") {
                    Text(model.providerProbeText)
                        .font(.caption.monospaced())
                        .foregroundStyle(.secondary)
                        .textSelection(.enabled)
                        .frame(maxWidth: .infinity, alignment: .leading)
                }
            }
        }
    }

    @ViewBuilder
    func providerConfigCard(_ id: String) -> some View {
        let provider = model.providerBinding(id)
        let profile = provider.wrappedValue
        Card(title: profile.label, icon: providerIcon(profile)) {
            VStack(alignment: .leading, spacing: 10) {
                HStack(alignment: .center, spacing: 10) {
                    Toggle("启用", isOn: providerBoolBinding(provider, \.enabled))
                        .toggleStyle(.switch)
                    Picker("协议", selection: providerStringBinding(provider, \.kind)) {
                        Text("OpenAI").tag("openai")
                        Text("Regression").tag("regression")
                        Text("MLX").tag("mlx")
                    }
                    .labelsHidden()
                    .frame(width: 130)
                    if profile.freeLimited {
                        Text("免费额度有限")
                            .font(.caption.weight(.semibold))
                            .foregroundStyle(.orange)
                    }
                    Spacer()
                    Stepper(value: providerIntBinding(provider, \.timeout), in: 30...2400, step: 30) {
                        Text("\(profile.timeout)s")
                            .font(.caption.monospacedDigit())
                    }
                    .frame(width: 150)
                }

                HStack(alignment: .top, spacing: 10) {
                    labeledTextField("显示名称", text: providerStringBinding(provider, \.label))
                    labeledTextField("Base URL", text: providerStringBinding(provider, \.baseURL))
                    labeledTextField("默认模型", text: providerStringBinding(provider, \.defaultModel))
                }

                labeledTextField("模型清单（逗号或换行分隔）", text: providerStringBinding(provider, \.modelsText))
                labeledTextField("Keychain Service", text: providerStringBinding(provider, \.apiKeyService))

                if !["mlx", "regression"].contains(profile.kind) {
                    HStack(alignment: .bottom, spacing: 10) {
                        VStack(alignment: .leading, spacing: 4) {
                            Text("API Key")
                                .font(.caption.weight(.semibold))
                                .foregroundStyle(.secondary)
                            SecureField("只写入 macOS Keychain，不保存到配置文件", text: providerKeyDraftBinding(id))
                                .textFieldStyle(.roundedBorder)
                        }
                        Button("存入 Keychain") {
                            model.saveProviderKey(providerID: id, key: providerKeyDrafts[id] ?? "")
                            providerKeyDrafts[id] = ""
                        }
                        .disabled((providerKeyDrafts[id] ?? "").trimmingCharacters(in: .whitespacesAndNewlines).isEmpty)
                        Text(model.providerKeyStatuses[id] ?? "未检测")
                            .font(.caption.weight(.semibold))
                            .foregroundStyle((model.providerKeyStatuses[id] ?? "") == "已保存" ? .green : .orange)
                            .frame(width: 70, alignment: .trailing)
                    }
                }

                labeledTextField("备注", text: providerStringBinding(provider, \.note))
            }
        }
    }

    @ViewBuilder
    var agentModelSection: some View {
        let options = model.configuredModelOptions
        VStack(alignment: .leading, spacing: 12) {
            Card(title: "角色模型映射", icon: "person.2.wave.2") {
                VStack(alignment: .leading, spacing: 8) {
                    HStack(spacing: 8) {
                        Text("点击高速/均衡/高质会自动切到该档推荐模型；右侧下拉仍可手动覆盖。")
                            .font(.caption)
                            .foregroundStyle(.secondary)
                        Spacer()
                        Button("检测并全局最佳") { model.probeAndApplyBestTierToAllRoles() }
                            .controlSize(.small)
                            .disabled(model.engineSettingsRunning)
                        Button("全局高速") { model.applyTierToAllRoles("fast") }
                            .controlSize(.small)
                            .disabled(model.engineSettingsRunning)
                        Button("全局均衡") { model.applyTierToAllRoles("balanced") }
                            .controlSize(.small)
                            .disabled(model.engineSettingsRunning)
                        Button("全局高质") { model.applyTierToAllRoles("quality") }
                            .controlSize(.small)
                            .disabled(model.engineSettingsRunning)
                    }
                    ForEach(AgentRoleDescriptor.defaultRoles) { role in
                        agentRoleRow(role, options: options)
                    }
                }
            }
        }
    }

    @ViewBuilder
    func agentRoleRow(_ role: AgentRoleDescriptor, options: [ProviderModelOption]) -> some View {
        let setting = model.roleSetting(role.id)
        let shownOptions = roleModelOptions(current: setting.modelRef, options: options)
        let recommendedLabel = model.recommendedModelLabel(forTier: setting.tier, roleID: role.id)
        VStack(alignment: .leading, spacing: 6) {
            HStack(alignment: .center, spacing: 10) {
            VStack(alignment: .leading, spacing: 3) {
                Text(role.name)
                    .font(.body.weight(.semibold))
                Text("\(role.stage) · \(role.id)")
                    .font(.caption.monospaced())
                    .foregroundStyle(.secondary)
            }
            .frame(width: 170, alignment: .leading)

            HStack(spacing: 2) {
                tierSegmentButton("高速", tier: "fast", roleID: role.id, selected: setting.tier == "fast")
                tierSegmentButton("均衡", tier: "balanced", roleID: role.id, selected: setting.tier == "balanced")
                tierSegmentButton("高质", tier: "quality", roleID: role.id, selected: setting.tier == "quality")
            }
            .frame(width: 190)

            Picker("模型", selection: Binding(
                get: { model.roleSetting(role.id).modelRef },
                set: { model.setRoleModelRef(role.id, modelRef: $0) }
            )) {
                ForEach(shownOptions) { option in
                    Text(option.label).tag(option.id)
                }
            }
            .frame(minWidth: 260)
            }

            Text("当前档推荐：\(recommendedLabel)")
                .font(.caption2)
                .foregroundStyle(.secondary)
                .padding(.leading, 180)
        }
        .padding(8)
        .background(Color.primary.opacity(0.045))
        .cornerRadius(6)
    }

    @ViewBuilder
    func tierSegmentButton(_ label: String, tier: String, roleID: String, selected: Bool) -> some View {
        Button {
            model.setRoleTier(roleID, tier: tier)
        } label: {
            Text(label)
                .font(.caption.weight(.semibold))
                .frame(maxWidth: .infinity)
                .padding(.vertical, 6)
                .background(selected ? Theme.accent.opacity(0.18) : Color.primary.opacity(0.055))
                .foregroundStyle(selected ? Theme.accent : .secondary)
        }
        .buttonStyle(.plain)
        .overlay(RoundedRectangle(cornerRadius: 5).stroke(selected ? Theme.accent.opacity(0.35) : Theme.hairline))
    }

    @ViewBuilder
    func labeledTextField(_ title: String, text: Binding<String>) -> some View {
        VStack(alignment: .leading, spacing: 4) {
            Text(title)
                .font(.caption.weight(.semibold))
                .foregroundStyle(.secondary)
            TextField(title, text: text)
                .textFieldStyle(.roundedBorder)
                .font(.system(.body, design: .monospaced))
        }
    }

    private func providerStringBinding(_ provider: Binding<EngineProviderProfile>, _ keyPath: WritableKeyPath<EngineProviderProfile, String>) -> Binding<String> {
        Binding(
            get: { provider.wrappedValue[keyPath: keyPath] },
            set: { value in
                var profile = provider.wrappedValue
                profile[keyPath: keyPath] = value
                provider.wrappedValue = profile
            }
        )
    }

    private func providerBoolBinding(_ provider: Binding<EngineProviderProfile>, _ keyPath: WritableKeyPath<EngineProviderProfile, Bool>) -> Binding<Bool> {
        Binding(
            get: { provider.wrappedValue[keyPath: keyPath] },
            set: { value in
                var profile = provider.wrappedValue
                profile[keyPath: keyPath] = value
                provider.wrappedValue = profile
            }
        )
    }

    private func providerIntBinding(_ provider: Binding<EngineProviderProfile>, _ keyPath: WritableKeyPath<EngineProviderProfile, Int>) -> Binding<Int> {
        Binding(
            get: { provider.wrappedValue[keyPath: keyPath] },
            set: { value in
                var profile = provider.wrappedValue
                profile[keyPath: keyPath] = value
                provider.wrappedValue = profile
            }
        )
    }

    private func providerKeyDraftBinding(_ id: String) -> Binding<String> {
        Binding(
            get: { providerKeyDrafts[id] ?? "" },
            set: { providerKeyDrafts[id] = $0 }
        )
    }

    private func providerIcon(_ profile: EngineProviderProfile) -> String {
        switch profile.kind {
        case "regression": return "checklist"
        case "mlx": return "desktopcomputer"
        default: return profile.freeLimited ? "giftcard" : "server.rack"
        }
    }

    private func roleModelOptions(current: String, options: [ProviderModelOption]) -> [ProviderModelOption] {
        if current.isEmpty || options.contains(where: { $0.id == current }) {
            return options
        }
        return [ProviderModelOption(id: current, label: "\(current)-未启用")] + options
    }

    @ViewBuilder
    var l5ReviewDetailView: some View {
        VStack(alignment: .leading, spacing: 8) {
            HStack {
                Text("L5 质检报告")
                    .font(.headline)
                Spacer()
                if let id = model.selectedL5ReviewChapterID {
                    Text("第 \(id) 章")
                        .font(.caption.weight(.semibold))
                        .foregroundStyle(.secondary)
                }
            }
            Text(model.l5ReviewText.isEmpty ? "选择一章的「报告」，或批量质检后查看最新报告。" : model.l5ReviewText)
                .font(.system(.body, design: .monospaced))
                .textSelection(.enabled)
                .padding(10)
                .frame(maxWidth: .infinity, alignment: .leading)
                .background(Color.primary.opacity(0.045))
                .overlay(RoundedRectangle(cornerRadius: 6).stroke(Theme.hairline))
                .cornerRadius(6)

            chapterCandidateView
        }
        .padding(.top, 8)
        .frame(maxWidth: .infinity, alignment: .leading)
    }

    @ViewBuilder
    var chapterCandidateView: some View {
        if model.chapterCandidateChapterID != nil || !model.chapterCandidateItems.isEmpty {
            VStack(alignment: .leading, spacing: 8) {
                HStack(spacing: 8) {
                    Label("章节候选稿", systemImage: "doc.on.doc")
                        .font(.headline)
                    if let chapterID = model.chapterCandidateChapterID {
                        Text("第 \(chapterID) 章 · \(model.chapterCandidateStage)")
                            .font(.caption.weight(.semibold))
                            .foregroundStyle(Theme.accent)
                    } else {
                        Text("请选择一条候选查看 diff")
                            .font(.caption.weight(.semibold))
                            .foregroundStyle(.secondary)
                    }
                    Spacer()
                    Button("刷新") {
                        model.refreshChapterCandidates()
                    }
                    .disabled(model.running)
                }

                if !model.chapterCandidateItems.isEmpty {
                    VStack(alignment: .leading, spacing: 6) {
                        ForEach(model.chapterCandidateItems.prefix(12)) { item in
                            HStack(spacing: 8) {
                                Text(item.summary)
                                    .font(.caption)
                                    .lineLimit(1)
                                Text(item.checkerBadge)
                                    .font(.caption2.weight(.semibold))
                                    .foregroundStyle(item.checkerBlocking ? .red : .secondary)
                                    .lineLimit(1)
                                Spacer()
                                Text(item.ts)
                                    .font(.caption2)
                                    .foregroundStyle(.secondary)
                                Button(model.chapterCandidatePath == item.path ? "正在查看" : "查看") {
                                    model.selectChapterCandidate(item)
                                }
                                .controlSize(.small)
                                .disabled(model.running)
                            }
                            .padding(6)
                            .background(model.chapterCandidatePath == item.path ? Theme.accent.opacity(0.12) : Color.primary.opacity(0.04))
                            .overlay(RoundedRectangle(cornerRadius: 6).stroke(model.chapterCandidatePath == item.path ? Theme.accent.opacity(0.28) : Theme.hairline))
                            .cornerRadius(6)
                        }
                    }
                }

                if model.chapterCandidateChapterID != nil {
                    HStack(spacing: 8) {
                        if !model.chapterCandidateSummary.isEmpty {
                            Text(model.chapterCandidateSummary)
                                .font(.caption)
                                .foregroundStyle(.secondary)
                        }
                        Spacer()
                        Button("拒绝") {
                            model.rejectChapterCandidate()
                        }
                        .disabled(model.running)
                        Button("接受候选") {
                            model.acceptChapterCandidate()
                        }
                        .buttonStyle(.borderedProminent)
                        .disabled(model.running || model.chapterCandidateText.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty)
                    }
                    if !model.chapterCandidatePath.isEmpty {
                        Text(model.chapterCandidatePath)
                            .font(.caption2)
                            .foregroundStyle(.secondary)
                            .lineLimit(1)
                            .truncationMode(.middle)
                            .textSelection(.enabled)
                    }

                    Text(model.chapterCandidateDiffText.isEmpty ? "（没有 diff，可直接查看候选稿文件）" : model.chapterCandidateDiffText)
                        .font(.system(.caption, design: .monospaced))
                        .textSelection(.enabled)
                        .padding(10)
                        .frame(maxWidth: .infinity, minHeight: 120, alignment: .topLeading)
                        .background(Color.primary.opacity(0.045))
                        .overlay(RoundedRectangle(cornerRadius: 6).stroke(Theme.accent.opacity(0.35)))
                        .cornerRadius(6)
                }
            }
            .padding(10)
            .background(Theme.accent.opacity(0.08))
            .overlay(RoundedRectangle(cornerRadius: 6).stroke(Theme.accent.opacity(0.30)))
            .cornerRadius(6)
        }
    }

    @ViewBuilder
    var gateBlockControls: some View {
        Card(title: model.structureGateSpecMismatch ? "规格失效" : "流程拦截", icon: "exclamationmark.octagon.fill") {
            Text(model.chapterGateBlockMessage)
                .font(.caption)
                .foregroundStyle(.red)
            HStack(spacing: 8) {
                Button(model.structureGateSpecMismatch ? "查看规格" :
                       (model.beatsMissingForChaptering ?
                        (model.beatsRunning ? (model.beatsPauseRequested ? "正在暂停" : "本批后暂停") : (model.beatsPartial ? "继续自动生成" : "自动生成节拍")) :
                        "改大纲")) {
                    if model.structureGateSpecMismatch {
                        selectedTab = 0
                    } else if model.beatsMissingForChaptering {
                        selectedTab = 8
                        if model.beatsRunning {
                            model.pauseBeatsGeneration()
                        } else {
                            model.generateBeats()
                        }
                    } else {
                        selectedTab = 3
                        model.reviseOutlineAndReview()
                    }
                }
                .disabled((model.running && !model.beatsRunning) || model.beatsPauseRequested ||
                          (!model.structureGateSpecMismatch && !model.beatsMissingForChaptering && model.outlineText.isEmpty))

                Button("人工放行") {
                    model.overrideStructureGate()
                }
                .buttonStyle(.borderedProminent)
                .disabled(model.running || model.beatsMissingForChaptering)
            }
        }
    }

    func truthSeverityColor(_ severity: String) -> Color {
        switch severity.uppercased() {
        case "P0": return .red
        case "P1": return .orange
        case "P2": return .yellow
        case "P3": return .blue
        default: return .secondary
        }
    }

    func truthStatusColor(_ status: String) -> Color {
        switch status.lowercased() {
        case "resolved": return .green
        case "ignored", "waived": return .orange
        default: return .red
        }
    }

    func foreshadowingStatusColor(_ status: String) -> Color {
        switch status.lowercased() {
        case "planned": return .blue
        case "seeded", "advanced": return .orange
        case "paid_off": return .green
        case "overdue": return .red
        case "dropped": return .secondary
        default: return .blue
        }
    }

    func chapterList(_ ids: [Int]) -> String {
        let sorted = ids.sorted()
        let head = sorted.prefix(8).map { "第 \($0) 章" }.joined(separator: "、")
        return sorted.count > 8 ? head + "…" : head
    }

    func statusColor(_ s: ChapterStatus) -> Color {
        switch s {
        case .pending: return .gray
        case .draftDone: return .orange
        case .expandDone: return .green
        case .needsFix: return .red
        case .reviewed: return .blue
        case .fixed: return .purple
        case .polished: return .mint
        }
    }

}
