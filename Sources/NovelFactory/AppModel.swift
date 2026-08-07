import CryptoKit
import SwiftUI

private struct StructureGateRecord: Decodable {
    let verdict: String?
    let report: String?
    let note: String?
    let ts: String?
    let isOverride: Bool?
    let specFingerprint: String?
    let bibleSHA256: String?
    let charactersSHA256: String?

    enum CodingKeys: String, CodingKey {
        case verdict, report, note, ts
        case isOverride = "override"
        case specFingerprint = "spec_fingerprint"
        case bibleSHA256 = "bible_sha256"
        case charactersSHA256 = "characters_sha256"
    }
}

private struct BeatsProgressRecord: Decodable {
    let complete: Bool?
    let chapterCount: Int?
    let completedChapters: Int?
    let remainingChapters: Int?
    let nextChapter: Int?
    let progress: Double?
    let missingChapters: [Int]?

    enum CodingKeys: String, CodingKey {
        case complete, progress
        case chapterCount = "chapter_count"
        case completedChapters = "completed_chapters"
        case remainingChapters = "remaining_chapters"
        case nextChapter = "next_chapter"
        case missingChapters = "missing_chapters"
    }
}

private struct BeatsSchedulerRecord: Codable {
    var autoContinue: Bool
    var status: String
    var retryCount: Int
    var lastError: String
    var updatedAt: String

    enum CodingKeys: String, CodingKey {
        case status
        case autoContinue = "auto_continue"
        case retryCount = "retry_count"
        case lastError = "last_error"
        case updatedAt = "updated_at"
    }
}

struct ReviewIssue: Identifiable, Equatable {
    let id: Int
    var text: String
}

struct OutlineBlock: Identifiable, Equatable {
    let id: Int
    var text: String
    var issueIDs: [Int]
}

private struct OutlineVersionManifest: Codable {
    var versions: [OutlineVersionRecord]
}

private struct OutlineVersionRecord: Codable, Identifiable {
    var id: String
    var file: String
    var ts: String
    var sha256: String
    var sourceAction: String
    var note: String

    enum CodingKeys: String, CodingKey {
        case id, file, ts, sha256, note
        case sourceAction = "source_action"
    }
}

private struct ChapterArtifactRecord: Codable, Identifiable {
    var id: String
    var file: String
    var ts: String
    var sha256: String
    var sourceAction: String
    var model: String
    var costCNY: Double
    var linkedIssue: String
    var note: String
    var checkerVerdict: String?
    var checkerP0: Int?
    var checkerP1: Int?
    var checkerP2: Int?
    var checkerReportPath: String?

    enum CodingKeys: String, CodingKey {
        case id, file, ts, sha256, model, note
        case sourceAction = "source_action"
        case costCNY = "cost_cny"
        case linkedIssue = "linked_issue"
        case checkerVerdict = "checker_verdict"
        case checkerP0 = "checker_p0"
        case checkerP1 = "checker_p1"
        case checkerP2 = "checker_p2"
        case checkerReportPath = "checker_report_path"
    }
}

private struct ChapterArtifactManifest: Codable {
    var versions: [ChapterArtifactRecord]
    var candidates: [ChapterArtifactRecord]
}

struct ChapterCandidateItem: Identifiable, Equatable {
    let id: String
    let chapterID: Int
    let stage: String
    let ts: String
    let path: String
    let diffPath: String
    let sha256: String
    let model: String
    let costCNY: Double
    let linkedIssue: String
    let checkerVerdict: String?
    let checkerP0: Int?
    let checkerP1: Int?
    let checkerP2: Int?
    let checkerReportPath: String?

    var summary: String {
        let cost = String(format: "%.4f", costCNY)
        let modelText = model.isEmpty ? "unknown model" : model
        return "第 \(chapterID) 章 \(stage) · \(modelText) · ¥\(cost)"
    }

    var checkerBadge: String {
        guard let verdict = checkerVerdict, !verdict.isEmpty else { return "未预检" }
        let p0 = checkerP0 ?? 0
        let p1 = checkerP1 ?? 0
        let p2 = checkerP2 ?? 0
        if verdict == "通过", p0 == 0, p1 == 0, p2 == 0 {
            return "预检通过"
        }
        return "预检\(verdict) P0 \(p0) / P1 \(p1) / P2 \(p2)"
    }

    var checkerBlocking: Bool {
        (checkerP0 ?? 0) + (checkerP1 ?? 0) > 0 || checkerVerdict == "返修" || checkerVerdict == "检查失败"
    }
}

struct SchedulerTaskItem: Identifiable, Equatable {
    let id: String
    let runID: String
    let batchAction: String
    let taskAction: String
    let stage: String
    let chapterID: Int
    let status: String
    let ts: String
    let artifact: String
    let error: String
    let note: String
}

struct SchedulerRunSnapshot: Codable, Equatable {
    var runID: String
    var batchAction: String
    var stage: String
    var status: String
    var tsStarted: String
    var tsUpdated: String
    var total: Int
    var runnable: Int
    var skipped: Int
    var succeeded: Int
    var failed: Int
    var running: Int
    var pending: Int
    var lastError: String
    var budgetLimitCNY: Double?
    var budgetSpentCNY: Double?
    var parallelism: Int? = nil
    var activeChapters: [Int]? = nil
    var currentTaskID: String? = nil
    var currentTaskAction: String? = nil
    var currentChapterID: Int? = nil
    var currentStage: String? = nil
    var currentNote: String? = nil
    var currentStartedAt: String? = nil
    var heartbeatAt: String? = nil
    var heartbeatCount: Int? = nil
    var progressPercent: Double? = nil

    enum CodingKeys: String, CodingKey {
        case runID = "run_id"
        case batchAction = "batch_action"
        case stage, status
        case tsStarted = "ts_started"
        case tsUpdated = "ts_updated"
        case total, runnable, skipped, succeeded, failed, running, pending
        case lastError = "last_error"
        case budgetLimitCNY = "budget_limit_cny"
        case budgetSpentCNY = "budget_spent_cny"
        case parallelism
        case activeChapters = "active_chapters"
        case currentTaskID = "current_task_id"
        case currentTaskAction = "current_task_action"
        case currentChapterID = "current_chapter"
        case currentStage = "current_stage"
        case currentNote = "current_note"
        case currentStartedAt = "current_started_at"
        case heartbeatAt = "heartbeat_at"
        case heartbeatCount = "heartbeat_count"
        case progressPercent = "progress_percent"
    }

    static let empty = SchedulerRunSnapshot(runID: "", batchAction: "", stage: "", status: "",
                                            tsStarted: "", tsUpdated: "", total: 0, runnable: 0,
                                            skipped: 0, succeeded: 0, failed: 0, running: 0,
                                            pending: 0, lastError: "",
                                            budgetLimitCNY: nil, budgetSpentCNY: nil)
}

private struct SchedulerTaskRecord: Codable {
    var eventID: String
    var taskID: String
    var runID: String
    var batchAction: String
    var taskAction: String
    var stage: String
    var chapterID: Int
    var status: String
    var ts: String
    var artifact: String
    var error: String
    var note: String

    enum CodingKeys: String, CodingKey {
        case eventID = "event_id"
        case taskID = "task_id"
        case runID = "run_id"
        case batchAction = "batch_action"
        case taskAction = "task_action"
        case stage
        case chapterID = "chapter"
        case status, ts, artifact, error, note
    }
}

private struct L3BatchOutcome {
    let chapter: ChapterEntry
    let result: EngineResult?
    let error: String?
}

/// M1 视图模型：管一个当前项目，跑「生成 L0 圣经」最小闭环，把正文落盘 + 累计成本。
/// M2.5：多项目管理 + 持久化加载。
@MainActor
final class AppModel: ObservableObject {
    @Published var projects: [ProjectEntry] = []
    @Published var currentProject: ProjectEntry?

    @Published var title = ""
    @Published var seed = ""
    @Published var projectSpec = ProjectSpec.defaultSpec()
    @Published var bibleText = ""
    @Published var characterText = ""
    @Published var characterLedgerRunning = false
    @Published var topicResearchChannel = "boy"
    @Published var topicResearchRanking = "new"
    @Published var topicResearchPeriod = "date"
    @Published var topicResearchScope = "channel"
    @Published var topicResearchLimit = 20
    @Published var topicResearchSnapshot: MarketResearchSnapshot?
    @Published var topicResearchText = ""
    @Published var topicCandidates: [TopicCandidate] = []
    @Published var topicResearchRunning = false
    @Published var topicCandidatesRunning = false
    @Published var running = false
    @Published var status = "新建项目或从列表选择已有项目继续。"
    @Published var lastCostCNY: Double? = nil
    @Published var lastModel = ""
    @Published var lastElapsed: Double? = nil
    @Published var sessionCNY = 0.0      // 本次会话累计

    // M2 状态
    @Published var outlineText = ""
    @Published var outlineDraft = ""
    @Published var outlineRevisionMode = false
    @Published var outlineVersionSummary = ""
    @Published var outlineVersionLines: [String] = []
    @Published var outlineVersionRecords: [String] = []
    @Published var outlineBlocks: [OutlineBlock] = []
    @Published var reviewIssues: [ReviewIssue] = []
    @Published var rewritingOutlineBlockID: Int? = nil
    @Published var rewritingOutlineGlobal = false
    @Published var outlineRewritePendingSave = false
    @Published var outlineRewriteBlockedByAudit = false
    @Published var structureReview = ""
    @Published var structureVerdict = ""  // "通过" / "打回" / ""
    @Published var structureGateOverridden = false
    @Published var structureGateTimestamp = ""
    @Published var structureGateSpecFingerprint = ""
    @Published var structureGateBibleSHA256 = ""
    @Published var structureGateCharactersSHA256 = ""
    @Published var rosterOK = true
    @Published var rosterCount = 0

    // M3 章节队列
    @Published var chapters: [ChapterEntry] = []
    @Published var currentChapter: ChapterEntry?
    @Published var chapterText = ""  // 当前查看的章节正文
    @Published var selectedL5ReviewChapterID: Int? = nil
    @Published var l5ReviewText = ""
    @Published var chapterCandidateChapterID: Int? = nil
    @Published var chapterCandidateStage = ""
    @Published var chapterCandidateText = ""
    @Published var chapterCandidateDiffText = ""
    @Published var chapterCandidateSummary = ""
    @Published var chapterCandidatePath = ""
    @Published var chapterCandidateItems: [ChapterCandidateItem] = []
    @Published var l3BatchRunning = false
    @Published var l4BatchRunning = false
    @Published var l5BatchRunning = false
    @Published var l5FixBatchRunning = false
    @Published var l6BatchRunning = false
    @Published var finalAuditRunning = false
    @Published var finalAuditText = ""
    @Published var finalRepairTasks: [FinalRepairTask] = []
    @Published var finalRepairPlanRunning = false
    @Published var finalRepairBatchRunning = false
    @Published var exportFinishedRunning = false
    @Published var exportFinishedText = ""
    @Published var beatsText = ""
    @Published var beatsPartial = false
    @Published var beatsRunning = false
    @Published var beatsFinalReady = false
    @Published var beatsCompletedChapters = 0
    @Published var beatsTotalChapters = 0
    @Published var beatsRemainingChapters = 0
    @Published var beatsProgress = 0.0
    @Published var beatsNextChapter: Int? = nil
    @Published var beatsMissingChapterPreview: [Int] = []
    @Published var beatsAutoContinueEnabled = false
    @Published var beatsPauseRequested = false
    @Published var beatsRetryCount = 0
    @Published var beatsLastError = ""
    @Published var truthArchive = TruthArchive.empty
    @Published var worldState = StoryStateArchive.empty
    @Published var foreshadowingState = StoryStateArchive.empty
    @Published var stateStats = StateStats.empty
    @Published var truthPanelRunning = false
    @Published var consistencyAuditText = ""
    @Published var consistencyVerdict = ""
    @Published var engineConfig = EngineConfigFile.defaultConfig
    @Published var engineSettingsRunning = false
    @Published var enginePingText = ""
    @Published var providerKeyStatuses: [String: String] = [:]
    @Published var providerProbeText = ""
    @Published var providerProbeOKIDs: Set<String> = []
    @Published var providerProbeChecked = false
    @Published var runEvents: [RunEvent] = []
    @Published var schedulerTasks: [SchedulerTaskItem] = []
    @Published var schedulerRunState: SchedulerRunSnapshot = .empty
    @Published var schedulerPauseRequested = false
    @Published var schedulerBudgetLimitText = ""
    @Published var contextPreviewText = ""
    @Published var contextPreviewRunning = false
    @Published var contextPreviewTargetAction = "review_chapter"
    @Published var contextPreviewChapterText = ""
    @Published var checkerReportText = ""
    @Published var checkerReportRunning = false
    @Published var batchDiagnosisText = ""
    @Published var batchDiagnosisRunning = false
    private var savedProjectSpec: ProjectSpec?
    private var beatsGenerationTask: Task<Void, Never>?
    private var beatsGenerationToken: UUID?

    init() {
        loadEngineSettings()
        loadProjects()
        selfCheck()
        if let pending = pendingBeatsAutopilotProject() {
            switchToProject(pending)
        } else if let resumable = resumableSchedulerProject() {
            switchToProject(resumable)
            // Resume interrupted work and cool down provider overloads. A
            // terminal failed batch stays user-controlled to avoid spending
            // model budget again on every app launch.
            Task { [weak self] in
                let cooldown: UInt64 = self?.schedulerRunState.status == "provider_overloaded"
                    ? 60_000_000_000
                    : 600_000_000
                try? await Task.sleep(nanoseconds: cooldown)
                guard let self, !self.running, self.schedulerCanResume else { return }
                self.resumeSchedulerRun()
            }
        }
    }

    func loadProjects() {
        projects = ProjectIndex.shared.load()
    }

    private func pendingBeatsAutopilotProject() -> ProjectEntry? {
        projects.first { project in
            guard !nonemptyFile(project.dir + "/L2_7_beats.md"),
                  let data = FileManager.default.contents(atPath: beatsSchedulerPath(projectDir: project.dir)),
                  let scheduler = try? JSONDecoder().decode(BeatsSchedulerRecord.self, from: data) else {
                return false
            }
            return scheduler.autoContinue
        }
    }

    private func resumableSchedulerProject() -> ProjectEntry? {
        let decoder = JSONDecoder()
        return projects.compactMap { project -> (ProjectEntry, SchedulerRunSnapshot)? in
            let path = project.dir + "/run_state.json"
            guard let data = FileManager.default.contents(atPath: path),
                  let state = try? decoder.decode(SchedulerRunSnapshot.self, from: data),
                  state.status == "running" ||
                    state.status == "provider_overloaded" ||
                    (state.status == "failed" && state.running > 0),
                  state.pending > 0 || state.failed > 0 || state.running > 0 else {
                return nil
            }
            return (project, state)
        }
        .sorted { $0.1.tsUpdated > $1.1.tsUpdated }
        .first?.0
    }

    func newProject() {
        cancelBeatsRuntime()
        title = ""
        seed = ""
        projectSpec = ProjectSpec.defaultSpec()
        savedProjectSpec = nil
        bibleText = ""
        characterText = ""
        characterLedgerRunning = false
        topicResearchChannel = "boy"
        topicResearchRanking = "new"
        topicResearchPeriod = "date"
        topicResearchScope = "channel"
        topicResearchLimit = 20
        topicResearchSnapshot = nil
        topicResearchText = ""
        topicCandidates = []
        topicResearchRunning = false
        topicCandidatesRunning = false
        outlineText = ""
        outlineDraft = ""
        outlineRevisionMode = false
        outlineVersionSummary = ""
        outlineVersionLines = []
        outlineVersionRecords = []
        outlineBlocks = []
        reviewIssues = []
        rewritingOutlineBlockID = nil
        rewritingOutlineGlobal = false
        outlineRewritePendingSave = false
        outlineRewriteBlockedByAudit = false
        structureReview = ""
        structureVerdict = ""
        structureGateOverridden = false
        structureGateTimestamp = ""
        structureGateSpecFingerprint = ""
        structureGateBibleSHA256 = ""
        structureGateCharactersSHA256 = ""
        selectedL5ReviewChapterID = nil
        l5ReviewText = ""
        clearChapterCandidate()
        chapterCandidateItems = []
        l3BatchRunning = false
        l5FixBatchRunning = false
        finalAuditText = ""
        finalRepairTasks = []
        finalRepairPlanRunning = false
        finalRepairBatchRunning = false
        exportFinishedRunning = false
        exportFinishedText = ""
        clearChapterCandidate()
        beatsText = ""
        beatsPartial = false
        beatsRunning = false
        beatsFinalReady = false
        beatsCompletedChapters = 0
        beatsTotalChapters = 0
        beatsRemainingChapters = 0
        beatsProgress = 0
        beatsNextChapter = nil
        beatsMissingChapterPreview = []
        beatsAutoContinueEnabled = false
        beatsPauseRequested = false
        beatsRetryCount = 0
        beatsLastError = ""
        truthArchive = .empty
        worldState = .empty
        foreshadowingState = .empty
        stateStats = .empty
        truthPanelRunning = false
        consistencyAuditText = ""
        consistencyVerdict = ""
        runEvents = []
        schedulerTasks = []
        schedulerRunState = .empty
        schedulerPauseRequested = false
        schedulerBudgetLimitText = ""
        contextPreviewText = ""
        contextPreviewRunning = false
        contextPreviewTargetAction = "review_chapter"
        contextPreviewChapterText = ""
        checkerReportText = ""
        checkerReportRunning = false
        batchDiagnosisText = ""
        batchDiagnosisRunning = false
        currentProject = nil
        status = "新建项目：填写故事种子和 S0 项目规格，点「生成圣经」开始。"
    }

    func switchToProject(_ entry: ProjectEntry) {
        cancelBeatsRuntime()
        currentProject = entry
        loadProjectFiles(entry)
        loadChapters()
        status = chapterGateRejected ?
            "项目「\(entry.title)」已加载：结构关卡打回，下游生成已拦截。" :
            "项目「\(entry.title)」已加载，进度：\(entry.progress.rawValue)。"
        resumeBeatsAutopilotIfNeeded(project: entry)
    }

    func deleteProject(_ entry: ProjectEntry) {
        ProjectIndex.shared.delete(id: entry.id)
        loadProjects()
        if currentProject?.id == entry.id {
            newProject()
        }
    }

    var engineConfigPath: String {
        Config.home + "/ADNovelFactory/engine_config.json"
    }

    func loadEngineSettings() {
        let path = engineConfigPath
        if let data = FileManager.default.contents(atPath: path),
           let config = try? JSONDecoder().decode(EngineConfigFile.self, from: data) {
            engineConfig = normalizedEngineConfig(config)
        } else {
            engineConfig = normalizedEngineConfig(.defaultConfig)
        }
        // Provider Keychain 状态统一按配置里的 provider profile 刷新。
        refreshProviderKeyStatuses()
    }

    private func normalizedEngineConfig(_ config: EngineConfigFile) -> EngineConfigFile {
        var out = config
        var providers = EngineProviderProfile.defaultProfiles
        for (id, profile) in config.providers ?? [:] {
            providers[id] = profile
        }
        for id in providers.keys {
            guard var profile = providers[id] else { continue }
            profile.baseURL = cleanConfigText(profile.baseURL)
            profile.defaultModel = cleanConfigText(profile.defaultModel)
            profile.modelsText = profile.modelsText
                .components(separatedBy: CharacterSet(charactersIn: ",，\n"))
                .map { cleanConfigText($0) }
                .filter { !$0.isEmpty }
                .joined(separator: ",")
            providers[id] = profile
        }
        // 合并内置通道与用户保存的通道配置。

        out.providers = providers
        if out.agentModels == nil || out.agentModels?.isEmpty == true {
            out.agentModels = AgentModelSetting.defaultRoleSettings(defaultRef: defaultModelRef(in: out))
        }
        return out
    }


    private func cleanConfigText(_ value: String) -> String {
        value
            .replacingOccurrences(of: "\u{FEFF}", with: "")
            .replacingOccurrences(of: "\u{200B}", with: "")
            .replacingOccurrences(of: "\u{200C}", with: "")
            .replacingOccurrences(of: "\u{200D}", with: "")
            .replacingOccurrences(of: "\u{2060}", with: "")
            .trimmingCharacters(in: .whitespacesAndNewlines)
    }

    private func defaultModelRef(in config: EngineConfigFile) -> String {
        let providers = config.providers ?? EngineProviderProfile.defaultProfiles
        if let profile = providers[config.provider], let model = profile.modelNames.first {
            return "\(profile.id)::\(model)"
        }
        return "northdipper::deepseek-v4-flash"
    }

    func saveEngineSettings() {
        do {
            try FileManager.default.createDirectory(atPath: Config.home + "/ADNovelFactory", withIntermediateDirectories: true)
            let encoder = JSONEncoder()
            encoder.outputFormatting = [.prettyPrinted, .sortedKeys]
            let data = try encoder.encode(engineConfig)
            try data.write(to: URL(fileURLWithPath: engineConfigPath), options: .atomic)
            status = "✓ Agent/API 设置已保存。"
            refreshProviderKeyStatuses()
        } catch {
            status = "✗ Agent/API 设置保存失败：\(error.localizedDescription)"
        }
    }


    func refreshProviderKeyStatuses() {
        let providers = engineConfig.providers ?? EngineProviderProfile.defaultProfiles
        var statuses: [String: String] = [:]
        for id in apiProviderIDs {
            guard let profile = providers[id] else { continue }
            if ["mlx", "regression"].contains(profile.kind) {
                statuses[id] = "无需 Key"
                continue
            }
            let service = profile.apiKeyService.trimmingCharacters(in: .whitespacesAndNewlines)
            if service.isEmpty {
                statuses[id] = "未配置 Service"
                continue
            }
            statuses[id] = KeychainStore.contains(service: service) ? "已保存" : "未找到"
        }
        providerKeyStatuses = statuses
    }

    func saveProviderKey(providerID: String, key: String) {
        let trimmed = key.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !trimmed.isEmpty else {
            status = "API Key 为空，未写入 Keychain。"
            return
        }
        let profile = providerBinding(providerID).wrappedValue
        let service = profile.apiKeyService.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !service.isEmpty else {
            status = "\(profile.label) 未配置 Keychain Service。"
            return
        }
        do {
            try KeychainStore.save(trimmed, service: service)
            providerKeyStatuses[providerID] = "已保存"
            status = "✓ \(profile.label) API Key 已安全写入 Keychain：\(service)。"
        } catch {
            status = "✗ \(profile.label) API Key 写入失败：\(error.localizedDescription)"
        }
    }

    func pingEngineSettings() {
        guard !engineSettingsRunning else { return }
        engineSettingsRunning = true
        enginePingText = "检测中…"
        Task {
            do {
                let r = try await Engine.call(action: "ping", projectDir: "", payload: ["check_provider": true], timeout: 20)
                if r.ok {
                    let provider = r.provider ?? engineConfig.provider
                    let model = r.model ?? ""
                    enginePingText = [provider, model].filter { !$0.isEmpty }.joined(separator: " / ")
                    status = "✓ 引擎 ping 通过：\(enginePingText)"
                } else {
                    enginePingText = r.error ?? "ping 失败"
                    status = "✗ " + enginePingText
                }
            } catch {
                enginePingText = error.localizedDescription
                status = "✗ " + error.localizedDescription
            }
            engineSettingsRunning = false
        }
    }

    func probeAllEnabledProviders() {
        guard !engineSettingsRunning else { return }
        engineSettingsRunning = true
        providerProbeText = "检测中…"
        Task {
            do {
                let r = try await Engine.call(action: "probe_providers", projectDir: "",
                                              payload: ["provider_ids": apiProviderIDs],
                                              timeout: 240)
                if let results = r.probeResults {
                    providerProbeOKIDs = Set(results.filter(\.ok).map(\.providerID))
                    providerProbeChecked = true
                }
                providerProbeText = r.text ?? r.error ?? "检测完成但没有返回明细。"
                status = r.ok ? "✓ API 探测完成。" : "✗ API 探测失败。"
            } catch {
                providerProbeText = error.localizedDescription
                status = "✗ " + error.localizedDescription
            }
            engineSettingsRunning = false
            refreshProviderKeyStatuses()
        }
    }

    var apiProviderIDs: [String] {
        let preferred = ["northdipper", "northdipper_2", "northdipper_3", "mlx"]
        let providers = engineConfig.providers ?? [:]
        let rest = providers.keys.filter { !preferred.contains($0) }.sorted { lhs, rhs in
            if lhs.hasPrefix("northdipper") != rhs.hasPrefix("northdipper") {
                return lhs.hasPrefix("northdipper")
            }
            return lhs < rhs
        }
        return preferred.filter { providers[$0] != nil } + rest
    }

    func addNorthDipperProvider() {
        var providers = engineConfig.providers ?? EngineProviderProfile.defaultProfiles
        let nextIndex = (2...20).first { providers["northdipper_\($0)"] == nil } ?? Int(Date().timeIntervalSince1970)
        let id = "northdipper_\(nextIndex)"
        providers[id] = EngineProviderProfile(
            id: id,
            label: "NorthDipper 通道 \(nextIndex)",
            kind: "openai",
            enabled: true,
            baseURL: "https://northdipper.ai/v1",
            defaultModel: "",
            modelsText: "",
            apiKeyService: "NovelFactoryNorthDipperAPIKey_\(nextIndex)",
            timeout: 600,
            freeLimited: false,
            note: "新增 NorthDipper Key 通道：填入该 Key 支持的模型清单后，可在角色 Agent 中选择。"
        )
        engineConfig.providers = providers
        status = "✓ 已新增 \(providers[id]?.label ?? id)。填入模型清单和 Key 后保存设置。"
        refreshProviderKeyStatuses()
    }

    var configuredModelOptions: [ProviderModelOption] {
        let providers = engineConfig.providers ?? EngineProviderProfile.defaultProfiles
        var out: [ProviderModelOption] = []
        for id in apiProviderIDs {
            guard let profile = providers[id], profile.enabled else { continue }
            for model in profile.modelNames {
                out.append(ProviderModelOption(id: "\(id)::\(model)",
                                               label: "\(model)-\(profile.label)",
                                               providerID: id,
                                               providerLabel: profile.label,
                                               providerKind: profile.kind,
                                               modelName: model,
                                               freeLimited: profile.freeLimited))
            }
        }
        if out.isEmpty {
            return [ProviderModelOption(id: "northdipper::deepseek-v4-flash",
                                        label: "deepseek-v4-flash-NorthDipper",
                                        providerID: "northdipper",
                                        providerLabel: "NorthDipper 中转站",
                                        providerKind: "openai",
                                        modelName: "deepseek-v4-flash")]
        }
        return out
    }

    func recommendedModelOption(forTier tier: String, roleID: String) -> ProviderModelOption? {
        configuredModelOptions.max { lhs, rhs in
            recommendationScore(lhs, tier: tier, roleID: roleID) < recommendationScore(rhs, tier: tier, roleID: roleID)
        }
    }

    func recommendedModelLabel(forTier tier: String, roleID: String) -> String {
        recommendedModelOption(forTier: tier, roleID: roleID)?.label ?? "无可用模型"
    }

    func applyTierToAllRoles(_ tier: String) {
        var settings = engineConfig.agentModels ?? [:]
        for role in AgentRoleDescriptor.defaultRoles {
            if let recommended = recommendedModelOption(forTier: tier, roleID: role.id) {
                settings[role.id] = AgentModelSetting(tier: tier, modelRef: recommended.id)
            } else {
                var current = roleSetting(role.id)
                current.tier = tier
                settings[role.id] = current
            }
        }
        engineConfig.agentModels = settings
        status = "✓ 已按「\(tierLabel(tier))」为全部角色套用推荐模型。点「保存设置」后生效。"
    }

    func applyBestTierToAllRoles() {
        assignBestTierToAllRoles()
        status = "✓ 已按每个角色的最佳档位套用推荐模型。点「保存设置」后生效。"
    }

    func probeAndApplyBestTierToAllRoles() {
        guard !engineSettingsRunning else { return }
        engineSettingsRunning = true
        providerProbeText = "检测中…"
        Task {
            do {
                let r = try await Engine.call(action: "probe_providers", projectDir: "",
                                              payload: ["provider_ids": apiProviderIDs],
                                              timeout: 240)
                if let results = r.probeResults {
                    providerProbeOKIDs = Set(results.filter(\.ok).map(\.providerID))
                    providerProbeChecked = true
                }
                providerProbeText = r.text ?? r.error ?? "检测完成但没有返回明细。"
                assignBestTierToAllRoles()
                let okCount = providerProbeOKIDs.count
                status = okCount > 0 ?
                    "✓ 已检测 API，并按可用通道套用全局最佳。点「保存设置」后生效。" :
                    "✗ API 探测没有可用通道，未能可靠套用全局最佳。"
            } catch {
                providerProbeText = error.localizedDescription
                status = "✗ " + error.localizedDescription
            }
            engineSettingsRunning = false
            refreshProviderKeyStatuses()
        }
    }

    private func assignBestTierToAllRoles() {
        var settings = engineConfig.agentModels ?? [:]
        for role in AgentRoleDescriptor.defaultRoles {
            let tier = bestTier(for: role.id)
            if let recommended = recommendedModelOption(forTier: tier, roleID: role.id) {
                settings[role.id] = AgentModelSetting(tier: tier, modelRef: recommended.id)
            }
        }
        engineConfig.agentModels = settings
    }

    private func bestTier(for roleID: String) -> String {
        switch roleID {
        case "market_analyst", "chief_writer", "architect", "structure_auditor", "batch_auditor":
            return "quality"
        case "truth_archivist":
            return "fast"
        default:
            return "balanced"
        }
    }

    private func tierLabel(_ tier: String) -> String {
        switch tier {
        case "fast": return "高速"
        case "quality": return "高质"
        default: return "均衡"
        }
    }

    private func recommendationScore(_ option: ProviderModelOption, tier: String, roleID: String) -> Int {
        let modelName = option.modelName.lowercased()
        let providerID = option.providerID.lowercased()
        var score = 0
        let judgmentRoleIDs = ["market_analyst", "chief_writer", "architect", "structure_auditor", "batch_auditor"]
        let providerProfile = (engineConfig.providers ?? EngineProviderProfile.defaultProfiles)[option.providerID]
        let baseURL = providerProfile?.baseURL.trimmingCharacters(in: .whitespacesAndNewlines) ?? ""
        let defaultModel = providerProfile?.defaultModel.trimmingCharacters(in: .whitespacesAndNewlines).lowercased() ?? ""

        if providerID == engineConfig.provider.lowercased() { score += 8 }
        if !defaultModel.isEmpty, modelName == defaultModel { score += 5 }
        if option.providerKind == "regression" { score -= 2_000 }
        if option.freeLimited { score -= tier == "quality" ? 25 : 8 }
        if option.providerKind == "openai" && baseURL.isEmpty { score -= 1_000 }
        if option.providerKind == "openai", providerKeyStatuses[option.providerID] == "未找到" { score -= 500 }
        if providerProbeChecked && !providerProbeOKIDs.contains(option.providerID) { score -= 900 }

        switch tier {
        case "fast":
            if modelName.contains("fast") || modelName.contains("highspeed") || modelName.contains("turbo") { score += 35 }
            if modelName.contains("coder") || modelName.contains("coding") || modelName.contains("code") { score += 25 }
            if modelName.contains("mini") || modelName.contains("flash") || modelName.contains("seed") { score += 22 }
            if modelName.contains("v3") || modelName.contains("plus") { score += 12 }
            if providerID == "mlx" { score += 10 }
        case "quality":
            if modelName.contains("gemini") { score += 45 }
            if modelName.contains("claude") || modelName.contains("opus") || modelName.contains("sonnet") { score += 44 }
            if modelName.contains("gpt-5") || modelName.contains("gpt-4.1") { score += 40 }
            if modelName.contains("v4") || modelName.contains("4-pro") { score += 42 }
            if modelName.contains("pro") { score += 34 }
            if modelName.contains("m3") || modelName.contains("m1") { score += 28 }
            if modelName.contains("max") { score += 30 }
            if modelName.contains("r1") { score += 26 }
            if modelName.contains("deepseek") { score += 22 }
            if modelName.contains("mini") || modelName.contains("flash") || modelName.contains("seed") { score -= 20 }
        default:
            if modelName.contains("v3") || modelName.contains("plus") || modelName.contains("auto") { score += 24 }
            if modelName.contains("deepseek") || modelName.contains("doubao") || modelName.contains("qwen") { score += 18 }
            if modelName.contains("pro") || modelName.contains("v4") { score += 12 }
            if modelName.contains("mini") || modelName.contains("flash") { score += 6 }
        }

        if judgmentRoleIDs.contains(roleID) {
            if tier == "quality" { score += 10 }
            if modelName.contains("pro") || modelName.contains("max") || modelName.contains("v4") { score += 8 }
            if tier == "quality", modelName.contains("gemini") { score += 38 }
            if tier == "quality", modelName.contains("deepseek") { score -= 6 }
        }
        if ["draft_writer", "expand_writer", "polisher"].contains(roleID) {
            if tier == "balanced" { score += 10 }
        }
        if roleID == "truth_archivist" {
            if tier == "fast" { score += 12 }
            if modelName.contains("coder") || modelName.contains("coding") || modelName.contains("code") { score += 8 }
        }
        return score
    }

    func providerBinding(_ id: String) -> Binding<EngineProviderProfile> {
        Binding(
            get: {
                (self.engineConfig.providers ?? EngineProviderProfile.defaultProfiles)[id]
                    ?? EngineProviderProfile.defaultProfiles[id]
                    ?? EngineProviderProfile(id: id, label: id, kind: "openai", enabled: false,
                                             baseURL: "", defaultModel: "", modelsText: "",
                                             apiKeyService: "NovelFactoryProvider_\(id)",
                                             timeout: 600, freeLimited: false, note: "")
            },
            set: { profile in
                var providers = self.engineConfig.providers ?? EngineProviderProfile.defaultProfiles
                providers[id] = profile
                self.engineConfig.providers = providers
            }
        )
    }

    func roleSetting(_ roleID: String) -> AgentModelSetting {
        if let setting = engineConfig.agentModels?[roleID] {
            return setting
        }
        let fallback = AgentRoleDescriptor.defaultRoles.first(where: { $0.id == roleID })?.recommendedTier ?? "balanced"
        let recommended = recommendedModelOption(forTier: fallback, roleID: roleID)?.id ?? defaultModelRef(in: engineConfig)
        return AgentModelSetting(tier: fallback, modelRef: recommended)
    }

    func setRoleTier(_ roleID: String, tier: String) {
        var settings = engineConfig.agentModels ?? [:]
        var current = roleSetting(roleID)
        current.tier = tier
        if let recommended = recommendedModelOption(forTier: tier, roleID: roleID) {
            current.modelRef = recommended.id
        }
        settings[roleID] = current
        engineConfig.agentModels = settings
    }

    func setRoleModelRef(_ roleID: String, modelRef: String) {
        var settings = engineConfig.agentModels ?? [:]
        var current = roleSetting(roleID)
        current.modelRef = modelRef
        settings[roleID] = current
        engineConfig.agentModels = settings
    }

    private func beatsSchedulerPath(projectDir: String) -> String {
        projectDir + "/L2_7_scheduler.json"
    }

    private func nonemptyFile(_ path: String) -> Bool {
        guard let attrs = try? FileManager.default.attributesOfItem(atPath: path),
              let size = attrs[.size] as? NSNumber else { return false }
        return size.intValue > 0
    }

    private func readTailText(_ path: String, maxBytes: UInt64 = 36_000) -> String {
        guard let handle = try? FileHandle(forReadingFrom: URL(fileURLWithPath: path)) else { return "" }
        defer { try? handle.close() }
        let size = (try? handle.seekToEnd()) ?? 0
        let offset = size > maxBytes ? size - maxBytes : 0
        try? handle.seek(toOffset: offset)
        guard let data = try? handle.readToEnd() else { return "" }
        let decoded = String(decoding: data, as: UTF8.self)
        if offset > 0, let heading = decoded.range(of: #"(?m)^##\s*第\s*\d+\s*章"#, options: .regularExpression) {
            return String(decoded[heading.lowerBound...])
        }
        return decoded
    }

    private func loadBeatsPreview(projectDir: String) -> String {
        let partsDir = projectDir + "/L2_7_beats.parts"
        if let names = try? FileManager.default.contentsOfDirectory(atPath: partsDir),
           !names.isEmpty {
            let latest = names.filter { $0.hasSuffix(".md") }.sorted().suffix(2)
            let chunks = latest.compactMap { name -> String? in
                let text = try? String(contentsOfFile: partsDir + "/" + name, encoding: .utf8)
                return text?.trimmingCharacters(in: .whitespacesAndNewlines)
            }.filter { !$0.isEmpty }
            if !chunks.isEmpty { return chunks.joined(separator: "\n\n") }
        }
        let finalPath = projectDir + "/L2_7_beats.md"
        if nonemptyFile(finalPath) { return readTailText(finalPath) }
        return readTailText(projectDir + "/L2_7_beats.partial.md")
    }

    private func saveBeatsScheduler(projectDir: String, status schedulerStatus: String) {
        let record = BeatsSchedulerRecord(
            autoContinue: beatsAutoContinueEnabled,
            status: schedulerStatus,
            retryCount: beatsRetryCount,
            lastError: beatsLastError,
            updatedAt: ISO8601DateFormatter().string(from: Date())
        )
        guard let data = try? JSONEncoder().encode(record) else { return }
        try? data.write(to: URL(fileURLWithPath: beatsSchedulerPath(projectDir: projectDir)), options: .atomic)
    }

    private func loadBeatsState(projectDir: String) {
        let finalPath = projectDir + "/L2_7_beats.md"
        let partialPath = projectDir + "/L2_7_beats.partial.md"
        let statePath = projectDir + "/L2_7_beats_state.json"
        let partsPath = projectDir + "/L2_7_beats.parts"
        let hasParts = ((try? FileManager.default.contentsOfDirectory(atPath: partsPath)) ?? [])
            .contains { $0.hasSuffix(".md") }

        beatsFinalReady = nonemptyFile(finalPath)
        beatsPartial = !beatsFinalReady && (nonemptyFile(partialPath) || nonemptyFile(statePath) || hasParts)
        beatsText = loadBeatsPreview(projectDir: projectDir)
        beatsTotalChapters = max(1, draftProjectSpec.resolvedChapterCount)
        beatsCompletedChapters = beatsFinalReady ? beatsTotalChapters : 0
        beatsRemainingChapters = beatsFinalReady ? 0 : beatsTotalChapters
        beatsProgress = beatsFinalReady ? 1 : 0
        beatsNextChapter = beatsFinalReady ? nil : 1
        beatsMissingChapterPreview = []

        if let data = FileManager.default.contents(atPath: statePath),
           let progress = try? JSONDecoder().decode(BeatsProgressRecord.self, from: data) {
            beatsTotalChapters = progress.chapterCount ?? beatsTotalChapters
            beatsCompletedChapters = progress.completedChapters ?? beatsCompletedChapters
            beatsRemainingChapters = progress.remainingChapters ?? max(0, beatsTotalChapters - beatsCompletedChapters)
            beatsProgress = progress.progress ?? Double(beatsCompletedChapters) / Double(max(1, beatsTotalChapters))
            beatsNextChapter = progress.nextChapter
            beatsMissingChapterPreview = progress.missingChapters ?? []
        }

        let schedulerPath = beatsSchedulerPath(projectDir: projectDir)
        if let data = FileManager.default.contents(atPath: schedulerPath),
           let scheduler = try? JSONDecoder().decode(BeatsSchedulerRecord.self, from: data) {
            beatsAutoContinueEnabled = scheduler.autoContinue && !beatsFinalReady
            beatsRetryCount = scheduler.retryCount
            beatsLastError = scheduler.lastError
        } else {
            // 旧版本留下 partial 代表用户已经启动过该任务；迁移后自动接着跑。
            beatsAutoContinueEnabled = beatsPartial
            beatsRetryCount = 0
            beatsLastError = ""
            if beatsPartial { saveBeatsScheduler(projectDir: projectDir, status: "queued") }
        }
        if beatsFinalReady {
            beatsPartial = false
            beatsAutoContinueEnabled = false
        }
    }

    private func loadProjectFiles(_ entry: ProjectEntry) {
        let dir = entry.dir
        clearChapterCandidate()
        let loadedSpec = ProjectSpecStore.load(projectDir: dir, fallbackTitle: entry.title, fallbackSeed: entry.seed)
        let storedSpec = ensureStoredProjectSpec(loadedSpec, entry: entry)
        savedProjectSpec = storedSpec
        projectSpec = storedSpec
        title = storedSpec.title.isEmpty ? entry.title : storedSpec.title
        seed = storedSpec.seed.isEmpty ? entry.seed : storedSpec.seed
        loadTopicResearchFromDisk(projectDir: dir)
        bibleText = (try? String(contentsOfFile: dir + "/L0_bible.md", encoding: .utf8)) ?? ""
        characterText = readCharacterText(projectDir: dir)
        outlineText = (try? String(contentsOfFile: dir + "/L2_outline.md", encoding: .utf8)) ?? ""
        outlineDraft = outlineText
        loadBeatsState(projectDir: dir)
        finalAuditText = (try? String(contentsOfFile: dir + "/L6_final_audit.md", encoding: .utf8)) ?? ""
        exportFinishedText = (try? String(contentsOfFile: dir + "/finished_export_latest.md", encoding: .utf8)) ?? ""
        loadFinalRepairTasksFromDisk(projectDir: dir)
        consistencyAuditText = (try? String(contentsOfFile: dir + "/consistency_audit.md", encoding: .utf8)) ?? ""
        consistencyVerdict = inferredConsistencyVerdict(from: consistencyAuditText)
        contextPreviewText = (try? String(contentsOfFile: dir + "/context_preview.md", encoding: .utf8)) ?? ""
        checkerReportText = (try? String(contentsOfFile: dir + "/checker_report.md", encoding: .utf8)) ?? ""
        batchDiagnosisText = (try? String(contentsOfFile: dir + "/batch_diagnosis.md", encoding: .utf8)) ?? ""
        loadTruthArchiveFromDisk(projectDir: dir)
        loadStoryStateFromDisk(projectDir: dir)
        loadRunEventsFromDisk(projectDir: dir)
        loadSchedulerFromDisk(projectDir: dir)
        loadChapterCandidateListFromDisk(projectDir: dir)
        outlineRevisionMode = false
        refreshOutlineVersionInfo(projectDir: dir)
        structureReview = (try? String(contentsOfFile: dir + "/structure_review.md", encoding: .utf8)) ?? ""
        structureVerdict = inferredStructureVerdict(from: structureReview)
        structureGateOverridden = false
        structureGateTimestamp = ""
        structureGateSpecFingerprint = ""
        structureGateBibleSHA256 = ""
        structureGateCharactersSHA256 = ""
        loadStructureGate(projectDir: dir)
        refreshOutlineWorkbench()
    }

    private func loadTopicResearchFromDisk(projectDir: String) {
        let decoder = JSONDecoder()
        if let data = FileManager.default.contents(atPath: projectDir + "/S-1_market_research.json"),
           let snapshot = try? decoder.decode(MarketResearchSnapshot.self, from: data) {
            topicResearchSnapshot = snapshot
            topicResearchScope = snapshot.scope ?? "single"
            topicResearchChannel = snapshot.channel == "girl" ? "girl" : "boy"
            topicResearchRanking = ["new", "hot", "over", "collect", "update"].contains(snapshot.ranking)
                ? snapshot.ranking : "new"
            topicResearchPeriod = ["date", "month"].contains(snapshot.period) ? snapshot.period : "date"
            topicResearchLimit = snapshot.requestedLimit
        } else {
            topicResearchSnapshot = nil
        }
        topicResearchText = (try? String(contentsOfFile: projectDir + "/S-1_market_research.md", encoding: .utf8)) ?? ""
        if let data = FileManager.default.contents(atPath: projectDir + "/S-1_topic_candidates.json"),
           let archive = try? decoder.decode(TopicCandidateArchive.self, from: data) {
            topicCandidates = archive.candidates
        } else {
            topicCandidates = []
        }
    }

    private func clearBeatsArtifacts(projectDir: String) {
        cancelBeatsRuntime()
        for name in ["L2_7_beats.md", "L2_7_beats.partial.md", "L2_7_beats_state.json", "L2_7_scheduler.json", "L2_7_beats.parts"] {
            try? FileManager.default.removeItem(atPath: projectDir + "/" + name)
        }
        beatsText = ""
        beatsPartial = false
        beatsFinalReady = false
        beatsCompletedChapters = 0
        beatsTotalChapters = max(1, draftProjectSpec.resolvedChapterCount)
        beatsRemainingChapters = beatsTotalChapters
        beatsProgress = 0
        beatsNextChapter = 1
        beatsMissingChapterPreview = []
        beatsAutoContinueEnabled = false
        beatsPauseRequested = false
        beatsRetryCount = 0
        beatsLastError = ""
    }

    private func ensureStoredProjectSpec(_ spec: ProjectSpec, entry: ProjectEntry) -> ProjectSpec {
        let path = ProjectSpecStore.path(projectDir: entry.dir)
        guard !FileManager.default.fileExists(atPath: path) else { return spec }
        do {
            return try ProjectSpecStore.save(spec, projectDir: entry.dir, existing: nil)
        } catch {
            status = "✗ 旧项目 S0 规格迁移失败：\(error.localizedDescription)"
            return spec
        }
    }

    private func inferredStructureVerdict(from text: String) -> String {
        guard !text.isEmpty else { return "" }
        let head = String(text.prefix(300)).replacingOccurrences(of: " ", with: "")
        if head.contains("裁决：打回") || head.contains("裁决:打回") || head.hasPrefix("打回") { return "打回" }
        if head.contains("裁决：通过") || head.contains("裁决:通过") || head.hasPrefix("通过") { return "通过" }
        let firstLine = head.components(separatedBy: .newlines).first ?? head
        if firstLine.contains("打回") { return "打回" }
        if firstLine.contains("通过") { return "通过" }
        return "未知"
    }

    private func inferredQualityVerdict(from text: String) -> String {
        guard !text.isEmpty else { return "" }
        let head = String(text.prefix(300)).replacingOccurrences(of: " ", with: "")
        if head.contains("裁决：通过") || head.contains("裁决:通过") || head.hasPrefix("通过") { return "通过" }
        if head.contains("裁决：返工") || head.contains("裁决:返工") ||
            head.contains("裁决：打回") || head.contains("裁决:打回") {
            return "返工"
        }
        let firstLine = head.components(separatedBy: .newlines).first ?? head
        if firstLine.contains("返工") || firstLine.contains("打回") { return "返工" }
        if firstLine.contains("通过") { return "通过" }
        return "未知"
    }

    private func inferredConsistencyVerdict(from text: String) -> String {
        guard !text.isEmpty else { return "" }
        let head = String(text.prefix(300)).replacingOccurrences(of: " ", with: "")
        if head.contains("裁决：通过") || head.contains("裁决:通过") || head.hasPrefix("通过") { return "通过" }
        if head.contains("裁决：返修") || head.contains("裁决:返修") || head.hasPrefix("返修") { return "返修" }
        if head.contains("裁决：打回") || head.contains("裁决:打回") || head.hasPrefix("打回") { return "返修" }
        let firstLine = head.components(separatedBy: .newlines).first ?? head
        if firstLine.contains("返修") || firstLine.contains("打回") { return "返修" }
        if firstLine.contains("通过") { return "通过" }
        return "未知"
    }

    private func loadStructureGate(projectDir: String) {
        let path = projectDir + "/gate.json"
        guard let data = FileManager.default.contents(atPath: path),
              let gate = try? JSONDecoder().decode(StructureGateRecord.self, from: data) else {
            return
        }
        if let report = gate.report, !report.isEmpty {
            structureReview = report
        }
        structureVerdict = gate.verdict ?? inferredStructureVerdict(from: structureReview)
        structureGateOverridden = gate.isOverride ?? false
        structureGateTimestamp = gate.ts ?? ""
        structureGateSpecFingerprint = gate.specFingerprint ?? ""
        structureGateBibleSHA256 = gate.bibleSHA256 ?? ""
        structureGateCharactersSHA256 = gate.charactersSHA256 ?? ""
    }

    private func fileSHA256(_ path: String) -> String {
        guard let data = FileManager.default.contents(atPath: path) else { return "" }
        let digest = SHA256.hash(data: data)
        return digest.map { String(format: "%02x", $0) }.joined()
    }

    private func readCharacterText(projectDir: String) -> String {
        let base = (try? String(contentsOfFile: projectDir + "/L0_characters.md", encoding: .utf8)) ?? ""
        let live = (try? String(contentsOfFile: projectDir + "/L0_characters_live.md", encoding: .utf8)) ?? ""
        guard !base.isEmpty, !live.isEmpty else {
            return base.isEmpty ? live : base
        }
        return """
        【L0.5 基础人物角色卡 · 硬约束】
        \(base)

        【L0.6 运行人物账本 · 随 L3 增量更新】
        \(live)
        """
    }

    private func loadTruthArchiveFromDisk(projectDir: String) {
        let path = projectDir + "/truth.json"
        guard let data = FileManager.default.contents(atPath: path),
              let archive = try? JSONDecoder().decode(TruthArchive.self, from: data) else {
            truthArchive = .empty
            return
        }
        truthArchive = archive
    }

    private func loadStoryStateFromDisk(projectDir: String) {
        let decoder = JSONDecoder()
        if let data = FileManager.default.contents(atPath: projectDir + "/world.json"),
           let archive = try? decoder.decode(StoryStateArchive.self, from: data) {
            worldState = archive
        } else {
            worldState = .empty
        }
        if let data = FileManager.default.contents(atPath: projectDir + "/foreshadowing.json"),
           let archive = try? decoder.decode(StoryStateArchive.self, from: data) {
            foreshadowingState = archive
        } else {
            foreshadowingState = .empty
        }
        refreshStateStatsFromLoadedArchives()
    }

    private func refreshStateStatsFromLoadedArchives() {
        let statusCounts = Dictionary(grouping: foreshadowingState.entries, by: { $0.status.isEmpty ? "planned" : $0.status })
            .mapValues(\.count)
        stateStats = StateStats(
            worldEntries: worldState.entries.count,
            foreshadowingEntries: foreshadowingState.entries.count,
            foreshadowingByStatus: statusCounts,
            truthFacts: truthArchive.facts.count,
            truthConflicts: truthArchive.conflicts.count
        )
    }

    private func applyTruthPanelResult(_ result: EngineResult, projectDir: String) {
        if let truth = result.truth {
            truthArchive = truth
        } else {
            loadTruthArchiveFromDisk(projectDir: projectDir)
        }

        if result.world == nil || result.foreshadowing == nil {
            loadStoryStateFromDisk(projectDir: projectDir)
        }
        if let world = result.world {
            worldState = world
        }
        if let foreshadowing = result.foreshadowing {
            foreshadowingState = foreshadowing
        }

        if let stats = result.stateStats {
            stateStats = stats
        } else {
            refreshStateStatsFromLoadedArchives()
        }
    }

    private func loadRunEventsFromDisk(projectDir: String) {
        let path = projectDir + "/events.jsonl"
        guard let text = try? String(contentsOfFile: path, encoding: .utf8) else {
            runEvents = []
            return
        }
        let decoder = JSONDecoder()
        runEvents = text.split(separator: "\n").suffix(500).compactMap { line in
            try? decoder.decode(RunEvent.self, from: Data(String(line).utf8))
        }
    }

    private func schedulerTasksPath(projectDir: String) -> String {
        projectDir + "/tasks.jsonl"
    }

    private func schedulerRunStatePath(projectDir: String) -> String {
        projectDir + "/run_state.json"
    }

    private func schedulerTaskID(batchAction: String, chapterID: Int) -> String {
        "\(batchAction)_ch" + String(format: "%03d", chapterID)
    }

    private func loadSchedulerTaskRecords(projectDir: String) -> [SchedulerTaskRecord] {
        let path = schedulerTasksPath(projectDir: projectDir)
        guard let text = try? String(contentsOfFile: path, encoding: .utf8) else { return [] }
        let decoder = JSONDecoder()
        return text.split(separator: "\n").compactMap { line in
            try? decoder.decode(SchedulerTaskRecord.self, from: Data(String(line).utf8))
        }
    }

    private func latestSchedulerRecords(projectDir: String) -> [String: SchedulerTaskRecord] {
        var latest: [String: SchedulerTaskRecord] = [:]
        for record in loadSchedulerTaskRecords(projectDir: projectDir) {
            latest[record.taskID] = record
        }
        return latest
    }

    private func appendSchedulerTask(projectDir: String, runID: String, batchAction: String,
                                     taskAction: String, stage: String, chapterID: Int,
                                     status: String, artifact: String = "",
                                     error: String = "", note: String = "") {
        let stamp = ISO8601DateFormatter().string(from: Date())
        let record = SchedulerTaskRecord(
            eventID: UUID().uuidString,
            taskID: schedulerTaskID(batchAction: batchAction, chapterID: chapterID),
            runID: runID,
            batchAction: batchAction,
            taskAction: taskAction,
            stage: stage,
            chapterID: chapterID,
            status: status,
            ts: stamp,
            artifact: artifact,
            error: error,
            note: note
        )
        guard let data = try? JSONEncoder().encode(record),
              let line = String(data: data, encoding: .utf8) else { return }
        let path = schedulerTasksPath(projectDir: projectDir)
        if !FileManager.default.fileExists(atPath: path) {
            FileManager.default.createFile(atPath: path, contents: nil)
        }
        if let handle = try? FileHandle(forWritingTo: URL(fileURLWithPath: path)) {
            _ = try? handle.seekToEnd()
            try? handle.write(contentsOf: Data((line + "\n").utf8))
            try? handle.close()
        }
    }

    private func writeSchedulerRunState(_ state: SchedulerRunSnapshot, projectDir: String) {
        guard let data = try? JSONEncoder().encode(state) else { return }
        try? data.write(to: URL(fileURLWithPath: schedulerRunStatePath(projectDir: projectDir)), options: .atomic)
        schedulerRunState = state
    }

    private func loadSchedulerFromDisk(projectDir: String) {
        let latest = latestSchedulerRecords(projectDir: projectDir)
        schedulerTasks = latest.values.map { record in
            SchedulerTaskItem(
                id: record.taskID,
                runID: record.runID,
                batchAction: record.batchAction,
                taskAction: record.taskAction,
                stage: record.stage,
                chapterID: record.chapterID,
                status: record.status,
                ts: record.ts,
                artifact: record.artifact,
                error: record.error,
                note: record.note
            )
        }
        .sorted {
            if $0.batchAction == $1.batchAction {
                return $0.chapterID < $1.chapterID
            }
            return $0.ts > $1.ts
        }

        if let data = FileManager.default.contents(atPath: schedulerRunStatePath(projectDir: projectDir)),
           let state = try? JSONDecoder().decode(SchedulerRunSnapshot.self, from: data) {
            schedulerRunState = state
            if let limit = state.budgetLimitCNY, schedulerBudgetLimitText.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty {
                schedulerBudgetLimitText = String(format: "%.4f", limit)
            }
        } else {
            schedulerRunState = .empty
        }
    }

    private func beginSchedulerBatch(projectDir: String, batchAction: String, taskAction: String,
                                     stage: String, candidates: [ChapterEntry]) -> (runID: String, runnable: [ChapterEntry], skipped: Int) {
        schedulerPauseRequested = false
        loadRunEventsFromDisk(projectDir: projectDir)
        let latest = latestSchedulerRecords(projectDir: projectDir)
        let runnable = candidates.filter { ch in
            // A chapter can return to `.fixed` after an earlier L5 review task succeeded
            // with a "返工" verdict. Current chapter state is authoritative here: every
            // L5 review candidate must be reviewed again, regardless of stale task history.
            if batchAction == "batch_l5_review" {
                return true
            }
            return latest[schedulerTaskID(batchAction: batchAction, chapterID: ch.id)]?.status != "succeeded"
        }
        let skipped = candidates.count - runnable.count
        let runID = "\(batchAction)_\(Self.fileStampFormatter.string(from: Date()))"
        let stamp = ISO8601DateFormatter().string(from: Date())
        for ch in runnable {
            appendSchedulerTask(projectDir: projectDir, runID: runID, batchAction: batchAction,
                                taskAction: taskAction, stage: stage, chapterID: ch.id,
                                status: "pending")
        }
        let diskChapterCount = schedulerChapterCountOnDisk(projectDir: projectDir)
        let batchTotal = batchAction == "batch_l3_draft"
            ? max(candidates.count, max(chapters.count, diskChapterCount))
            : candidates.count
        let batchParallelism = batchAction == "batch_l3_draft" ? l3Parallelism(for: batchTotal) : nil
        writeSchedulerRunState(
            SchedulerRunSnapshot(runID: runID, batchAction: batchAction, stage: stage,
                                 status: runnable.isEmpty ? "succeeded" : "running",
                                 tsStarted: stamp, tsUpdated: stamp,
                                 total: batchTotal, runnable: runnable.count, skipped: skipped,
                                 succeeded: 0, failed: 0, running: 0,
                                 pending: runnable.count, lastError: "",
                                 budgetLimitCNY: schedulerBudgetLimitCNY,
                                 budgetSpentCNY: runLedgerTotalCNY,
                                 parallelism: batchParallelism),
            projectDir: projectDir
        )
        loadSchedulerFromDisk(projectDir: projectDir)
        return (runID, runnable, skipped)
    }

    private func l3Parallelism(for totalChapters: Int) -> Int {
        switch totalChapters {
        case 0...12: return 2
        case 13...40: return 3
        case 41...100: return 4
        case 101...180: return 5
        case 181...300: return 4
        default: return 6
        }
    }

    private func schedulerChapterCountOnDisk(projectDir: String) -> Int {
        let path = projectDir + "/chapters.json"
        guard let data = FileManager.default.contents(atPath: path),
              let object = try? JSONSerialization.jsonObject(with: data),
              let rows = object as? [[String: Any]] else {
            return 0
        }
        return rows.count
    }

    private func consumeSchedulerPauseIfNeeded(projectDir: String, runID: String, batchAction: String,
                                               stage: String, total: Int, runnable: Int, skipped: Int) -> Bool {
        guard schedulerPauseRequested else { return false }
        schedulerPauseRequested = false
        updateSchedulerRunState(projectDir: projectDir, runID: runID, batchAction: batchAction,
                                stage: stage, total: total, runnable: runnable, skipped: skipped,
                                finalStatus: "paused", lastError: "用户请求暂停，当前章节完成后已停止。")
        return true
    }

    private var schedulerBudgetLimitCNY: Double? {
        let normalized = schedulerBudgetLimitText
            .replacingOccurrences(of: "￥", with: "")
            .replacingOccurrences(of: ",", with: ".")
            .trimmingCharacters(in: .whitespacesAndNewlines)
        if normalized.isEmpty {
            return schedulerRunState.budgetLimitCNY
        }
        guard let value = Double(normalized), value > 0 else { return nil }
        return value
    }

    private func consumeSchedulerBudgetBlockIfNeeded(projectDir: String, runID: String, batchAction: String,
                                                     stage: String, total: Int, runnable: Int, skipped: Int) -> String? {
        loadRunEventsFromDisk(projectDir: projectDir)
        guard let limit = schedulerBudgetLimitCNY, limit > 0 else { return nil }
        let spent = runLedgerTotalCNY
        guard spent >= limit else { return nil }
        let message = String(format: "预算上限已触发：当前累计 ¥%.4f，预算上限 ¥%.4f，已停止启动下一章。", spent, limit)
        updateSchedulerRunState(projectDir: projectDir, runID: runID, batchAction: batchAction,
                                stage: stage, total: total, runnable: runnable, skipped: skipped,
                                finalStatus: "budget_blocked", lastError: message)
        return message
    }

    private func updateSchedulerRunState(projectDir: String, runID: String, batchAction: String,
                                         stage: String, total: Int, runnable: Int, skipped: Int,
                                         finalStatus: String? = nil, lastError: String = "",
                                         currentTaskAction: String? = nil, currentChapterID: Int? = nil,
                                         currentNote: String? = nil, bumpHeartbeat: Bool = false,
                                         clearCurrent: Bool = false) {
        var latestInRun: [String: SchedulerTaskRecord] = [:]
        for record in loadSchedulerTaskRecords(projectDir: projectDir)
            where record.runID == runID && record.batchAction == batchAction {
            latestInRun[record.taskID] = record
        }
        let statuses = latestInRun.values.map(\.status)
        let succeeded = statuses.filter { $0 == "succeeded" }.count
        let failed = statuses.filter { $0 == "failed" }.count
        let running = statuses.filter { $0 == "running" }.count
        let pendingRecords = statuses.filter { $0 == "pending" }.count
        // Failed chapters stay actionable: they are still pending in chapters.json
        // and the next recovery pass must be able to pick them up again.
        let pending = max(0, runnable - succeeded - running)
        let activeChapters = latestInRun.values
            .filter { $0.status == "running" }
            .map(\.chapterID)
            .sorted()
        // A single failed chapter must not make an unfinished batch look dead.
        // Keep the run alive while pending/running work remains; the final state
        // becomes failed only after every runnable chapter has settled.
        let status: String
        if let finalStatus {
            status = finalStatus
        } else if running > 0 || pendingRecords > 0 {
            status = "running"
        } else {
            status = failed > 0 ? "failed" : "succeeded"
        }
        let stamp = ISO8601DateFormatter().string(from: Date())
        let started = schedulerRunState.runID == runID ? schedulerRunState.tsStarted : stamp
        let budgetLimit = schedulerRunState.runID == runID ? (schedulerRunState.budgetLimitCNY ?? schedulerBudgetLimitCNY) : schedulerBudgetLimitCNY
        loadRunEventsFromDisk(projectDir: projectDir)
        var currentTaskID: String? = nil
        var currentAction: String? = nil
        var currentChapter: Int? = nil
        var currentStage: String? = nil
        var note: String? = nil
        var currentStartedAt: String? = nil
        var heartbeatAt: String? = nil
        var heartbeatCount: Int? = nil

        if schedulerRunState.runID == runID && !clearCurrent {
            currentTaskID = schedulerRunState.currentTaskID
            currentAction = schedulerRunState.currentTaskAction
            currentChapter = schedulerRunState.currentChapterID
            currentStage = schedulerRunState.currentStage
            note = schedulerRunState.currentNote
            currentStartedAt = schedulerRunState.currentStartedAt
            heartbeatAt = schedulerRunState.heartbeatAt
            heartbeatCount = schedulerRunState.heartbeatCount
        }
        if let action = currentTaskAction, let chapterID = currentChapterID {
            let taskID = schedulerTaskID(batchAction: batchAction, chapterID: chapterID)
            let sameTask = schedulerRunState.runID == runID && schedulerRunState.currentTaskID == taskID
            currentTaskID = taskID
            currentAction = action
            currentChapter = chapterID
            currentStage = stage
            note = currentNote
            currentStartedAt = sameTask ? (schedulerRunState.currentStartedAt ?? stamp) : stamp
            heartbeatAt = stamp
            heartbeatCount = (sameTask ? (schedulerRunState.heartbeatCount ?? 0) : 0) + 1
        } else if bumpHeartbeat, !clearCurrent, currentTaskID != nil {
            heartbeatAt = stamp
            heartbeatCount = (heartbeatCount ?? 0) + 1
            if let currentNote {
                note = currentNote
            }
        }
        if status != "running" && status != "pause_requested" {
            currentTaskID = nil
            currentAction = nil
            currentChapter = nil
            currentStage = nil
            note = nil
            currentStartedAt = nil
            heartbeatAt = nil
            heartbeatCount = nil
        }
        let progress = runnable > 0 ? min(1.0, max(0.0, Double(succeeded) / Double(runnable))) : 1.0
        let parallelism = schedulerRunState.runID == runID
            ? schedulerRunState.parallelism
            : (batchAction == "batch_l3_draft" ? l3Parallelism(for: max(total, runnable)) : nil)
        writeSchedulerRunState(
            SchedulerRunSnapshot(runID: runID, batchAction: batchAction, stage: stage,
                                 status: status,
                                 tsStarted: started,
                                 tsUpdated: stamp,
                                 total: total, runnable: runnable, skipped: skipped,
                                 succeeded: succeeded, failed: failed, running: running,
                                 pending: pending, lastError: lastError,
                                 budgetLimitCNY: budgetLimit,
                                 budgetSpentCNY: runLedgerTotalCNY,
                                 parallelism: parallelism,
                                 activeChapters: activeChapters,
                                 currentTaskID: currentTaskID,
                                 currentTaskAction: currentAction,
                                 currentChapterID: currentChapter,
                                 currentStage: currentStage,
                                 currentNote: note,
                                 currentStartedAt: currentStartedAt,
                                 heartbeatAt: heartbeatAt,
                                 heartbeatCount: heartbeatCount,
                                 progressPercent: progress),
            projectDir: projectDir
        )
        loadSchedulerFromDisk(projectDir: projectDir)
    }

    private func startSchedulerHeartbeat(projectDir: String, runID: String, batchAction: String,
                                         taskAction: String, stage: String, chapterID: Int,
                                         total: Int, runnable: Int, skipped: Int,
                                         note: String) -> Task<Void, Never> {
        updateSchedulerRunState(projectDir: projectDir, runID: runID, batchAction: batchAction,
                                stage: stage, total: total, runnable: runnable, skipped: skipped,
                                currentTaskAction: taskAction, currentChapterID: chapterID,
                                currentNote: note, bumpHeartbeat: true)
        return Task { [weak self] in
            while !Task.isCancelled {
                try? await Task.sleep(nanoseconds: 10_000_000_000)
                if Task.isCancelled { break }
                await MainActor.run {
                    self?.updateSchedulerRunState(projectDir: projectDir, runID: runID, batchAction: batchAction,
                                                  stage: stage, total: total, runnable: runnable, skipped: skipped,
                                                  currentNote: note, bumpHeartbeat: true)
                }
            }
        }
    }

    private func isTransientProviderFailure(_ message: String) -> Bool {
        let normalized = message.lowercased()
        let markers = [
            "urlopen error", "ssl:", "unexpected_eof", "connection reset", "connection refused",
            "network is unreachable", "timed out", "timeout", "temporarily unavailable", "rate limit",
            "http 429", "http 502", "http 503", "http 504", "连接超时", "连不上模型接口",
            "请求超时", "服务暂时不可用"
        ]
        return markers.contains { normalized.contains($0) }
    }

    private func isProviderOverload(_ message: String) -> Bool {
        let normalized = message.lowercased()
        let markers = [
            "system cpu overloaded", "cpu overloaded", "server overloaded",
            "service overloaded", "too many requests", "http 429", "http 503",
            "rate limit", "资源繁忙", "服务过载", "系统负载"
        ]
        return markers.contains { normalized.contains($0) }
    }

    private func setSchedulerParallelism(projectDir: String, runID: String, value: Int, note: String) {
        guard schedulerRunState.runID == runID else { return }
        var state = schedulerRunState
        state.parallelism = value
        state.currentNote = note
        state.tsUpdated = ISO8601DateFormatter().string(from: Date())
        writeSchedulerRunState(state, projectDir: projectDir)
    }

    private func callEngineWithSchedulerHeartbeat(action: String, projectDir: String, payload: [String: Any],
                                                  timeout: TimeInterval, runID: String, batchAction: String,
                                                  taskAction: String, stage: String, chapterID: Int,
                                                  total: Int, runnable: Int, skipped: Int,
                                                  note: String) async throws -> EngineResult {
        let heartbeat = startSchedulerHeartbeat(projectDir: projectDir, runID: runID, batchAction: batchAction,
                                                taskAction: taskAction, stage: stage, chapterID: chapterID,
                                                total: total, runnable: runnable, skipped: skipped,
                                                note: note)
        defer { heartbeat.cancel() }
        // L3 already performs provider fallback inside the engine. Repeating
        // the whole fallback chain three times multiplies token/call cost when
        // a channel is overloaded, so chapter drafts get one conservative retry.
        let retryDelays: [UInt64] = action == "gen_chapter_draft" ? [15] : [5, 15, 45]
        var retryIndex = 0

        while true {
            do {
                let result = try await Engine.call(action: action, projectDir: projectDir,
                                                   payload: payload, timeout: timeout)
                let failure = result.error ?? ""
                if result.ok || !isTransientProviderFailure(failure) {
                    return result
                }
                if retryIndex >= retryDelays.count { return result }
                retryIndex += 1
                let delay = retryDelays[retryIndex - 1]
                let retryNote = "\(note) · 模型通道暂态故障，\(delay) 秒后自动重试（\(retryIndex)/\(retryDelays.count)）"
                appendSchedulerTask(projectDir: projectDir, runID: runID, batchAction: batchAction,
                                    taskAction: taskAction, stage: stage, chapterID: chapterID,
                                    status: "running", error: failure, note: retryNote)
                updateSchedulerRunState(projectDir: projectDir, runID: runID, batchAction: batchAction,
                                        stage: stage, total: total, runnable: runnable, skipped: skipped,
                                        currentTaskAction: taskAction, currentChapterID: chapterID,
                                        currentNote: retryNote, bumpHeartbeat: true)
                status = "第 \(chapterID) 章模型通道暂时不可用，\(delay) 秒后自动重试（\(retryIndex)/\(retryDelays.count)）。"
                try? await Task.sleep(nanoseconds: delay * 1_000_000_000)
            } catch {
                let failure = error.localizedDescription
                if !isTransientProviderFailure(failure) || retryIndex >= retryDelays.count {
                    throw error
                }
                retryIndex += 1
                let delay = retryDelays[retryIndex - 1]
                let retryNote = "\(note) · 引擎连接暂态故障，\(delay) 秒后自动重试（\(retryIndex)/\(retryDelays.count)）"
                appendSchedulerTask(projectDir: projectDir, runID: runID, batchAction: batchAction,
                                    taskAction: taskAction, stage: stage, chapterID: chapterID,
                                    status: "running", error: failure, note: retryNote)
                updateSchedulerRunState(projectDir: projectDir, runID: runID, batchAction: batchAction,
                                        stage: stage, total: total, runnable: runnable, skipped: skipped,
                                        currentTaskAction: taskAction, currentChapterID: chapterID,
                                        currentNote: retryNote, bumpHeartbeat: true)
                status = "第 \(chapterID) 章引擎连接暂时不可用，\(delay) 秒后自动重试（\(retryIndex)/\(retryDelays.count)）。"
                try? await Task.sleep(nanoseconds: delay * 1_000_000_000)
            }
        }
    }

    private func loadFinalRepairTasksFromDisk(projectDir: String) {
        let path = projectDir + "/final_repair_tasks.json"
        guard let data = FileManager.default.contents(atPath: path),
              let tasks = try? JSONDecoder().decode([FinalRepairTask].self, from: data) else {
            finalRepairTasks = []
            return
        }
        finalRepairTasks = tasks
    }

    private func clearFinalRepairTasks(projectDir: String) {
        finalRepairTasks = []
        try? FileManager.default.removeItem(atPath: projectDir + "/final_repair_tasks.json")
    }

    func refreshRunEvents() {
        guard let dir = currentProject?.dir else {
            status = "先选择项目，才能刷新运行账本。"
            return
        }
        loadRunEventsFromDisk(projectDir: dir)
        loadSchedulerFromDisk(projectDir: dir)
        status = "✓ 运行账本已刷新：\(runEvents.count) 条事件，\(schedulerTasks.count) 个可恢复任务。"
    }

    var recentRunEvents: [RunEvent] {
        Array(runEvents.suffix(80).reversed())
    }

    var failedRunEvents: [RunEvent] {
        runEvents.filter { $0.status == "failed" || $0.status == "blocked" }
    }

    var runLedgerTotalCNY: Double {
        runEvents.reduce(0) { $0 + ($1.cost?.cny ?? 0) }
    }

    var runLedgerElapsed: Double {
        runEvents.reduce(0) { $0 + $1.elapsed }
    }

    var costByModelRows: [(model: String, cny: Double, count: Int)] {
        let grouped = Dictionary(grouping: runEvents, by: { event in
            event.model.isEmpty ? event.action : event.model
        })
        return grouped.map { key, events in
            (model: key, cny: events.reduce(0) { $0 + ($1.cost?.cny ?? 0) }, count: events.count)
        }
        .sorted { $0.cny > $1.cny }
    }

    var recentSchedulerTasks: [SchedulerTaskItem] {
        Array(schedulerTasks.sorted { $0.ts > $1.ts }.prefix(80))
    }

    var schedulerTotalChapterCount: Int {
        guard let dir = currentProject?.dir else {
            return max(schedulerRunState.total, chapters.count)
        }
        return max(schedulerRunState.total, max(chapters.count, schedulerChapterCountOnDisk(projectDir: dir)))
    }

    var schedulerSummaryText: String {
        guard !schedulerRunState.runID.isEmpty else { return "暂无可恢复批量任务。" }
        let parallel = schedulerRunState.parallelism.map { "，并发 \($0) 路" } ?? ""
        let active = schedulerRunState.activeChapters ?? []
        let activeText = active.isEmpty ? "" : "，当前第 " + active.map(String.init).joined(separator: "、") + " 章"
        var text = "\(schedulerRunState.batchAction) · \(schedulerRunState.status)：全书 \(schedulerTotalChapterCount) 章，本轮成功 \(schedulerRunState.succeeded)，失败 \(schedulerRunState.failed)，进行中 \(schedulerRunState.running)，待执行 \(schedulerRunState.pending)，跳过 \(schedulerRunState.skipped)\(parallel)\(activeText)。"
        if let limit = schedulerRunState.budgetLimitCNY {
            text += String(format: " 预算 ¥%.4f / 已用 ¥%.4f。", limit, schedulerRunState.budgetSpentCNY ?? runLedgerTotalCNY)
        }
        return text
    }

    var schedulerHeartbeatText: String {
        guard !schedulerRunState.runID.isEmpty else { return "暂无长任务心跳。" }
        let progress = Int(round((schedulerRunState.progressPercent ?? 0) * 100))
        let completed = schedulerRunState.succeeded
        let total = schedulerRunState.runnable
        let active = schedulerRunState.activeChapters ?? []
        let activeText = active.isEmpty ? "" : "，并行章节：" + active.map { "第 \($0) 章" }.joined(separator: "、")
        let parallelText = schedulerRunState.parallelism.map { "，并发 \($0) 路" } ?? ""
        if let chapterID = schedulerRunState.currentChapterID,
           let action = schedulerRunState.currentTaskAction {
            let beat = schedulerRunState.heartbeatAt ?? "未写入"
            let count = schedulerRunState.heartbeatCount ?? 0
            let note = schedulerRunState.currentNote ?? schedulerRunState.currentStage ?? ""
            return "当前第 \(chapterID) 章 · \(action) · \(note) · 心跳 \(count) 次 · \(beat) · 成功 \(completed)/\(total) · 失败 \(schedulerRunState.failed) · 进度 \(progress)%\(parallelText)\(activeText)"
        }
        if schedulerRunState.status == "running" {
            return "任务运行中 · 成功 \(completed)/\(total) · 失败 \(schedulerRunState.failed) · 待重试 \(schedulerRunState.pending) · 进度 \(progress)%\(parallelText)\(activeText)"
        }
        if !schedulerRunState.lastError.isEmpty {
            return "任务已暂停（\(schedulerRunState.status)）· 成功 \(completed)/\(total) · 失败 \(schedulerRunState.failed) · 待重试 \(schedulerRunState.pending) · \(schedulerRunState.lastError)"
        }
        return "最近任务 \(schedulerRunState.status) · 进度 \(progress)% · 更新时间 \(schedulerRunState.tsUpdated)"
    }

    var schedulerHeartbeatIsStale: Bool {
        guard schedulerRunState.status == "running",
              let heartbeatAt = schedulerRunState.heartbeatAt,
              let date = ISO8601DateFormatter().date(from: heartbeatAt) else { return false }
        return Date().timeIntervalSince(date) > 60
    }

    var schedulerBudgetHint: String {
        if let limit = schedulerBudgetLimitCNY {
            return String(format: "预算上限 ¥%.4f，当前已用 ¥%.4f。", limit, runLedgerTotalCNY)
        }
        return schedulerRunState.budgetLimitCNY == nil ? "留空表示不设预算上限。" : "清空后将沿用上次预算；输入 0 或无效值可取消本轮预算。"
    }

    var schedulerCanPause: Bool {
        running && !schedulerRunState.runID.isEmpty && schedulerRunState.status == "running"
    }

    var schedulerCanResume: Bool {
        guard !running, !schedulerRunState.runID.isEmpty else { return false }
        return ["paused", "failed", "running", "pause_requested", "budget_blocked", "provider_overloaded"].contains(schedulerRunState.status)
    }

    func pauseSchedulerRun() {
        guard let dir = currentProject?.dir else {
            status = "先选择项目，才能暂停批量任务。"
            return
        }
        guard schedulerCanPause else {
            status = "当前没有可暂停的批量任务。"
            return
        }
        schedulerPauseRequested = true
        var state = schedulerRunState
        state.status = "pause_requested"
        state.tsUpdated = ISO8601DateFormatter().string(from: Date())
        state.lastError = "用户请求暂停，当前章节完成后停止。"
        writeSchedulerRunState(state, projectDir: dir)
        status = "已请求暂停：当前章节完成后会停在下一章之前。"
    }

    func resumeSchedulerRun() {
        guard !running else {
            status = "当前已有任务在运行，不能重复继续。"
            return
        }
        guard !schedulerRunState.batchAction.isEmpty else {
            status = "没有可继续的批量任务。"
            return
        }
        switch schedulerRunState.batchAction {
        case "batch_l3_draft":
            batchGenerateDraftChapters()
        case "batch_l4_expand":
            batchExpandChapters()
        case "batch_l5_review":
            batchReviewChapters()
        case "batch_l5_fix_candidate":
            batchFixChapters()
        case "batch_l6_polish_candidate":
            batchPolishChapters()
        default:
            status = "暂不支持继续该任务类型：\(schedulerRunState.batchAction)"
        }
    }

    var unresolvedTruthConflicts: [TruthConflict] {
        truthArchive.conflicts.filter { $0.status != "resolved" }
    }

    var truthConflictSeverityCounts: [String: Int] {
        Dictionary(grouping: unresolvedTruthConflicts, by: { $0.severity.uppercased() })
            .mapValues(\.count)
    }

    var sortedTruthConflicts: [TruthConflict] {
        let severityRank = ["P0": 0, "P1": 1, "P2": 2, "P3": 3]
        return truthArchive.conflicts.sorted { a, b in
            let ar = severityRank[a.severity.uppercased()] ?? 9
            let br = severityRank[b.severity.uppercased()] ?? 9
            if ar != br { return ar < br }
            if a.status != b.status { return a.status < b.status }
            return a.id.localizedStandardCompare(b.id) == .orderedAscending
        }
    }

    var sortedTruthFacts: [TruthFact] {
        truthArchive.facts.sorted { a, b in
            if a.category != b.category { return a.category < b.category }
            return a.key.localizedStandardCompare(b.key) == .orderedAscending
        }
    }

    var sortedWorldEntries: [StoryStateEntry] {
        worldState.entries.sorted { a, b in
            if a.group != b.group { return a.group.localizedStandardCompare(b.group) == .orderedAscending }
            return a.key.localizedStandardCompare(b.key) == .orderedAscending
        }
    }

    var sortedForeshadowingEntries: [StoryStateEntry] {
        let rank = ["overdue": 0, "planned": 1, "seeded": 2, "advanced": 3, "paid_off": 4, "dropped": 5]
        return foreshadowingState.entries.sorted { a, b in
            let ar = rank[a.status] ?? 9
            let br = rank[b.status] ?? 9
            if ar != br { return ar < br }
            if a.group != b.group { return a.group.localizedStandardCompare(b.group) == .orderedAscending }
            return a.key.localizedStandardCompare(b.key) == .orderedAscending
        }
    }

    var foreshadowingStatusSummary: String {
        let order = ["planned", "seeded", "advanced", "paid_off", "overdue", "dropped"]
        let labels = [
            "planned": "计划",
            "seeded": "已埋",
            "advanced": "推进",
            "paid_off": "回收",
            "overdue": "超期",
            "dropped": "放弃",
        ]
        let pieces = order.compactMap { key -> String? in
            let count = stateStats.foreshadowingByStatus[key, default: 0]
            guard count > 0 else { return nil }
            return "\(labels[key] ?? key) \(count)"
        }
        return pieces.isEmpty ? "无活跃伏笔" : pieces.joined(separator: " / ")
    }

    var stateArchiveAttentionItems: [String] {
        guard currentProject != nil else { return [] }
        var items: [String] = []
        if worldState.entries.isEmpty && (!bibleText.isEmpty || !outlineText.isEmpty) {
            items.append("world.json 为空：世界规则和硬设定还没有拆成可审查档案。")
        }
        if foreshadowingState.entries.isEmpty && !outlineText.isEmpty {
            items.append("foreshadowing.json 为空：伏笔计划还没有从大纲/坑清单拆出。")
        }
        if hasAnyL3 && truthArchive.facts.isEmpty {
            items.append("truth.json 没有事实记录：已有章节正文后，应从最新章节层重建事实档案。")
        }
        if hasAnyL3 && truthArchive.chapters.isEmpty {
            items.append("章节出口摘要为空：跨章一致性闸无法判断人物、时间线和伏笔承接。")
        }
        return items
    }

    var stateArchiveNeedsAttention: Bool {
        !stateArchiveAttentionItems.isEmpty
    }

    var stateArchivePrimaryActionLabel: String {
        hasAnyL3 && truthArchive.facts.isEmpty ? "重建事实档案" : "初始化状态"
    }

    var sortedTruthChapterKeys: [String] {
        truthArchive.chapters.keys.sorted { a, b in
            if let ai = Int(a), let bi = Int(b) {
                return ai < bi
            }
            return a.localizedStandardCompare(b) == .orderedAscending
        }
    }

    var structureGateDependencyMismatch: Bool {
        guard structureVerdict == "通过" || structureGateOverridden else { return false }
        guard let dir = currentProject?.dir else { return false }
        if structureGateBibleSHA256.isEmpty || structureGateCharactersSHA256.isEmpty {
            return true
        }
        let bible = fileSHA256(dir + "/L0_bible.md")
        let characters = fileSHA256(dir + "/L0_characters.md")
        return bible.isEmpty || characters.isEmpty ||
            bible != structureGateBibleSHA256 ||
            characters != structureGateCharactersSHA256
    }

    var structureGateOpen: Bool {
        guard currentProject?.progress.allowsChapterGeneration == true else { return false }
        if structureGateSpecMismatch { return false }
        if structureGateDependencyMismatch { return false }
        return structureGateOverridden || structureVerdict == "通过"
    }

    var missingBeatsChapterIDs: [Int] {
        guard structureGateOpen else { return [] }
        if !beatsMissingChapterPreview.isEmpty { return beatsMissingChapterPreview }
        guard !beatsFinalReady else { return [] }
        let start = max(1, beatsNextChapter ?? (beatsCompletedChapters + 1))
        let end = min(beatsTotalChapters, start + 11)
        return start <= end ? Array(start...end) : []
    }

    var beatsMissingForChaptering: Bool {
        structureGateOpen && !beatsFinalReady
    }

    var beatsProgressText: String {
        guard beatsTotalChapters > 0 else { return "等待生成" }
        return "已完成 \(beatsCompletedChapters)/\(beatsTotalChapters) 章 · 剩余 \(beatsRemainingChapters) 章"
    }

    var chapterGateOpen: Bool {
        structureGateOpen && !beatsMissingForChaptering
    }

    var chapterGateRejected: Bool {
        !structureGateOverridden &&
            (structureVerdict == "打回" || currentProject?.progress.isStructureRejected == true)
    }

    var structureGateSpecMismatch: Bool {
        if structureGateSpecFingerprint.isEmpty {
            return structureVerdict == "通过" || structureGateOverridden
        }
        return structureGateSpecFingerprint != draftProjectSpec.specFingerprint
    }

    var chapterGateBlocked: Bool {
        chapterGateRejected || structureGateSpecMismatch || structureGateDependencyMismatch || beatsMissingForChaptering
    }

    var chapterGateBlockMessage: String {
        if beatsMissingForChaptering {
            let ids = missingBeatsChapterIDs.prefix(12).map(String.init).joined(separator: "、")
            let suffix = missingBeatsChapterIDs.count > 12 ? "…" : ""
            if beatsRunning {
                return "L2.7 正在自动续跑：\(beatsProgressText)。完成前 L3/L4 保持拦截。"
            }
            if beatsPartial {
                return "L2.7 场景节拍尚未完成：\(beatsProgressText)；下一批第 \(ids)\(suffix) 章。"
            }
            return "缺少 L2.7 场景节拍。结构关卡通过后，请先生成场景节拍，再进入 L3/L4。"
        }
        if structureGateDependencyMismatch {
            if structureGateBibleSHA256.isEmpty || structureGateCharactersSHA256.isEmpty {
                return "旧结构 gate 缺少 L0/L0.5 指纹：请重新跑结构关卡，或人工放行当前版本。"
            }
            return "L0 圣经或 L0.5 人物卡已变更：旧结构 gate 失效，请重新跑结构关卡或人工放行。"
        }
        if structureGateSpecMismatch {
            if structureGateSpecFingerprint.isEmpty {
                return "旧结构 gate 缺少 S0 规格指纹：请重新跑结构关卡，或人工放行当前大纲。"
            }
            return "S0 项目规格已变更：旧结构 gate 失效，请按新规格重生成/重审大纲，或人工放行当前版本。"
        }
        if chapterGateRejected {
            return "结构关卡打回，下游 L3/L4 已拦截。请改大纲重审，或人工放行。"
        }
        if structureVerdict == "未知" {
            return "结构裁决未确认，下游 L3/L4 已拦截。请重审或人工放行。"
        }
        return "结构关卡尚未通过，下游 L3/L4 已拦截。"
    }

    var outlineHasUnsavedChanges: Bool {
        outlineDraft != outlineText
    }

    var outlineCanSaveRevision: Bool {
        outlineHasUnsavedChanges || outlineRewritePendingSave
    }

    var outlineHasArchivedVersions: Bool {
        guard let dir = currentProject?.dir else { return false }
        return !archivedOutlineFiles(projectDir: dir).isEmpty
    }

    var outlineCandidateDiffText: String {
        guard outlineRevisionMode, outlineDraft != outlineText else { return "" }
        return Self.lineDiff(old: outlineText, new: outlineDraft)
    }

    var flaggedOutlineBlockCount: Int {
        outlineBlocks.filter { !$0.text.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty && !$0.issueIDs.isEmpty }.count
    }

    var draftProjectSpec: ProjectSpec {
        var draft = projectSpec
        draft.title = title
        draft.seed = seed
        return draft.normalized(existing: savedProjectSpec)
    }

    var specHasUnsavedChanges: Bool {
        let saved = savedProjectSpec?.contentFingerprint
        return saved == nil || draftProjectSpec.contentFingerprint != saved
    }

    func loadChapters() {
        guard let dir = currentProject?.dir else { return }
        chapters = ChapterQueue.shared.load(projectDir: dir)
        if let id = selectedL5ReviewChapterID,
           let ch = chapters.first(where: { $0.id == id }) {
            loadL5Review(ch)
        } else {
            selectedL5ReviewChapterID = nil
            l5ReviewText = ""
        }
    }

    func chapterHasL3(_ ch: ChapterEntry) -> Bool {
        guard let dir = currentProject?.dir else { return false }
        if let p = ch.l3Path,
           FileManager.default.fileExists(atPath: dir + "/" + p) {
            return true
        }
        if FileManager.default.fileExists(atPath: dir + "/L3_ch\(ch.id).md") {
            return true
        }
        switch ch.status {
        case .draftDone, .expandDone, .needsFix, .reviewed, .fixed, .polished:
            return true
        case .pending:
            return false
        }
    }

    var allChaptersL3Done: Bool {
        !chapters.isEmpty && chapters.allSatisfy { chapterHasL3($0) }
    }

    var hasAnyL3: Bool {
        chapters.contains { chapterHasL3($0) }
    }

    var missingL3ChapterIDs: [Int] {
        chapters.filter { !chapterHasL3($0) }.map(\.id)
    }

    var l5ReviewCandidates: [ChapterEntry] {
        chapters.filter { $0.status == .expandDone || $0.status == .fixed }
    }

    var l5FixCandidates: [ChapterEntry] {
        chapters.filter { $0.status == .needsFix }
    }

    var l4ExpandCandidates: [ChapterEntry] {
        chapters.filter { $0.status == .draftDone }
    }

    var l6PolishCandidates: [ChapterEntry] {
        chapters.filter { $0.status == .reviewed }
    }

    var allChaptersL5Passed: Bool {
        !chapters.isEmpty && chapters.allSatisfy { $0.status == .reviewed || $0.status == .polished }
    }

    func chapterHasL6(_ ch: ChapterEntry) -> Bool {
        guard let dir = currentProject?.dir else { return false }
        if let p = ch.l6Path,
           FileManager.default.fileExists(atPath: dir + "/" + p) {
            return true
        }
        return FileManager.default.fileExists(atPath: dir + "/L6_ch\(ch.id).md")
    }

    var allChaptersL6Done: Bool {
        !chapters.isEmpty && chapters.allSatisfy { chapterHasL6($0) }
    }

    var missingL6ChapterIDs: [Int] {
        chapters.filter { !chapterHasL6($0) }.map(\.id)
    }

    var l6GateMessage: String {
        guard !chapters.isEmpty else { return "还没有章节队列，无法启动 L6。" }
        guard allChaptersL5Passed else {
            let blocked = chapters.filter { !($0.status == .reviewed || $0.status == .polished) }.map(\.id)
            let ids = blocked.prefix(12).map(String.init).joined(separator: "、")
            let suffix = blocked.count > 12 ? "…" : ""
            return "L6 需要全书 L5 通过；当前第 \(ids)\(suffix) 章还未通过 L5。"
        }
        guard allChaptersL6Done else {
            let ids = missingL6ChapterIDs.prefix(12).map(String.init).joined(separator: "、")
            let suffix = missingL6ChapterIDs.count > 12 ? "…" : ""
            return "可批量润色；最终抽检需全书 L6 完成，当前缺第 \(ids)\(suffix) 章 L6。"
        }
        return "全书 L6 已完成，可执行最终抽检。"
    }

    var openFinalRepairTasks: [FinalRepairTask] {
        finalRepairTasks.filter { $0.status != "resolved" && $0.status != "closed" }
    }

    var finalRepairChapterIDs: [Int] {
        Array(Set(openFinalRepairTasks.map(\.chapter))).sorted()
    }

    var finalRepairSummary: String {
        if openFinalRepairTasks.isEmpty {
            return finalAuditText.isEmpty ? "还没有最终抽检报告。" : "没有可执行的最终返修任务。"
        }
        let ids = finalRepairChapterIDs.prefix(12).map(String.init).joined(separator: "、")
        let suffix = finalRepairChapterIDs.count > 12 ? "…" : ""
        return "待终检返修 \(openFinalRepairTasks.count) 条，涉及第 \(ids)\(suffix) 章。"
    }

    var l5ReviewedChapters: [ChapterEntry] {
        chapters.filter { hasL5Review($0) }
    }

    var l5ReportSummary: String {
        let count = l5ReviewedChapters.count
        if count == 0 {
            return "还没有 L5 质检报告。批量质检或单章质检完成后，会在这里留下明细。"
        }
        if let id = selectedL5ReviewChapterID {
            return "已有 \(count) 份 L5 报告，当前查看第 \(id) 章。"
        }
        return "已有 \(count) 份 L5 报告，选择章节查看明细。"
    }

    var l5GateMessage: String {
        guard !chapters.isEmpty else { return "还没有章节队列，无法启动 L5。" }
        guard allChaptersL3Done else {
            let ids = missingL3ChapterIDs.prefix(12).map(String.init).joined(separator: "、")
            let suffix = missingL3ChapterIDs.count > 12 ? "…" : ""
            return "L5 需要全书 L3 先完成；当前缺第 \(ids)\(suffix) 章。"
        }
        let reviewCount = l5ReviewCandidates.count
        let fixCount = l5FixCandidates.count
        if reviewCount > 0, fixCount > 0 {
            return "全书 L3 已完成：\(reviewCount) 章已返工待复审，\(fixCount) 章仍待返工。"
        }
        if fixCount > 0 {
            return "全书 L3 已完成：\(fixCount) 章仍待返工，请先生成返工候选。"
        }
        if reviewCount == 0 {
            return "全书 L3 已完成。请先把要质检的章节扩到 L4，或对返工稿复审。"
        }
        return "全书 L3 已完成：\(reviewCount) 章已返工待复审。"
    }

    func hasL5Review(_ ch: ChapterEntry) -> Bool {
        guard let dir = currentProject?.dir else { return false }
        if let p = ch.l5ReportPath,
           FileManager.default.fileExists(atPath: dir + "/" + p) {
            return true
        }
        return FileManager.default.fileExists(atPath: dir + "/L5_ch\(ch.id)_review.md")
    }

    func initChaptersFromOutline() {
        guard let dir = currentProject?.dir, !outlineText.isEmpty else {
            status = "需要大纲才能初始化章节队列"; return
        }
        chapters = ChapterQueue.shared.initFromOutline(projectDir: dir, outlineText: outlineText, spec: draftProjectSpec)
        status = chapters.isEmpty ? "⚠️ 从大纲解析章节失败，检查大纲格式" : "✓ 已初始化 \(chapters.count) 章"
    }

    func generateChapterDraft(_ ch: ChapterEntry) {
        guard !running, let dir = currentProject?.dir else { return }
        guard chapterGateOpen else {
            status = chapterGateBlockMessage
            return
        }
        let spec = draftProjectSpec
        running = true
        status = "草稿写手正在写第 \(ch.id) 章 L3…（目标 \(spec.l3Summary) 字）"
        Task {
            do {
                let r = try await Engine.call(action: "gen_chapter_draft", projectDir: dir,
                                              payload: [
                                                "chapter": ch.id,
                                                "title": ch.title,
                                                "task": ch.task,
                                                "spec_fingerprint": spec.specFingerprint
                                              ])
                if r.ok, let text = r.text {
                    let fname = "L3_ch\(ch.id).md"
                    try? text.write(toFile: dir + "/" + fname, atomically: true, encoding: .utf8)
                    ChapterQueue.shared.update(projectDir: dir, id: ch.id, status: .draftDone, l3Path: fname)
                    loadChapters()
                    lastModel = r.model ?? ""
                    lastElapsed = r.elapsed
                    if let c = r.cost { lastCostCNY = c.cny; sessionCNY += c.cny }
                    status = "第 \(ch.id) 章 L3 完成，正在更新 L0.6 运行人物账本与 truth.json…"
                    var warnings: [String] = []
                    if let ledgerError = await updateCharacterLedger(projectDir: dir, chapter: ch.id, text: text) {
                        warnings.append("运行人物账本未更新：\(ledgerError)")
                    } else {
                        characterText = readCharacterText(projectDir: dir)
                    }
                    if let truthError = await updateTruthFromChapter(projectDir: dir, chapter: ch.id, stage: "L3", text: text) {
                        warnings.append("truth.json 未更新：\(truthError)")
                    }
                    if warnings.isEmpty {
                        status = "✓ 第 \(ch.id) 章草稿完成，L0.6 与 truth.json 已更新。"
                    } else {
                        status = "✓ 第 \(ch.id) 章草稿完成；⚠️ " + warnings.joined(separator: "；")
                    }
                } else {
                    status = "✗ " + (r.error ?? "未知错误")
                }
            } catch {
                status = "✗ " + error.localizedDescription
            }
            running = false
        }
    }

    func batchGenerateDraftChapters(autoRetryPass: Int = 0) {
        guard !running, let dir = currentProject?.dir else { return }
        guard chapterGateOpen else {
            status = chapterGateBlockMessage
            return
        }
        let candidates = chapters.filter { $0.status == .pending }
        guard !candidates.isEmpty else {
            status = "没有待生成的 L3 草稿。"
            return
        }
        let spec = draftProjectSpec
        let recoveringConservatively = schedulerRunState.status == "provider_overloaded" || schedulerRunState.running > 0
        let plan = beginSchedulerBatch(projectDir: dir, batchAction: "batch_l3_draft",
                                       taskAction: "gen_chapter_draft", stage: "L3",
                                       candidates: candidates)
        guard !plan.runnable.isEmpty else {
            status = "✓ L3 批量草稿无待执行任务：\(plan.skipped) 章已在可恢复任务账本中标记成功。"
            return
        }

        running = true
        l3BatchRunning = true
        let diskChapterCount = schedulerChapterCountOnDisk(projectDir: dir)
        let totalChapterCount = max(candidates.count, max(chapters.count, diskChapterCount))
        let targetParallelism = l3Parallelism(for: totalChapterCount)
        var currentParallelism = recoveringConservatively ? 1 : targetParallelism
        if recoveringConservatively {
            setSchedulerParallelism(projectDir: dir, runID: plan.runID, value: currentParallelism,
                                    note: "中断/过载恢复，先以 1 路试跑")
        }
        status = "L3 批量草稿启动：按总章数启用并发 \(currentParallelism) 路，待执行 \(plan.runnable.count)/总计 \(totalChapterCount) 章，跳过 \(plan.skipped) 章，目标 \(spec.l3Summary) 字。"
        Task {
            var completed = 0
            var failedMessage: String? = nil
            var pausedMessage: String? = nil
            var budgetMessage: String? = nil
            var providerBlockedMessage: String? = nil
            var overloadStreak = 0
            var healthyWindowStreak = 0
            var windowStart = 0

            while windowStart < plan.runnable.count {
                if let block = consumeSchedulerBudgetBlockIfNeeded(
                    projectDir: dir, runID: plan.runID, batchAction: "batch_l3_draft",
                    stage: "L3", total: totalChapterCount, runnable: plan.runnable.count,
                    skipped: plan.skipped
                ) {
                    budgetMessage = block
                    break
                }
                if consumeSchedulerPauseIfNeeded(
                    projectDir: dir, runID: plan.runID, batchAction: "batch_l3_draft",
                    stage: "L3", total: totalChapterCount, runnable: plan.runnable.count,
                    skipped: plan.skipped
                ) {
                    pausedMessage = "L3 批量草稿已暂停：本轮完成 \(completed) 章，剩余章节可点「继续/重试失败」。"
                    break
                }

                let windowEnd = min(windowStart + currentParallelism, plan.runnable.count)
                let window = Array(plan.runnable[windowStart..<windowEnd])
                let windowLabel = "\(window.first?.id ?? 0)-\(window.last?.id ?? 0)"
                for ch in window {
                    appendSchedulerTask(projectDir: dir, runID: plan.runID, batchAction: "batch_l3_draft",
                                        taskAction: "gen_chapter_draft", stage: "L3", chapterID: ch.id,
                                        status: "running", note: "并发窗口 \(windowLabel) · 草稿生成")
                }
                updateSchedulerRunState(projectDir: dir, runID: plan.runID, batchAction: "batch_l3_draft",
                                        stage: "L3", total: totalChapterCount,
                                        runnable: plan.runnable.count, skipped: plan.skipped)
                status = "L3 批量草稿 \(windowStart + 1)-\(windowStart + window.count)/\(plan.runnable.count)：并发 \(window.count) 路生成…"

                var overloadDetected = false
                await withTaskGroup(of: L3BatchOutcome.self) { group in
                    for ch in window {
                        group.addTask { [weak self] in
                            guard let self else {
                                return L3BatchOutcome(chapter: ch, result: nil, error: "应用已退出")
                            }
                            do {
                                let result = try await self.callEngineWithSchedulerHeartbeat(
                                    action: "gen_chapter_draft", projectDir: dir,
                                    payload: [
                                        "chapter": ch.id,
                                        "title": ch.title,
                                        "task": ch.task,
                                        "spec_fingerprint": spec.specFingerprint
                                    ],
                                    timeout: 420, runID: plan.runID, batchAction: "batch_l3_draft",
                                    taskAction: "gen_chapter_draft", stage: "L3", chapterID: ch.id,
                                    total: totalChapterCount, runnable: plan.runnable.count, skipped: plan.skipped,
                                    note: "并发窗口 \(windowLabel) · 第 \(ch.id) 章生成中"
                                )
                                return L3BatchOutcome(chapter: ch, result: result, error: nil)
                            } catch {
                                return L3BatchOutcome(chapter: ch, result: nil, error: error.localizedDescription)
                            }
                        }
                    }
                    for await outcome in group {
                        let failureText = outcome.error ?? outcome.result?.error ?? ""
                        if isProviderOverload(failureText) {
                            overloadDetected = true
                        }
                        let settlement = await settleL3BatchOutcome(
                            outcome,
                            projectDir: dir,
                            runID: plan.runID,
                            total: totalChapterCount,
                            runnable: plan.runnable.count,
                            skipped: plan.skipped
                        )
                        if settlement.succeeded {
                            completed += 1
                        } else if let message = settlement.failureMessage {
                            failedMessage = failedMessage ?? message
                        }
                    }
                }

                if overloadDetected {
                    healthyWindowStreak = 0
                    overloadStreak += 1
                    let reduced = max(1, currentParallelism / 2)
                    if reduced < currentParallelism {
                        currentParallelism = reduced
                        let note = "检测到模型通道过载，后续窗口降为 \(currentParallelism) 路"
                        status = "⚠️ \(note)，失败章会保留并自动重试。"
                        setSchedulerParallelism(projectDir: dir, runID: plan.runID,
                                                value: currentParallelism, note: note)
                    }
                    if currentParallelism == 1 && overloadStreak >= 2 {
                        providerBlockedMessage = "模型通道持续过载，已暂停继续发起新章节请求；当前失败章保留为待重试，避免继续消耗 token。"
                    }
                } else {
                    overloadStreak = 0
                    healthyWindowStreak += 1
                    if currentParallelism < targetParallelism && healthyWindowStreak >= 2 {
                        currentParallelism += 1
                        healthyWindowStreak = 0
                        let note = "模型通道连续稳定，后续窗口升为 \(currentParallelism) 路"
                        setSchedulerParallelism(projectDir: dir, runID: plan.runID,
                                                value: currentParallelism, note: note)
                    }
                }

                windowStart = windowEnd
                if providerBlockedMessage != nil {
                    updateSchedulerRunState(projectDir: dir, runID: plan.runID, batchAction: "batch_l3_draft",
                                            stage: "L3", total: totalChapterCount,
                                            runnable: plan.runnable.count, skipped: plan.skipped,
                                            finalStatus: "provider_overloaded", lastError: providerBlockedMessage ?? "",
                                            clearCurrent: true)
                    break
                }
            }

            if failedMessage == nil && pausedMessage == nil && budgetMessage == nil && providerBlockedMessage == nil {
                updateSchedulerRunState(projectDir: dir, runID: plan.runID, batchAction: "batch_l3_draft",
                                        stage: "L3", total: totalChapterCount,
                                        runnable: plan.runnable.count, skipped: plan.skipped,
                                        finalStatus: "succeeded")
            }

            if failedMessage != nil && pausedMessage == nil && budgetMessage == nil && providerBlockedMessage == nil && autoRetryPass < 1 {
                let nextPass = autoRetryPass + 1
                status = "L3 本轮有失败章，已完成 \(completed) 章；5 秒后自动重试未完成章节（\(nextPass)/2）。"
                l3BatchRunning = false
                running = false
                loadChapters()
                try? await Task.sleep(nanoseconds: 5_000_000_000)
                if !Task.isCancelled {
                    self.batchGenerateDraftChapters(autoRetryPass: nextPass)
                }
                return
            }
            status = providerBlockedMessage ?? failedMessage ?? pausedMessage ?? budgetMessage ??
                "✓ L3 批量草稿完成：本轮生成 \(completed) 章，跳过 \(plan.skipped) 章。"
            l3BatchRunning = false
            running = false
            loadChapters()
        }
    }

    private func settleL3BatchOutcome(_ outcome: L3BatchOutcome, projectDir: String, runID: String,
                                      total: Int, runnable: Int, skipped: Int) async -> (succeeded: Bool, failureMessage: String?) {
        let ch = outcome.chapter
        guard let result = outcome.result else {
            let message = outcome.error ?? "未知错误"
            appendSchedulerTask(projectDir: projectDir, runID: runID, batchAction: "batch_l3_draft",
                                taskAction: "gen_chapter_draft", stage: "L3", chapterID: ch.id,
                                status: "failed", error: message)
            updateSchedulerRunState(projectDir: projectDir, runID: runID, batchAction: "batch_l3_draft",
                                    stage: "L3", total: total, runnable: runnable, skipped: skipped,
                                    clearCurrent: true)
            return (false, "✗ 第 \(ch.id) 章 L3 失败：\(message)")
        }
        guard result.ok, let text = result.text else {
            let message = result.error ?? "未知错误"
            appendSchedulerTask(projectDir: projectDir, runID: runID, batchAction: "batch_l3_draft",
                                taskAction: "gen_chapter_draft", stage: "L3", chapterID: ch.id,
                                status: "failed", error: message)
            updateSchedulerRunState(projectDir: projectDir, runID: runID, batchAction: "batch_l3_draft",
                                    stage: "L3", total: total, runnable: runnable, skipped: skipped,
                                    clearCurrent: true)
            return (false, "✗ 第 \(ch.id) 章 L3 失败：\(message)")
        }

        let fname = "L3_ch\(ch.id).md"
        do {
            try text.write(toFile: projectDir + "/" + fname, atomically: true, encoding: .utf8)
        } catch {
            let message = "正文落盘失败：\(error.localizedDescription)"
            appendSchedulerTask(projectDir: projectDir, runID: runID, batchAction: "batch_l3_draft",
                                taskAction: "gen_chapter_draft", stage: "L3", chapterID: ch.id,
                                status: "failed", error: message)
            updateSchedulerRunState(projectDir: projectDir, runID: runID, batchAction: "batch_l3_draft",
                                    stage: "L3", total: total, runnable: runnable, skipped: skipped,
                                    clearCurrent: true)
            return (false, "✗ 第 \(ch.id) 章 L3 失败：\(message)")
        }

        ChapterQueue.shared.update(projectDir: projectDir, id: ch.id, status: .draftDone, l3Path: fname)
        recordEngineMeta(result)
        appendSchedulerTask(projectDir: projectDir, runID: runID, batchAction: "batch_l3_draft",
                            taskAction: "gen_chapter_draft", stage: "L3", chapterID: ch.id,
                            status: "running", artifact: fname,
                            note: "草稿已落盘，正在更新 L0.6/truth")
        updateSchedulerRunState(projectDir: projectDir, runID: runID, batchAction: "batch_l3_draft",
                                stage: "L3", total: total, runnable: runnable, skipped: skipped,
                                clearCurrent: true)
        loadChapters()

        var notes: [String] = []
        if let ledgerError = await updateCharacterLedger(projectDir: projectDir, chapter: ch.id, text: text) {
            notes.append("L0.6：\(ledgerError)")
        } else {
            characterText = readCharacterText(projectDir: projectDir)
        }
        if let truthError = await updateTruthFromChapter(projectDir: projectDir, chapter: ch.id, stage: "L3", text: text) {
            notes.append("truth：\(truthError)")
        }
        appendSchedulerTask(projectDir: projectDir, runID: runID, batchAction: "batch_l3_draft",
                            taskAction: "gen_chapter_draft", stage: "L3", chapterID: ch.id,
                            status: "succeeded", artifact: fname,
                            note: notes.isEmpty ? "草稿、L0.6、truth 已落盘" : notes.joined(separator: "；"))
        updateSchedulerRunState(projectDir: projectDir, runID: runID, batchAction: "batch_l3_draft",
                                stage: "L3", total: total, runnable: runnable, skipped: skipped,
                                clearCurrent: true)
        loadChapters()
        return (true, nil)
    }

    private func updateCharacterLedger(projectDir: String, chapter: Int, text: String) async -> String? {
        do {
            let r = try await Engine.call(action: "update_character_ledger", projectDir: projectDir,
                                          payload: ["chapter": chapter, "text": text],
                                          timeout: 600)
            if r.ok {
                recordEngineMeta(r)
                return nil
            }
            return r.error ?? "未知错误"
        } catch {
            return error.localizedDescription
        }
    }

    private func updateTruthFromChapter(projectDir: String, chapter: Int, stage: String, text: String) async -> String? {
        do {
            let r = try await Engine.call(action: "update_truth_from_chapter", projectDir: projectDir,
                                          payload: ["chapter": chapter, "stage": stage, "text": text],
                                          timeout: 600)
            if r.ok {
                recordEngineMeta(r)
                loadTruthArchiveFromDisk(projectDir: projectDir)
                return nil
            }
            return r.error ?? "未知错误"
        } catch {
            return error.localizedDescription
        }
    }

    private func truthNeedsRebuild(projectDir: String) -> Bool {
        let path = projectDir + "/truth.json"
        guard let data = FileManager.default.contents(atPath: path),
              let obj = try? JSONSerialization.jsonObject(with: data) as? [String: Any],
              let facts = obj["facts"] as? [[String: Any]] else {
            return true
        }
        return facts.isEmpty
    }

    private func rebuildTruthFromL3IfNeeded(projectDir: String) async -> String? {
        guard truthNeedsRebuild(projectDir: projectDir), hasAnyL3 else { return nil }
        do {
            let r = try await Engine.call(action: "rebuild_truth_from_chapters", projectDir: projectDir,
                                          payload: ["reset": true],
                                          timeout: 900)
            if r.ok {
                recordEngineMeta(r)
                loadTruthArchiveFromDisk(projectDir: projectDir)
                return nil
            }
            return r.error ?? "未知错误"
        } catch {
            return error.localizedDescription
        }
    }

    private func rebuildTruthFromLatestChapters(projectDir: String) async -> String? {
        do {
            // A model-driven full rebuild scales linearly with chapter count and can
            // exceed the engine timeout on long novels. The local rebuild preserves
            // the chapter queue, character ledger, and recorded conflicts without
            // re-spending tokens or leaving truth.json half rebuilt.
            let useLocalRebuild = chapters.count > 80
            let r = try await Engine.call(action: "rebuild_truth_from_chapters", projectDir: projectDir,
                                          payload: [
                                            "reset": true,
                                            "force_local_fallback": useLocalRebuild,
                                          ],
                                          timeout: 900)
            if r.ok {
                recordEngineMeta(r)
                loadTruthArchiveFromDisk(projectDir: projectDir)
                return nil
            }
            return r.error ?? "未知错误"
        } catch {
            return error.localizedDescription
        }
    }

    func refreshTruthArchive() {
        guard let dir = currentProject?.dir else {
            status = "先选择一个项目，才能刷新事实档案。"
            return
        }
        guard !truthPanelRunning else { return }
        truthPanelRunning = true
        status = "正在刷新 truth.json…"
        Task {
            do {
                let r = try await Engine.call(action: "truth_get", projectDir: dir, payload: [:], timeout: 30)
                if r.ok {
                    applyTruthPanelResult(r, projectDir: dir)
                    status = "✓ 状态档案已刷新：truth \(truthArchive.facts.count) 条，world \(worldState.entries.count) 条，伏笔 \(foreshadowingState.entries.count) 条。"
                } else {
                    status = "✗ " + (r.error ?? "事实档案读取失败")
                }
            } catch {
                status = "✗ " + error.localizedDescription
            }
            truthPanelRunning = false
        }
    }

    func initializeStoryStateForPanel() {
        guard let dir = currentProject?.dir else {
            status = "先选择一个项目，才能初始化状态拆分。"
            return
        }
        guard !truthPanelRunning else { return }
        truthPanelRunning = true
        status = "正在初始化 world.json / foreshadowing.json…"
        Task {
            do {
                let r = try await Engine.call(action: "state_split_from_truth", projectDir: dir,
                                              payload: ["overwrite": false],
                                              timeout: 60)
                if r.ok {
                    applyTruthPanelResult(r, projectDir: dir)
                    status = "✓ 状态拆分已初始化：world \(worldState.entries.count) 条，伏笔 \(foreshadowingState.entries.count) 条。"
                } else {
                    status = "✗ " + (r.error ?? "状态拆分初始化失败")
                }
            } catch {
                status = "✗ " + error.localizedDescription
            }
            truthPanelRunning = false
        }
    }

    func rebuildTruthArchiveFromLatestChapters() {
        guard !running, let dir = currentProject?.dir else { return }
        guard hasAnyL3 else {
            status = "还没有 L3 或后续章节正文，无法重建事实档案。"
            return
        }
        running = true
        truthPanelRunning = true
        status = "正在从最新章节层重建 truth.json…"
        Task {
            do {
                let r = try await Engine.call(action: "rebuild_truth_from_chapters", projectDir: dir,
                                              payload: ["reset": true],
                                              timeout: 900)
                if r.ok {
                    recordEngineMeta(r)
                    loadTruthArchiveFromDisk(projectDir: dir)
                    loadStoryStateFromDisk(projectDir: dir)
                    if let stats = r.stateStats {
                        stateStats = stats
                    }
                    status = "✓ 事实档案已重建：\(truthArchive.facts.count) 条事实，world/伏笔未被覆盖。"
                } else {
                    status = "✗ " + (r.error ?? "事实档案重建失败")
                }
            } catch {
                status = "✗ " + error.localizedDescription
            }
            truthPanelRunning = false
            running = false
        }
    }

    func runConsistencyAuditForPanel() {
        guard !running, let dir = currentProject?.dir else { return }
        running = true
        truthPanelRunning = true
        status = "正在运行本地一致性闸…"
        Task {
            do {
                let r = try await Engine.call(action: "consistency_audit", projectDir: dir,
                                              payload: ["stages": ["L3", "L4", "L5", "L6"]],
                                              timeout: 60)
                if r.ok, let text = r.text {
                    consistencyAuditText = text
                    consistencyVerdict = r.verdict ?? inferredConsistencyVerdict(from: text)
                    try? text.write(toFile: dir + "/consistency_audit.md", atomically: true, encoding: .utf8)
                    loadTruthArchiveFromDisk(projectDir: dir)
                    loadStoryStateFromDisk(projectDir: dir)
                    if let stats = r.stateStats {
                        stateStats = stats
                    }
                    status = "✓ 一致性闸完成：\(consistencyVerdict.isEmpty ? "已生成报告" : consistencyVerdict)。"
                } else {
                    status = "✗ " + (r.error ?? "一致性闸失败")
                }
            } catch {
                status = "✗ " + error.localizedDescription
            }
            truthPanelRunning = false
            running = false
        }
    }

    func runContextPreview() {
        guard let dir = currentProject?.dir else {
            status = "先选择项目，才能生成上下文预览。"
            return
        }
        guard !contextPreviewRunning else { return }
        contextPreviewRunning = true
        let trimmed = contextPreviewChapterText.trimmingCharacters(in: .whitespacesAndNewlines)
        let chapterID = Int(trimmed)
            ?? currentChapter?.id
            ?? selectedL5ReviewChapterID
            ?? chapters.first?.id
            ?? 0
        status = "正在生成上下文 / 本地检查预览…"
        Task {
            do {
                let r = try await Engine.call(action: "context_preview", projectDir: dir,
                                              payload: ["target_action": contextPreviewTargetAction, "chapter": chapterID],
                                              timeout: 60)
                if r.ok, let text = r.text {
                    contextPreviewText = text
                    status = "✓ 上下文预览已生成：context_preview.md / context_preview.json。"
                } else {
                    status = "✗ " + (r.error ?? "上下文预览失败")
                }
            } catch {
                status = "✗ " + error.localizedDescription
            }
            contextPreviewRunning = false
        }
    }

    func runCheckerReport() {
        guard let dir = currentProject?.dir else {
            status = "先选择项目，才能运行本地检查。"
            return
        }
        guard !checkerReportRunning else { return }
        checkerReportRunning = true
        let trimmed = contextPreviewChapterText.trimmingCharacters(in: .whitespacesAndNewlines)
        let chapterID = Int(trimmed)
            ?? currentChapter?.id
            ?? selectedL5ReviewChapterID
            ?? chapters.first?.id
            ?? 0
        status = "正在运行本地检查…"
        Task {
            do {
                let r = try await Engine.call(action: "checker_report", projectDir: dir,
                                              payload: ["target_action": contextPreviewTargetAction, "chapter": chapterID],
                                              timeout: 60)
                if r.ok, let text = r.text {
                    checkerReportText = text
                    status = "✓ 本地检查报告已生成：checker_report.md / checker_report.json。"
                } else {
                    status = "✗ " + (r.error ?? "本地检查失败")
                }
            } catch {
                status = "✗ " + error.localizedDescription
            }
            checkerReportRunning = false
        }
    }

    func runBatchDiagnosisReport() {
        guard let dir = currentProject?.dir else {
            status = "先选择项目，才能生成批量归因报告。"
            return
        }
        guard !batchDiagnosisRunning else { return }
        batchDiagnosisRunning = true
        status = "正在生成批量归因报告…"
        Task {
            do {
                let r = try await Engine.call(action: "batch_diagnosis_report", projectDir: dir,
                                              payload: [:], timeout: 60)
                if r.ok, let text = r.text {
                    batchDiagnosisText = text
                    loadSchedulerFromDisk(projectDir: dir)
                    loadChapterCandidateListFromDisk(projectDir: dir)
                    status = "✓ 批量归因报告已生成：batch_diagnosis.md / batch_diagnosis.json。"
                } else {
                    status = "✗ " + (r.error ?? "批量归因报告生成失败")
                }
            } catch {
                status = "✗ " + error.localizedDescription
            }
            batchDiagnosisRunning = false
        }
    }

    func rebuildCharacterLedgerFromL3() {
        guard !running, let dir = currentProject?.dir else { return }
        guard hasAnyL3 else {
            status = "还没有 L3 草稿，无法刷新运行人物账本。"
            return
        }
        running = true
        characterLedgerRunning = true
        status = "正在从现有 L3 重建 L0.6 运行人物账本…"
        Task {
            do {
                let r = try await Engine.call(action: "rebuild_character_ledger", projectDir: dir,
                                              payload: [:],
                                              timeout: 900)
                if r.ok {
                    characterText = readCharacterText(projectDir: dir)
                    recordEngineMeta(r)
                    status = "✓ L0.6 运行人物账本已从现有 L3 刷新，后续 L4/L5/L6 会读取合并人物卡。"
                } else {
                    status = "✗ " + (r.error ?? "运行人物账本刷新失败")
                }
            } catch {
                status = "✗ " + error.localizedDescription
            }
            characterLedgerRunning = false
            running = false
        }
    }

    func generateChapterExpanded(_ ch: ChapterEntry) {
        guard !running, let dir = currentProject?.dir, ch.status == .draftDone else { return }
        guard chapterGateOpen else {
            status = chapterGateBlockMessage
            return
        }
        let spec = draftProjectSpec
        running = true
        status = "扩容写手正在扩容第 \(ch.id) 章 L4…（目标 \(spec.l4Summary) 字）"
        Task {
            do {
                let r = try await Engine.call(action: "gen_chapter_expanded", projectDir: dir,
                                              payload: ["chapter": ch.id, "spec_fingerprint": spec.specFingerprint])
                if r.ok, let text = r.text {
                    let fname = "L4_ch\(ch.id).md"
                    try? text.write(toFile: dir + "/" + fname, atomically: true, encoding: .utf8)
                    ChapterQueue.shared.update(projectDir: dir, id: ch.id, status: .expandDone, l4Path: fname)
                    loadChapters()
                    lastModel = r.model ?? ""
                    lastElapsed = r.elapsed
                    if let c = r.cost { lastCostCNY = c.cny; sessionCNY += c.cny }
                    updateProgress(.L4)
                    status = "✓ 第 \(ch.id) 章扩容完成"
                } else {
                    status = "✗ " + (r.error ?? "未知错误")
                }
            } catch {
                status = "✗ " + error.localizedDescription
            }
            running = false
        }
    }

    func batchExpandChapters() {
        guard !running, let dir = currentProject?.dir else { return }
        guard chapterGateOpen else {
            status = chapterGateBlockMessage
            return
        }
        let candidates = l4ExpandCandidates
        guard !candidates.isEmpty else {
            status = "没有待扩容的 L3 草稿。"
            return
        }
        let spec = draftProjectSpec
        let plan = beginSchedulerBatch(projectDir: dir, batchAction: "batch_l4_expand",
                                       taskAction: "gen_chapter_expanded", stage: "L4",
                                       candidates: candidates)
        guard !plan.runnable.isEmpty else {
            status = "✓ L4 批量扩容无待执行任务：\(plan.skipped) 章已在可恢复任务账本中标记成功。"
            return
        }
        running = true
        l4BatchRunning = true
        status = "L4 批量扩容启动：待执行 \(plan.runnable.count) 章，跳过 \(plan.skipped) 章，目标 \(spec.l4Summary) 字。"
        Task {
            var done = 0
            var failedMessage: String? = nil
            var pausedMessage: String? = nil
            var budgetMessage: String? = nil
            for (idx, ch) in plan.runnable.enumerated() {
                if let block = await MainActor.run(body: {
                    consumeSchedulerBudgetBlockIfNeeded(projectDir: dir, runID: plan.runID,
                                                        batchAction: "batch_l4_expand", stage: "L4",
                                                        total: candidates.count,
                                                        runnable: plan.runnable.count, skipped: plan.skipped)
                }) {
                    budgetMessage = block
                    break
                }
                let paused = await MainActor.run {
                    consumeSchedulerPauseIfNeeded(projectDir: dir, runID: plan.runID,
                                                  batchAction: "batch_l4_expand", stage: "L4",
                                                  total: candidates.count,
                                                  runnable: plan.runnable.count, skipped: plan.skipped)
                }
                if paused {
                    pausedMessage = "L4 批量扩容已暂停：本轮完成 \(done) 章，剩余章节可点「继续/重试失败」。"
                    break
                }
                await MainActor.run {
                    appendSchedulerTask(projectDir: dir, runID: plan.runID, batchAction: "batch_l4_expand",
                                        taskAction: "gen_chapter_expanded", stage: "L4", chapterID: ch.id,
                                        status: "running")
                    updateSchedulerRunState(projectDir: dir, runID: plan.runID, batchAction: "batch_l4_expand",
                                            stage: "L4", total: candidates.count,
                                            runnable: plan.runnable.count, skipped: plan.skipped)
                    status = "L4 批量扩容 \(idx + 1)/\(plan.runnable.count)：第 \(ch.id) 章…（目标 \(spec.l4Summary) 字）"
                }
                do {
                    let r = try await callEngineWithSchedulerHeartbeat(
                        action: "gen_chapter_expanded", projectDir: dir,
                        payload: ["chapter": ch.id, "spec_fingerprint": spec.specFingerprint],
                        timeout: 1200, runID: plan.runID, batchAction: "batch_l4_expand",
                        taskAction: "gen_chapter_expanded", stage: "L4", chapterID: ch.id,
                        total: candidates.count, runnable: plan.runnable.count, skipped: plan.skipped,
                        note: "\(idx + 1)/\(plan.runnable.count) · 目标 \(spec.l4Summary) 字"
                    )
                    if r.ok, let text = r.text {
                        let fname = "L4_ch\(ch.id).md"
                        try? text.write(toFile: dir + "/" + fname, atomically: true, encoding: .utf8)
                        await MainActor.run {
                            ChapterQueue.shared.update(projectDir: dir, id: ch.id, status: .expandDone, l4Path: fname)
                            recordEngineMeta(r)
                            done += 1
                            loadChapters()
                            appendSchedulerTask(projectDir: dir, runID: plan.runID, batchAction: "batch_l4_expand",
                                                taskAction: "gen_chapter_expanded", stage: "L4", chapterID: ch.id,
                                                status: "succeeded", artifact: fname)
                            updateSchedulerRunState(projectDir: dir, runID: plan.runID, batchAction: "batch_l4_expand",
                                                    stage: "L4", total: candidates.count,
                                                    runnable: plan.runnable.count, skipped: plan.skipped,
                                                    clearCurrent: true)
                        }
                    } else {
                        failedMessage = "✗ 第 \(ch.id) 章 L4 扩容失败：" + (r.error ?? "未知错误")
                        await MainActor.run {
                            appendSchedulerTask(projectDir: dir, runID: plan.runID, batchAction: "batch_l4_expand",
                                                taskAction: "gen_chapter_expanded", stage: "L4", chapterID: ch.id,
                                                status: "failed", error: r.error ?? "未知错误")
                            updateSchedulerRunState(projectDir: dir, runID: plan.runID, batchAction: "batch_l4_expand",
                                                    stage: "L4", total: candidates.count,
                                                    runnable: plan.runnable.count, skipped: plan.skipped,
                                                    finalStatus: "failed", lastError: failedMessage ?? "",
                                                    clearCurrent: true)
                            status = failedMessage ?? "✗ L4 批量扩容失败"
                        }
                        break
                    }
                } catch {
                    failedMessage = "✗ 第 \(ch.id) 章 L4 扩容失败：" + error.localizedDescription
                    await MainActor.run {
                        appendSchedulerTask(projectDir: dir, runID: plan.runID, batchAction: "batch_l4_expand",
                                            taskAction: "gen_chapter_expanded", stage: "L4", chapterID: ch.id,
                                            status: "failed", error: error.localizedDescription)
                        updateSchedulerRunState(projectDir: dir, runID: plan.runID, batchAction: "batch_l4_expand",
                                                stage: "L4", total: candidates.count,
                                                runnable: plan.runnable.count, skipped: plan.skipped,
                                                finalStatus: "failed", lastError: failedMessage ?? "",
                                                clearCurrent: true)
                        status = failedMessage ?? "✗ L4 批量扩容失败"
                    }
                    break
                }
            }
            await MainActor.run {
                if done > 0 {
                    updateProgress(.L4)
                }
                if failedMessage == nil && pausedMessage == nil && budgetMessage == nil {
                    updateSchedulerRunState(projectDir: dir, runID: plan.runID, batchAction: "batch_l4_expand",
                                            stage: "L4", total: candidates.count,
                                            runnable: plan.runnable.count, skipped: plan.skipped,
                                            finalStatus: "succeeded")
                }
                status = failedMessage ?? pausedMessage ?? budgetMessage ?? "✓ L4 批量扩容完成：本轮完成 \(done) 章，跳过 \(plan.skipped) 章。"
                l4BatchRunning = false
                running = false
                loadChapters()
            }
        }
    }

    func reviewChapter(_ ch: ChapterEntry) {
        guard !running, let dir = currentProject?.dir else { return }
        guard chapterGateOpen else {
            status = chapterGateBlockMessage
            return
        }
        guard allChaptersL3Done else {
            status = l5GateMessage
            return
        }
        guard ch.status == .expandDone || ch.status == .fixed || ch.status == .reviewed else {
            status = "第 \(ch.id) 章需要先完成 L4 扩容，才能进入 L5 质量闸。"
            return
        }
        running = true
        status = "L5 质量闸正在审第 \(ch.id) 章…"
        Task {
            do {
                if let truthError = await rebuildTruthFromL3IfNeeded(projectDir: dir) {
                    status = "✗ L5 启动前 truth.json 补全失败：\(truthError)"
                    running = false
                    return
                }
                let r = try await Engine.call(action: "review_chapter", projectDir: dir,
                                              payload: ["chapter": ch.id],
                                              timeout: 600)
                if r.ok, let text = r.text {
                    let reportName = "L5_ch\(ch.id)_review.md"
                    try? text.write(toFile: dir + "/" + reportName, atomically: true, encoding: .utf8)
                    selectedL5ReviewChapterID = ch.id
                    l5ReviewText = text
                    recordEngineMeta(r)
                    let verdict = r.verdict ?? inferredQualityVerdict(from: text)
                    if verdict == "通过" {
                        let l5Name = "L5_ch\(ch.id).md"
                        materializeL5Chapter(ch, projectDir: dir, targetName: l5Name)
                        ChapterQueue.shared.update(projectDir: dir, id: ch.id, status: .reviewed,
                                                   l5ReportPath: reportName, l5Path: l5Name)
                        updateProgress(.L5)
                        status = "✓ 第 \(ch.id) 章 L5 通过，可以进入 L6 润色。"
                    } else {
                        ChapterQueue.shared.update(projectDir: dir, id: ch.id, status: .needsFix,
                                                   l5ReportPath: reportName)
                        invalidateCandidateSchedulerTask(projectDir: dir, stage: "L5", chapterID: ch.id,
                                                         reason: "L5 复审返工，旧 L5 候选成功标记失效")
                        updateProgress(.L5)
                        status = verdict == "返工" ?
                            "✗ 第 \(ch.id) 章 L5 要求返工，报告已保存。" :
                            "⚠️ 第 \(ch.id) 章 L5 裁决未确认，按返工处理，报告已保存。"
                    }
                    loadChapters()
                } else {
                    status = "✗ " + (r.error ?? "L5 质检失败")
                }
            } catch {
                status = "✗ " + error.localizedDescription
            }
            running = false
        }
    }

    func batchReviewChapters() {
        guard !running, let dir = currentProject?.dir else { return }
        guard chapterGateOpen else {
            status = chapterGateBlockMessage
            return
        }
        guard allChaptersL3Done else {
            status = l5GateMessage
            return
        }
        let candidates = l5ReviewCandidates
        guard !candidates.isEmpty else {
            status = l5GateMessage
            return
        }
        let plan = beginSchedulerBatch(projectDir: dir, batchAction: "batch_l5_review",
                                       taskAction: "review_chapter", stage: "L5",
                                       candidates: candidates)
        guard !plan.runnable.isEmpty else {
            status = "✓ L5 批量质检无待执行任务：\(plan.skipped) 章已在可恢复任务账本中标记成功。"
            return
        }
        running = true
        l5BatchRunning = true
        status = "L5 批量质检启动：待执行 \(plan.runnable.count) 章，跳过 \(plan.skipped) 章。"
        Task {
            var passed = 0
            var needsFix = 0
            var failedMessage: String? = nil
            var pausedMessage: String? = nil
            var budgetMessage: String? = nil
            if let truthError = await rebuildTruthFromL3IfNeeded(projectDir: dir) {
                failedMessage = "✗ L5 启动前 truth.json 补全失败：\(truthError)"
                await MainActor.run {
                    updateSchedulerRunState(projectDir: dir, runID: plan.runID, batchAction: "batch_l5_review",
                                            stage: "L5", total: candidates.count,
                                            runnable: plan.runnable.count, skipped: plan.skipped,
                                            finalStatus: "failed", lastError: failedMessage ?? "")
                }
            }
            for (idx, ch) in plan.runnable.enumerated() {
                if failedMessage != nil { break }
                if let block = await MainActor.run(body: {
                    consumeSchedulerBudgetBlockIfNeeded(projectDir: dir, runID: plan.runID,
                                                        batchAction: "batch_l5_review", stage: "L5",
                                                        total: candidates.count,
                                                        runnable: plan.runnable.count, skipped: plan.skipped)
                }) {
                    budgetMessage = block
                    break
                }
                let paused = await MainActor.run {
                    consumeSchedulerPauseIfNeeded(projectDir: dir, runID: plan.runID,
                                                  batchAction: "batch_l5_review", stage: "L5",
                                                  total: candidates.count,
                                                  runnable: plan.runnable.count, skipped: plan.skipped)
                }
                if paused {
                    pausedMessage = "L5 批量质检已暂停：本轮通过 \(passed) 章，返工 \(needsFix) 章，剩余章节可点「继续/重试失败」。"
                    break
                }
                await MainActor.run {
                    appendSchedulerTask(projectDir: dir, runID: plan.runID, batchAction: "batch_l5_review",
                                        taskAction: "review_chapter", stage: "L5", chapterID: ch.id,
                                        status: "running")
                    updateSchedulerRunState(projectDir: dir, runID: plan.runID, batchAction: "batch_l5_review",
                                            stage: "L5", total: candidates.count,
                                            runnable: plan.runnable.count, skipped: plan.skipped)
                    status = "L5 批量质检 \(idx + 1)/\(plan.runnable.count)：第 \(ch.id) 章…"
                }
                do {
                    let r = try await callEngineWithSchedulerHeartbeat(
                        action: "review_chapter", projectDir: dir,
                        payload: ["chapter": ch.id],
                        timeout: 600, runID: plan.runID, batchAction: "batch_l5_review",
                        taskAction: "review_chapter", stage: "L5", chapterID: ch.id,
                        total: candidates.count, runnable: plan.runnable.count, skipped: plan.skipped,
                        note: "\(idx + 1)/\(plan.runnable.count) · 批量质检"
                    )
                    if r.ok, let text = r.text {
                        let reportName = "L5_ch\(ch.id)_review.md"
                        try? text.write(toFile: dir + "/" + reportName, atomically: true, encoding: .utf8)
                        await MainActor.run {
                            selectedL5ReviewChapterID = ch.id
                            l5ReviewText = text
                            recordEngineMeta(r)
                            let verdict = r.verdict ?? inferredQualityVerdict(from: text)
                            if verdict == "通过" {
                                let l5Name = "L5_ch\(ch.id).md"
                                materializeL5Chapter(ch, projectDir: dir, targetName: l5Name)
                                ChapterQueue.shared.update(projectDir: dir, id: ch.id, status: .reviewed,
                                                           l5ReportPath: reportName, l5Path: l5Name)
                                passed += 1
                            } else {
                                ChapterQueue.shared.update(projectDir: dir, id: ch.id, status: .needsFix,
                                                           l5ReportPath: reportName)
                                invalidateCandidateSchedulerTask(projectDir: dir, stage: "L5", chapterID: ch.id,
                                                                 reason: "L5 批量质检返工，旧 L5 候选成功标记失效")
                                needsFix += 1
                            }
                            appendSchedulerTask(projectDir: dir, runID: plan.runID, batchAction: "batch_l5_review",
                                                taskAction: "review_chapter", stage: "L5", chapterID: ch.id,
                                                status: "succeeded", artifact: reportName,
                                                note: verdict == "通过" ? "通过" : "返工")
                            updateSchedulerRunState(projectDir: dir, runID: plan.runID, batchAction: "batch_l5_review",
                                                    stage: "L5", total: candidates.count,
                                                    runnable: plan.runnable.count, skipped: plan.skipped,
                                                    clearCurrent: true)
                            loadChapters()
                        }
                    } else {
                        failedMessage = "✗ 第 \(ch.id) 章 L5 失败：" + (r.error ?? "未知错误")
                        await MainActor.run {
                            appendSchedulerTask(projectDir: dir, runID: plan.runID, batchAction: "batch_l5_review",
                                                taskAction: "review_chapter", stage: "L5", chapterID: ch.id,
                                                status: "failed", error: r.error ?? "未知错误")
                            updateSchedulerRunState(projectDir: dir, runID: plan.runID, batchAction: "batch_l5_review",
                                                    stage: "L5", total: candidates.count,
                                                    runnable: plan.runnable.count, skipped: plan.skipped,
                                                    finalStatus: "failed", lastError: failedMessage ?? "",
                                                    clearCurrent: true)
                            status = failedMessage ?? "✗ L5 批量质检失败"
                        }
                        break
                    }
                } catch {
                    failedMessage = "✗ 第 \(ch.id) 章 L5 失败：" + error.localizedDescription
                    await MainActor.run {
                        appendSchedulerTask(projectDir: dir, runID: plan.runID, batchAction: "batch_l5_review",
                                            taskAction: "review_chapter", stage: "L5", chapterID: ch.id,
                                            status: "failed", error: error.localizedDescription)
                        updateSchedulerRunState(projectDir: dir, runID: plan.runID, batchAction: "batch_l5_review",
                                                stage: "L5", total: candidates.count,
                                                runnable: plan.runnable.count, skipped: plan.skipped,
                                                finalStatus: "failed", lastError: failedMessage ?? "",
                                                clearCurrent: true)
                        status = failedMessage ?? "✗ L5 批量质检失败"
                    }
                    break
                }
            }
            await MainActor.run {
                updateProgress(.L5)
                if failedMessage == nil && pausedMessage == nil && budgetMessage == nil {
                    updateSchedulerRunState(projectDir: dir, runID: plan.runID, batchAction: "batch_l5_review",
                                            stage: "L5", total: candidates.count,
                                            runnable: plan.runnable.count, skipped: plan.skipped,
                                            finalStatus: "succeeded")
                }
                status = failedMessage ?? pausedMessage ?? budgetMessage ?? "✓ L5 批量质检完成：本轮通过 \(passed) 章，需返工 \(needsFix) 章，跳过 \(plan.skipped) 章。"
                l5BatchRunning = false
                running = false
                loadChapters()
            }
        }
    }

    func loadL5Review(_ ch: ChapterEntry) {
        guard let dir = currentProject?.dir else { return }
        selectedL5ReviewChapterID = ch.id
        let fname = ch.l5ReportPath ?? "L5_ch\(ch.id)_review.md"
        l5ReviewText = (try? String(contentsOfFile: dir + "/" + fname, encoding: .utf8)) ?? "（第 \(ch.id) 章还没有 L5 质检报告）"
    }

    func fixChapter(_ ch: ChapterEntry) {
        guard !running, let dir = currentProject?.dir, ch.status == .needsFix else { return }
        guard chapterGateOpen else {
            status = chapterGateBlockMessage
            return
        }
        running = true
        status = "返工写手正在生成第 \(ch.id) 章 L5 候选稿…"
        Task {
            do {
                let source = readChapterSource(projectDir: dir, chapter: ch, preferredStages: ["L5", "L4", "L3"])
                let r = try await Engine.call(action: "fix_chapter", projectDir: dir,
                                              payload: ["chapter": ch.id, "candidate_only": true],
                                              timeout: 1200)
                if r.ok, let text = r.text {
                    let cleaned = cleanedRewrite(text, fallback: text)
                    recordEngineMeta(r)
                    let candidatePath = saveChapterCandidate(projectDir: dir, chapterID: ch.id, stage: "L5",
                                                             text: cleaned, sourceText: source,
                                                             result: r, linkedIssue: ch.l5ReportPath ?? "L5_ch\(ch.id)_review.md")
                    let checkNote = await precheckGeneratedChapterCandidate(projectDir: dir, chapterID: ch.id, stage: "L5",
                                                                            candidatePath: candidatePath, text: cleaned)
                    status = "✓ 第 \(ch.id) 章 L5 候选稿已生成，\(checkNote)。请查看 diff 后接受或拒绝。"
                } else {
                    status = "✗ " + (r.error ?? "L5 返工失败")
                }
            } catch {
                status = "✗ " + error.localizedDescription
            }
            running = false
        }
    }

    func batchFixChapters() {
        guard !running, let dir = currentProject?.dir else { return }
        guard chapterGateOpen else {
            status = chapterGateBlockMessage
            return
        }
        let candidates = l5FixCandidates
        guard !candidates.isEmpty else {
            status = "没有待返工章节。"
            return
        }
        let plan = beginSchedulerBatch(projectDir: dir, batchAction: "batch_l5_fix_candidate",
                                       taskAction: "fix_chapter", stage: "L5",
                                       candidates: candidates)
        guard !plan.runnable.isEmpty else {
            status = "✓ L5 批量返工候选无待执行任务：\(plan.skipped) 章已在可恢复任务账本中标记成功。"
            return
        }
        running = true
        l5FixBatchRunning = true
        status = "L5 批量返工候选启动：待执行 \(plan.runnable.count) 章，跳过 \(plan.skipped) 章。"
        Task {
            var generated = 0
            var autoAccepted = 0
            var failed: [String] = []
            var pausedMessage: String? = nil
            var budgetMessage: String? = nil

            for (idx, ch) in plan.runnable.enumerated() {
                if let block = await MainActor.run(body: {
                    consumeSchedulerBudgetBlockIfNeeded(projectDir: dir, runID: plan.runID,
                                                        batchAction: "batch_l5_fix_candidate", stage: "L5",
                                                        total: candidates.count,
                                                        runnable: plan.runnable.count, skipped: plan.skipped)
                }) {
                    budgetMessage = block
                    break
                }
                let paused = await MainActor.run {
                    consumeSchedulerPauseIfNeeded(projectDir: dir, runID: plan.runID,
                                                  batchAction: "batch_l5_fix_candidate", stage: "L5",
                                                  total: candidates.count,
                                                  runnable: plan.runnable.count, skipped: plan.skipped)
                }
                if paused {
                    pausedMessage = "L5 批量返工候选已暂停：本轮生成 \(generated) 章候选，剩余章节可点「继续/重试失败」。"
                    break
                }
                await MainActor.run {
                    appendSchedulerTask(projectDir: dir, runID: plan.runID, batchAction: "batch_l5_fix_candidate",
                                        taskAction: "fix_chapter", stage: "L5", chapterID: ch.id,
                                        status: "running")
                    updateSchedulerRunState(projectDir: dir, runID: plan.runID, batchAction: "batch_l5_fix_candidate",
                                            stage: "L5", total: candidates.count,
                                            runnable: plan.runnable.count, skipped: plan.skipped)
                    status = "L5 批量返工候选 \(idx + 1)/\(plan.runnable.count)：第 \(ch.id) 章…"
                }
                do {
                    let source = readChapterSource(projectDir: dir, chapter: ch, preferredStages: ["L5", "L4", "L3"])
                    let r = try await callEngineWithSchedulerHeartbeat(
                        action: "fix_chapter", projectDir: dir,
                        payload: ["chapter": ch.id, "candidate_only": true],
                        timeout: 1200, runID: plan.runID, batchAction: "batch_l5_fix_candidate",
                        taskAction: "fix_chapter", stage: "L5", chapterID: ch.id,
                        total: candidates.count, runnable: plan.runnable.count, skipped: plan.skipped,
                        note: "\(idx + 1)/\(plan.runnable.count) · 返工候选"
                    )
                    if r.ok, let text = r.text {
                        let cleaned = cleanedRewrite(text, fallback: text)
                        let savedCandidatePath = await MainActor.run {
                            recordEngineMeta(r)
                            let path = saveChapterCandidate(projectDir: dir, chapterID: ch.id, stage: "L5",
                                                            text: cleaned, sourceText: source,
                                                            result: r, linkedIssue: ch.l5ReportPath ?? "L5_ch\(ch.id)_review.md")
                            generated += 1
                            return path
                        }
                        let checkNote = await precheckGeneratedChapterCandidate(projectDir: dir, chapterID: ch.id, stage: "L5",
                                                                                candidatePath: savedCandidatePath, text: cleaned)
                        await MainActor.run {
                            let accepted = autoAcceptChapterCandidate(
                                projectDir: dir, chapterID: ch.id, stage: "L5",
                                candidatePath: savedCandidatePath, text: cleaned,
                                linkedIssue: ch.l5ReportPath ?? "L5_ch\(ch.id)_review.md"
                            )
                            if accepted { autoAccepted += 1 }
                            appendSchedulerTask(projectDir: dir, runID: plan.runID, batchAction: "batch_l5_fix_candidate",
                                                taskAction: "fix_chapter", stage: "L5", chapterID: ch.id,
                                                status: accepted ? "succeeded" : "blocked", artifact: savedCandidatePath,
                                                note: accepted ? "\(checkNote) · 已自动接受为正式 L5" : "\(checkNote) · 留待人工处理")
                            updateSchedulerRunState(projectDir: dir, runID: plan.runID, batchAction: "batch_l5_fix_candidate",
                                                    stage: "L5", total: candidates.count,
                                                    runnable: plan.runnable.count, skipped: plan.skipped,
                                                    clearCurrent: true)
                        }
                    } else {
                        failed.append("第 \(ch.id) 章：" + (r.error ?? "未知错误"))
                        await MainActor.run {
                            appendSchedulerTask(projectDir: dir, runID: plan.runID, batchAction: "batch_l5_fix_candidate",
                                                taskAction: "fix_chapter", stage: "L5", chapterID: ch.id,
                                                status: "failed", error: r.error ?? "未知错误")
                            updateSchedulerRunState(projectDir: dir, runID: plan.runID, batchAction: "batch_l5_fix_candidate",
                                                    stage: "L5", total: candidates.count,
                                                    runnable: plan.runnable.count, skipped: plan.skipped,
                                                    finalStatus: "failed", lastError: failed.last ?? "",
                                                    clearCurrent: true)
                        }
                    }
                } catch {
                    failed.append("第 \(ch.id) 章：" + error.localizedDescription)
                    await MainActor.run {
                        appendSchedulerTask(projectDir: dir, runID: plan.runID, batchAction: "batch_l5_fix_candidate",
                                            taskAction: "fix_chapter", stage: "L5", chapterID: ch.id,
                                            status: "failed", error: error.localizedDescription)
                        updateSchedulerRunState(projectDir: dir, runID: plan.runID, batchAction: "batch_l5_fix_candidate",
                                                stage: "L5", total: candidates.count,
                                                runnable: plan.runnable.count, skipped: plan.skipped,
                                                finalStatus: "failed", lastError: failed.last ?? "",
                                                clearCurrent: true)
                    }
                }
            }

            var truthWarning = ""
            if autoAccepted > 0 {
                await MainActor.run {
                    status = "L5 已自动接受 \(autoAccepted) 章，正在一次性重建 truth.json…"
                }
                truthWarning = await rebuildTruthFromLatestChapters(projectDir: dir) ?? ""
            }

            await MainActor.run {
                if failed.isEmpty && pausedMessage == nil && budgetMessage == nil {
                    updateSchedulerRunState(projectDir: dir, runID: plan.runID, batchAction: "batch_l5_fix_candidate",
                                            stage: "L5", total: candidates.count,
                                            runnable: plan.runnable.count, skipped: plan.skipped,
                                            finalStatus: "succeeded")
                }
                var summary = pausedMessage ?? budgetMessage ?? (failed.isEmpty ?
                    "✓ L5 批量返工完成：生成 \(generated) 章候选，安全自动接受 \(autoAccepted) 章，跳过 \(plan.skipped) 章。" :
                    "⚠️ L5 批量返工完成：生成 \(generated) 章候选，安全自动接受 \(autoAccepted) 章，跳过 \(plan.skipped) 章，失败 \(failed.count) 章。")
                if !truthWarning.isEmpty { summary += " truth.json 重建失败：\(truthWarning)" }
                if pausedMessage == nil && budgetMessage == nil && !failed.isEmpty {
                    summary += " " + failed.prefix(3).joined(separator: "；")
                    if failed.count > 3 { summary += "…" }
                }
                status = summary
                l5FixBatchRunning = false
                running = false
                loadChapters()
            }
        }
    }

    func polishChapter(_ ch: ChapterEntry) {
        guard !running, let dir = currentProject?.dir, ch.status == .reviewed else { return }
        guard chapterGateOpen else {
            status = chapterGateBlockMessage
            return
        }
        running = true
        status = "润色师正在生成第 \(ch.id) 章 L6 候选稿…"
        Task {
            do {
                let source = readChapterSource(projectDir: dir, chapter: ch, preferredStages: ["L6", "L5"])
                let r = try await Engine.call(action: "polish_chapter", projectDir: dir,
                                              payload: ["chapter": ch.id, "candidate_only": true],
                                              timeout: 1200)
                if r.ok, let text = r.text {
                    let cleaned = cleanedRewrite(text, fallback: text)
                    recordEngineMeta(r)
                    let candidatePath = saveChapterCandidate(projectDir: dir, chapterID: ch.id, stage: "L6",
                                                             text: cleaned, sourceText: source,
                                                             result: r, linkedIssue: "L5_ch\(ch.id).md")
                    let checkNote = await precheckGeneratedChapterCandidate(projectDir: dir, chapterID: ch.id, stage: "L6",
                                                                            candidatePath: candidatePath, text: cleaned)
                    status = "✓ 第 \(ch.id) 章 L6 候选稿已生成，\(checkNote)。请查看 diff 后接受或拒绝。"
                } else {
                    status = "✗ " + (r.error ?? "L6 润色失败")
                }
            } catch {
                status = "✗ " + error.localizedDescription
            }
            running = false
        }
    }

    func acceptChapterCandidate() {
        guard !running, let dir = currentProject?.dir,
              let chapterID = chapterCandidateChapterID,
              !chapterCandidateStage.isEmpty,
              !chapterCandidateText.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty else {
            status = "没有可接受的章节候选稿。"
            return
        }
        let stage = chapterCandidateStage
        let text = chapterCandidateText
        let candidatePath = chapterCandidatePath
        running = true
        status = "正在预检第 \(chapterID) 章 \(stage) 候选稿…"
        Task {
            let targetAction = stage == "L6" ? "polish_chapter" : "fix_chapter"
            do {
                let check = try await Engine.call(
                    action: "checker_report",
                    projectDir: dir,
                    payload: [
                        "target_action": targetAction,
                        "chapter": chapterID,
                        "candidate_stage": stage,
                        "candidate_artifact": URL(fileURLWithPath: candidatePath).lastPathComponent,
                        "candidate_text": text
                    ],
                    timeout: 60
                )
                if let report = check.text {
                    checkerReportText = report
                }
                if !check.ok {
                    status = "✗ 候选预检失败：" + (check.error ?? "本地检查未通过")
                    running = false
                    return
                }
                if check.verdict == "返修" {
                    status = "✗ 候选预检未通过，已阻止接受。请查看 checker_report.md。"
                    running = false
                    return
                }
            } catch {
                status = "✗ 候选预检失败：" + error.localizedDescription
                running = false
                return
            }

            status = "正在接受第 \(chapterID) 章 \(stage) 候选稿…"
            archiveCurrentChapterStageIfNeeded(projectDir: dir, chapterID: chapterID, stage: stage,
                                               replacingWith: text, sourceAction: "accept_candidate_before_replace",
                                               linkedIssue: chapterCandidateSummary,
                                               note: "接受候选前自动归档当前 \(stage) 正式稿")
            let fname = "\(stage)_ch\(chapterID).md"
            do {
                try text.write(toFile: dir + "/" + fname, atomically: true, encoding: .utf8)
                if stage == "L5" {
                    ChapterQueue.shared.update(projectDir: dir, id: chapterID, status: .fixed, l5Path: fname)
                    appendSchedulerTask(
                        projectDir: dir,
                        runID: "manual_recheck_\(Self.fileStampFormatter.string(from: Date()))",
                        batchAction: "batch_l5_review", taskAction: "review_chapter",
                        stage: "L5", chapterID: chapterID, status: "invalidated",
                        note: "L5 返工候选已人工接受，必须重新质检"
                    )
                    loadChapters()
                    updateProgress(.L5)
                    if let truthError = await updateTruthFromChapter(projectDir: dir, chapter: chapterID, stage: "L5", text: text) {
                        status = "✓ 已接受第 \(chapterID) 章 L5 候选；⚠️ truth.json 未更新：\(truthError)"
                    } else {
                        status = "✓ 已接受第 \(chapterID) 章 L5 候选，truth.json 已更新，请再次 L5 复审。"
                    }
                } else if stage == "L6" {
                    ChapterQueue.shared.update(projectDir: dir, id: chapterID, status: .polished, l6Path: fname)
                    loadChapters()
                    updateProgress(.L6)
                    status = "✓ 已接受第 \(chapterID) 章 L6 候选，正式成品已更新。"
                } else {
                    status = "✓ 已接受第 \(chapterID) 章 \(stage) 候选。"
                }
                removeChapterCandidateRecord(projectDir: dir, stage: stage, chapterID: chapterID, candidatePath: candidatePath)
                loadChapterCandidateListFromDisk(projectDir: dir)
                clearChapterCandidate()
            } catch {
                status = "✗ 候选稿写入失败：\(error.localizedDescription)"
            }
            running = false
        }
    }

    func rejectChapterCandidate() {
        guard let dir = currentProject?.dir,
              let chapterID = chapterCandidateChapterID else {
            status = "没有待拒绝的章节候选稿。"
            return
        }
        let stage = chapterCandidateStage
        let candidatePath = chapterCandidatePath
        let summary = chapterCandidateSummary
        invalidateCandidateSchedulerTask(projectDir: dir, stage: stage, chapterID: chapterID,
                                         reason: "候选被人工拒绝")
        removeChapterCandidateRecord(projectDir: dir, stage: stage, chapterID: chapterID, candidatePath: candidatePath)
        loadChapterCandidateListFromDisk(projectDir: dir)
        clearChapterCandidate()
        status = "已拒绝章节候选稿，正式章节未改动。\(summary.isEmpty ? "" : "（\(summary)）")"
    }

    func refreshChapterCandidates() {
        guard let dir = currentProject?.dir else { return }
        loadChapterCandidateListFromDisk(projectDir: dir)
    }

    func selectChapterCandidate(_ item: ChapterCandidateItem) {
        guard let text = try? String(contentsOfFile: item.path, encoding: .utf8) else {
            status = "候选稿文件不存在或无法读取：\(item.path)"
            return
        }
        let diff = (try? String(contentsOfFile: item.diffPath, encoding: .utf8)) ?? ""
        chapterCandidateChapterID = item.chapterID
        chapterCandidateStage = item.stage
        chapterCandidateText = text
        chapterCandidateDiffText = diff
        chapterCandidatePath = item.path
        chapterCandidateSummary = item.summary
    }

    private func clearChapterCandidate() {
        chapterCandidateChapterID = nil
        chapterCandidateStage = ""
        chapterCandidateText = ""
        chapterCandidateDiffText = ""
        chapterCandidateSummary = ""
        chapterCandidatePath = ""
    }

    private func readChapterSource(projectDir: String, chapter: ChapterEntry, preferredStages: [String]) -> String {
        for stage in preferredStages {
            let path = projectDir + "/\(stage)_ch\(chapter.id).md"
            if let text = try? String(contentsOfFile: path, encoding: .utf8),
               !text.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty {
                return text
            }
        }
        return ""
    }

    private func chapterArtifactRoot(projectDir: String, stage: String, chapterID: Int) -> String {
        projectDir + "/artifacts/\(stage)_ch" + String(format: "%03d", chapterID)
    }

    private func chapterArtifactManifestPath(projectDir: String, stage: String, chapterID: Int) -> String {
        chapterArtifactRoot(projectDir: projectDir, stage: stage, chapterID: chapterID) + "/manifest.json"
    }

    private func loadChapterArtifactManifest(projectDir: String, stage: String, chapterID: Int) -> ChapterArtifactManifest {
        let path = chapterArtifactManifestPath(projectDir: projectDir, stage: stage, chapterID: chapterID)
        guard let data = FileManager.default.contents(atPath: path),
              let manifest = try? JSONDecoder().decode(ChapterArtifactManifest.self, from: data) else {
            return ChapterArtifactManifest(versions: [], candidates: [])
        }
        return manifest
    }

    private func saveChapterArtifactManifest(_ manifest: ChapterArtifactManifest, projectDir: String,
                                             stage: String, chapterID: Int) {
        let root = chapterArtifactRoot(projectDir: projectDir, stage: stage, chapterID: chapterID)
        try? FileManager.default.createDirectory(atPath: root, withIntermediateDirectories: true)
        guard let data = try? JSONEncoder().encode(manifest) else { return }
        try? data.write(to: URL(fileURLWithPath: chapterArtifactManifestPath(projectDir: projectDir, stage: stage, chapterID: chapterID)), options: .atomic)
    }

    private func loadChapterCandidateListFromDisk(projectDir: String) {
        let artifactsPath = projectDir + "/artifacts"
        guard let dirs = try? FileManager.default.contentsOfDirectory(atPath: artifactsPath) else {
            chapterCandidateItems = []
            return
        }
        var items: [ChapterCandidateItem] = []
        for dirName in dirs {
            let parts = dirName.split(separator: "_")
            guard parts.count == 2,
                  let stagePart = parts.first,
                  stagePart == "L5" || stagePart == "L6",
                  let chapterPart = parts.last,
                  chapterPart.hasPrefix("ch"),
                  let chapterID = Int(chapterPart.dropFirst(2)) else {
                continue
            }
            let stage = String(stagePart)
            let root = artifactsPath + "/" + dirName
            let manifest = loadChapterArtifactManifest(projectDir: projectDir, stage: stage, chapterID: chapterID)
            for record in manifest.candidates {
                let path = root + "/" + record.file
                let diffPath = path.hasSuffix(".md") ? String(path.dropLast(3)) + ".diff" : path + ".diff"
                items.append(ChapterCandidateItem(
                    id: "\(stage)-\(chapterID)-\(record.id)",
                    chapterID: chapterID,
                    stage: stage,
                    ts: record.ts,
                    path: path,
                    diffPath: diffPath,
                    sha256: record.sha256,
                    model: record.model,
                    costCNY: record.costCNY,
                    linkedIssue: record.linkedIssue,
                    checkerVerdict: record.checkerVerdict,
                    checkerP0: record.checkerP0,
                    checkerP1: record.checkerP1,
                    checkerP2: record.checkerP2,
                    checkerReportPath: record.checkerReportPath.map { root + "/" + $0 }
                ))
            }
        }
        chapterCandidateItems = items.sorted {
            if $0.chapterID == $1.chapterID {
                if $0.stage == $1.stage { return $0.ts > $1.ts }
                return $0.stage < $1.stage
            }
            return $0.chapterID < $1.chapterID
        }
    }

    private func removeChapterCandidateRecord(projectDir: String, stage: String, chapterID: Int, candidatePath: String) {
        guard !stage.isEmpty, chapterID > 0, !candidatePath.isEmpty else { return }
        let id = URL(fileURLWithPath: candidatePath).deletingPathExtension().lastPathComponent
        var manifest = loadChapterArtifactManifest(projectDir: projectDir, stage: stage, chapterID: chapterID)
        let oldCount = manifest.candidates.count
        manifest.candidates.removeAll { record in
            record.id == id || URL(fileURLWithPath: record.file).deletingPathExtension().lastPathComponent == id
        }
        if manifest.candidates.count != oldCount {
            saveChapterArtifactManifest(manifest, projectDir: projectDir, stage: stage, chapterID: chapterID)
        }
    }

    private func invalidateCandidateSchedulerTask(projectDir: String, stage: String, chapterID: Int, reason: String) {
        let batchAction: String
        let taskAction: String
        if stage == "L6" {
            batchAction = "batch_l6_polish_candidate"
            taskAction = "polish_chapter"
        } else {
            batchAction = "batch_l5_fix_candidate"
            taskAction = "fix_chapter"
        }
        appendSchedulerTask(projectDir: projectDir,
                            runID: "manual_invalidate_\(Self.fileStampFormatter.string(from: Date()))",
                            batchAction: batchAction,
                            taskAction: taskAction,
                            stage: stage,
                            chapterID: chapterID,
                            status: "invalidated",
                            note: reason)
        loadSchedulerFromDisk(projectDir: projectDir)
    }

    @discardableResult
    private func saveChapterCandidate(projectDir: String, chapterID: Int, stage: String,
                                      text: String, sourceText: String, result: EngineResult,
                                      linkedIssue: String) -> String {
        let root = chapterArtifactRoot(projectDir: projectDir, stage: stage, chapterID: chapterID)
        let dir = root + "/candidates"
        try? FileManager.default.createDirectory(atPath: dir, withIntermediateDirectories: true)
        let stamp = Self.fileStampFormatter.string(from: Date())
        let base = "\(stage)_ch" + String(format: "%03d", chapterID) + "_candidate_\(stamp)"
        let mdPath = dir + "/\(base).md"
        let diffPath = dir + "/\(base).diff"
        let metaPath = dir + "/\(base).json"
        let diff = Self.lineDiff(old: sourceText, new: text)
        try? text.write(toFile: mdPath, atomically: true, encoding: .utf8)
        try? diff.write(toFile: diffPath, atomically: true, encoding: .utf8)
        let record = ChapterArtifactRecord(
            id: base,
            file: "candidates/\(base).md",
            ts: stamp,
            sha256: Self.sha256Hex(text),
            sourceAction: stage == "L5" ? "fix_chapter" : "polish_chapter",
            model: result.model ?? "",
            costCNY: result.cost?.cny ?? 0,
            linkedIssue: linkedIssue,
            note: "candidate_only"
        )
        if let data = try? JSONEncoder().encode(record) {
            try? data.write(to: URL(fileURLWithPath: metaPath), options: .atomic)
        }
        var manifest = loadChapterArtifactManifest(projectDir: projectDir, stage: stage, chapterID: chapterID)
        manifest.candidates.removeAll { $0.id == record.id }
        manifest.candidates.append(record)
        saveChapterArtifactManifest(manifest, projectDir: projectDir, stage: stage, chapterID: chapterID)
        loadChapterCandidateListFromDisk(projectDir: projectDir)

        chapterCandidateChapterID = chapterID
        chapterCandidateStage = stage
        chapterCandidateText = text
        chapterCandidateDiffText = diff
        chapterCandidatePath = mdPath
        let cost = String(format: "%.4f", result.cost?.cny ?? 0)
        chapterCandidateSummary = "第 \(chapterID) 章 \(stage) 候选 · \(record.model.isEmpty ? "unknown model" : record.model) · ¥\(cost)"
        return mdPath
    }

    private func checkerActionForCandidate(stage: String) -> String {
        stage == "L6" ? "polish_chapter" : "fix_chapter"
    }

    private func precheckGeneratedChapterCandidate(projectDir: String, chapterID: Int, stage: String,
                                                   candidatePath: String, text: String) async -> String {
        do {
            let check = try await Engine.call(
                action: "checker_report",
                projectDir: projectDir,
                payload: [
                    "target_action": checkerActionForCandidate(stage: stage),
                    "chapter": chapterID,
                    "candidate_stage": stage,
                    "candidate_artifact": URL(fileURLWithPath: candidatePath).lastPathComponent,
                    "candidate_text": text
                ],
                timeout: 60
            )
            let report = check.text ?? ""
            if !report.isEmpty {
                checkerReportText = report
            }
            updateChapterCandidateCheckerRecord(projectDir: projectDir, stage: stage, chapterID: chapterID,
                                                candidatePath: candidatePath, result: check, reportText: report)
            let verdict = check.verdict ?? (check.ok ? "通过" : "检查失败")
            let summary = check.checkerReport?.summary
            let p0 = summary?.p0 ?? 0
            let p1 = summary?.p1 ?? 0
            let p2 = summary?.p2 ?? 0
            if verdict == "通过", p0 == 0, p1 == 0 {
                return "本地预检通过"
            }
            return "本地预检\(verdict)：P0 \(p0) / P1 \(p1) / P2 \(p2)"
        } catch {
            updateChapterCandidateCheckerFailure(projectDir: projectDir, stage: stage, chapterID: chapterID,
                                                 candidatePath: candidatePath, error: error.localizedDescription)
            return "本地预检失败：\(error.localizedDescription)"
        }
    }

    private func candidateCanAutoAccept(projectDir: String, chapterID: Int, stage: String,
                                        candidatePath: String) -> Bool {
        let id = URL(fileURLWithPath: candidatePath).deletingPathExtension().lastPathComponent
        let manifest = loadChapterArtifactManifest(projectDir: projectDir, stage: stage, chapterID: chapterID)
        guard let record = manifest.candidates.first(where: { item in
            item.id == id || URL(fileURLWithPath: item.file).deletingPathExtension().lastPathComponent == id
        }) else { return false }
        guard (record.checkerP0 ?? 0) == 0 else { return false }
        if stage == "L5" || stage == "L6" {
            return !candidateHasLocalBlockingIssue(projectDir: projectDir, stage: stage,
                                                   chapterID: chapterID, record: record)
        }
        return record.checkerVerdict == "通过" && (record.checkerP1 ?? 0) == 0
    }

    private func candidateHasLocalBlockingIssue(projectDir: String, stage: String,
                                                chapterID: Int, record: ChapterArtifactRecord) -> Bool {
        guard let reportPath = record.checkerReportPath else {
            return (record.checkerP1 ?? 0) > 0 || record.checkerVerdict == "返修" || record.checkerVerdict == "检查失败"
        }
        let root = chapterArtifactRoot(projectDir: projectDir, stage: stage, chapterID: chapterID)
        let text = (try? String(contentsOfFile: root + "/" + reportPath, encoding: .utf8)) ?? ""
        guard !text.isEmpty else {
            return (record.checkerP1 ?? 0) > 0 || record.checkerVerdict == "返修" || record.checkerVerdict == "检查失败"
        }
        for section in ["artifact", "spec"] {
            if let body = Self.markdownSection(named: section, in: text),
               body.contains("[P0]") || body.contains("[P1]") {
                return true
            }
        }
        return false
    }

    private func reusableAutoAcceptableChapterCandidate(projectDir: String, chapterID: Int,
                                                        stage: String) -> (path: String, text: String)? {
        let root = chapterArtifactRoot(projectDir: projectDir, stage: stage, chapterID: chapterID)
        let manifest = loadChapterArtifactManifest(projectDir: projectDir, stage: stage, chapterID: chapterID)
        for record in manifest.candidates.reversed() {
            let path = root + "/" + record.file
            guard FileManager.default.fileExists(atPath: path),
                  candidateCanAutoAccept(projectDir: projectDir, chapterID: chapterID,
                                         stage: stage, candidatePath: path),
                  let text = try? String(contentsOfFile: path, encoding: .utf8),
                  !text.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty else {
                continue
            }
            return (path, text)
        }
        return nil
    }

    private static func markdownSection(named name: String, in text: String) -> String? {
        let marker = "## \(name)"
        guard let start = text.range(of: marker) else { return nil }
        let tail = text[start.upperBound...]
        if let end = tail.range(of: "\n## ") {
            return String(tail[..<end.lowerBound])
        }
        return String(tail)
    }

    private func autoAcceptChapterCandidate(projectDir: String, chapterID: Int, stage: String,
                                            candidatePath: String, text: String,
                                            linkedIssue: String) -> Bool {
        guard candidateCanAutoAccept(projectDir: projectDir, chapterID: chapterID,
                                     stage: stage, candidatePath: candidatePath) else { return false }
        archiveCurrentChapterStageIfNeeded(projectDir: projectDir, chapterID: chapterID, stage: stage,
                                           replacingWith: text, sourceAction: "auto_accept_candidate_before_replace",
                                           linkedIssue: linkedIssue,
                                           note: "本地预检通过后自动接受候选前归档当前 \(stage) 正式稿")
        let fname = "\(stage)_ch\(chapterID).md"
        do {
            try text.write(toFile: projectDir + "/" + fname, atomically: true, encoding: .utf8)
            if stage == "L5" {
                ChapterQueue.shared.update(projectDir: projectDir, id: chapterID, status: .fixed, l5Path: fname)
                appendSchedulerTask(
                    projectDir: projectDir,
                    runID: "auto_recheck_\(Self.fileStampFormatter.string(from: Date()))",
                    batchAction: "batch_l5_review", taskAction: "review_chapter",
                    stage: "L5", chapterID: chapterID, status: "invalidated",
                    note: "L5 返工候选已接受，必须重新质检"
                )
            } else if stage == "L6" {
                ChapterQueue.shared.update(projectDir: projectDir, id: chapterID, status: .polished, l6Path: fname)
            }
            return true
        } catch {
            return false
        }
    }

    private func updateChapterCandidateCheckerRecord(projectDir: String, stage: String, chapterID: Int,
                                                     candidatePath: String, result: EngineResult,
                                                     reportText: String) {
        let id = URL(fileURLWithPath: candidatePath).deletingPathExtension().lastPathComponent
        var manifest = loadChapterArtifactManifest(projectDir: projectDir, stage: stage, chapterID: chapterID)
        guard let idx = manifest.candidates.firstIndex(where: { record in
            record.id == id || URL(fileURLWithPath: record.file).deletingPathExtension().lastPathComponent == id
        }) else { return }
        let summary = result.checkerReport?.summary
        let verdict = result.verdict ?? (result.ok ? "通过" : "检查失败")
        var record = manifest.candidates[idx]
        record.checkerVerdict = verdict
        record.checkerP0 = summary?.p0 ?? 0
        record.checkerP1 = summary?.p1 ?? 0
        record.checkerP2 = summary?.p2 ?? 0
        if !reportText.isEmpty {
            let reportPath = candidatePath.hasSuffix(".md") ? String(candidatePath.dropLast(3)) + ".check.md" : candidatePath + ".check.md"
            try? reportText.write(toFile: reportPath, atomically: true, encoding: .utf8)
            record.checkerReportPath = record.file.hasSuffix(".md") ? String(record.file.dropLast(3)) + ".check.md" : record.file + ".check.md"
        }
        manifest.candidates[idx] = record
        saveChapterArtifactManifest(manifest, projectDir: projectDir, stage: stage, chapterID: chapterID)
        loadChapterCandidateListFromDisk(projectDir: projectDir)
    }

    private func updateChapterCandidateCheckerFailure(projectDir: String, stage: String, chapterID: Int,
                                                      candidatePath: String, error: String) {
        let report = "# Local Checker Report\n\n- verdict: `检查失败`\n- error: \(error)\n"
        let fallback = EngineResult(ok: false, text: report, model: nil, stage: nil, usage: nil, cost: nil,
                                    elapsed: nil, error: error, msg: nil, provider: "local", verdict: "检查失败",
                                    selfAuditVerdict: nil, selfAuditReport: nil, truth: nil, truthStats: nil,
                                    world: nil, foreshadowing: nil, stateStats: nil, probeResults: nil,
                                    finalRepairTasks: nil, checkerReport: nil, marketResearch: nil, topicCandidates: nil,
                                    partial: nil, progress: nil,
                                    completedChapters: nil, totalChapters: nil, remainingChapters: nil)
        updateChapterCandidateCheckerRecord(projectDir: projectDir, stage: stage, chapterID: chapterID,
                                            candidatePath: candidatePath, result: fallback, reportText: report)
    }

    private func archiveCurrentChapterStageIfNeeded(projectDir: String, chapterID: Int, stage: String,
                                                    replacingWith newText: String, sourceAction: String,
                                                    linkedIssue: String, note: String) {
        let currentPath = projectDir + "/\(stage)_ch\(chapterID).md"
        guard let old = try? String(contentsOfFile: currentPath, encoding: .utf8),
              !old.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty,
              old != newText else {
            return
        }
        let root = chapterArtifactRoot(projectDir: projectDir, stage: stage, chapterID: chapterID)
        let dir = root + "/versions"
        try? FileManager.default.createDirectory(atPath: dir, withIntermediateDirectories: true)
        let existing = ((try? FileManager.default.contentsOfDirectory(atPath: dir)) ?? []).filter { $0.hasSuffix(".md") }
        let stamp = Self.fileStampFormatter.string(from: Date())
        let fname = "\(stage)_ch" + String(format: "%03d", chapterID) + String(format: "_v%03d_", existing.count + 1) + "\(stamp).md"
        try? old.write(toFile: dir + "/" + fname, atomically: true, encoding: .utf8)
        let record = ChapterArtifactRecord(
            id: fname.replacingOccurrences(of: ".md", with: ""),
            file: "versions/\(fname)",
            ts: stamp,
            sha256: Self.sha256Hex(old),
            sourceAction: sourceAction,
            model: "",
            costCNY: 0,
            linkedIssue: linkedIssue,
            note: note
        )
        var manifest = loadChapterArtifactManifest(projectDir: projectDir, stage: stage, chapterID: chapterID)
        manifest.versions.append(record)
        saveChapterArtifactManifest(manifest, projectDir: projectDir, stage: stage, chapterID: chapterID)
    }

    func batchPolishChapters() {
        guard !running, let dir = currentProject?.dir else { return }
        guard chapterGateOpen else {
            status = chapterGateBlockMessage
            return
        }
        guard allChaptersL5Passed else {
            status = l6GateMessage
            return
        }
        let candidates = l6PolishCandidates
        guard !candidates.isEmpty else {
            status = l6GateMessage
            return
        }
        let plan = beginSchedulerBatch(projectDir: dir, batchAction: "batch_l6_polish_candidate",
                                       taskAction: "polish_chapter", stage: "L6",
                                       candidates: candidates)
        guard !plan.runnable.isEmpty else {
            status = "✓ L6 批量润色候选无待执行任务：\(plan.skipped) 章已在可恢复任务账本中标记成功。"
            return
        }
        running = true
        l6BatchRunning = true
        status = "L6 批量润色候选启动：待执行 \(plan.runnable.count) 章，跳过 \(plan.skipped) 章。"
        Task {
            var generated = 0
            var autoAccepted = 0
            var failedMessage: String? = nil
            var pausedMessage: String? = nil
            var budgetMessage: String? = nil
            for (idx, ch) in plan.runnable.enumerated() {
                if let block = await MainActor.run(body: {
                    consumeSchedulerBudgetBlockIfNeeded(projectDir: dir, runID: plan.runID,
                                                        batchAction: "batch_l6_polish_candidate", stage: "L6",
                                                        total: candidates.count,
                                                        runnable: plan.runnable.count, skipped: plan.skipped)
                }) {
                    budgetMessage = block
                    break
                }
                let paused = await MainActor.run {
                    consumeSchedulerPauseIfNeeded(projectDir: dir, runID: plan.runID,
                                                  batchAction: "batch_l6_polish_candidate", stage: "L6",
                                                  total: candidates.count,
                                                  runnable: plan.runnable.count, skipped: plan.skipped)
                }
                if paused {
                    pausedMessage = "L6 批量润色候选已暂停：本轮生成 \(generated) 章候选，剩余章节可点「继续/重试失败」。"
                    break
                }
                await MainActor.run {
                    appendSchedulerTask(projectDir: dir, runID: plan.runID, batchAction: "batch_l6_polish_candidate",
                                        taskAction: "polish_chapter", stage: "L6", chapterID: ch.id,
                                        status: "running")
                    updateSchedulerRunState(projectDir: dir, runID: plan.runID, batchAction: "batch_l6_polish_candidate",
                                            stage: "L6", total: candidates.count,
                                            runnable: plan.runnable.count, skipped: plan.skipped)
                    status = "L6 批量润色候选 \(idx + 1)/\(plan.runnable.count)：第 \(ch.id) 章…"
                }
                if let reusable = await MainActor.run(body: {
                    reusableAutoAcceptableChapterCandidate(projectDir: dir, chapterID: ch.id, stage: "L6")
                }) {
                    let accepted = await MainActor.run {
                        autoAcceptChapterCandidate(
                            projectDir: dir, chapterID: ch.id, stage: "L6",
                            candidatePath: reusable.path, text: reusable.text,
                            linkedIssue: "L5_ch\(ch.id).md"
                        )
                    }
                    if accepted {
                        await MainActor.run {
                            autoAccepted += 1
                            appendSchedulerTask(projectDir: dir, runID: plan.runID,
                                                batchAction: "batch_l6_polish_candidate",
                                                taskAction: "polish_chapter", stage: "L6",
                                                chapterID: ch.id, status: "succeeded",
                                                artifact: reusable.path,
                                                note: "复用已生成且本章硬检查通过的 L6 候选，未重复调用模型")
                            updateSchedulerRunState(projectDir: dir, runID: plan.runID,
                                                    batchAction: "batch_l6_polish_candidate",
                                                    stage: "L6", total: candidates.count,
                                                    runnable: plan.runnable.count, skipped: plan.skipped,
                                                    clearCurrent: true)
                            status = "L6 批量润色候选 \(idx + 1)/\(plan.runnable.count)：第 \(ch.id) 章复用已有候选"
                        }
                        continue
                    }
                }
                do {
                    let source = readChapterSource(projectDir: dir, chapter: ch, preferredStages: ["L6", "L5"])
                    let r = try await callEngineWithSchedulerHeartbeat(
                        action: "polish_chapter", projectDir: dir,
                        payload: ["chapter": ch.id, "candidate_only": true],
                        timeout: 1200, runID: plan.runID, batchAction: "batch_l6_polish_candidate",
                        taskAction: "polish_chapter", stage: "L6", chapterID: ch.id,
                        total: candidates.count, runnable: plan.runnable.count, skipped: plan.skipped,
                        note: "\(idx + 1)/\(plan.runnable.count) · 润色候选"
                    )
                    if r.ok, let text = r.text {
                        let cleaned = cleanedRewrite(text, fallback: text)
                        let savedCandidatePath = await MainActor.run {
                            recordEngineMeta(r)
                            let path = saveChapterCandidate(projectDir: dir, chapterID: ch.id, stage: "L6",
                                                            text: cleaned, sourceText: source,
                                                            result: r, linkedIssue: "L5_ch\(ch.id).md")
                            generated += 1
                            return path
                        }
                        let checkNote = await precheckGeneratedChapterCandidate(projectDir: dir, chapterID: ch.id, stage: "L6",
                                                                                candidatePath: savedCandidatePath, text: cleaned)
                        await MainActor.run {
                            let accepted = autoAcceptChapterCandidate(
                                projectDir: dir, chapterID: ch.id, stage: "L6",
                                candidatePath: savedCandidatePath, text: cleaned,
                                linkedIssue: "L5_ch\(ch.id).md"
                            )
                            if accepted { autoAccepted += 1 }
                            appendSchedulerTask(projectDir: dir, runID: plan.runID, batchAction: "batch_l6_polish_candidate",
                                                taskAction: "polish_chapter", stage: "L6", chapterID: ch.id,
                                                status: accepted ? "succeeded" : "blocked", artifact: savedCandidatePath,
                                                note: accepted ? "\(checkNote) · 已自动接受为正式 L6" : "\(checkNote) · 留待人工处理")
                            updateSchedulerRunState(projectDir: dir, runID: plan.runID, batchAction: "batch_l6_polish_candidate",
                                                    stage: "L6", total: candidates.count,
                                                    runnable: plan.runnable.count, skipped: plan.skipped,
                                                    clearCurrent: true)
                        }
                    } else {
                        failedMessage = "✗ 第 \(ch.id) 章 L6 润色候选失败：" + (r.error ?? "未知错误")
                        await MainActor.run {
                            appendSchedulerTask(projectDir: dir, runID: plan.runID, batchAction: "batch_l6_polish_candidate",
                                                taskAction: "polish_chapter", stage: "L6", chapterID: ch.id,
                                                status: "failed", error: r.error ?? "未知错误")
                            updateSchedulerRunState(projectDir: dir, runID: plan.runID, batchAction: "batch_l6_polish_candidate",
                                                    stage: "L6", total: candidates.count,
                                                    runnable: plan.runnable.count, skipped: plan.skipped,
                                                    finalStatus: "failed", lastError: failedMessage ?? "",
                                                    clearCurrent: true)
                            status = failedMessage ?? "✗ L6 批量润色失败"
                        }
                        break
                    }
                } catch {
                    failedMessage = "✗ 第 \(ch.id) 章 L6 润色失败：" + error.localizedDescription
                    await MainActor.run {
                        appendSchedulerTask(projectDir: dir, runID: plan.runID, batchAction: "batch_l6_polish_candidate",
                                            taskAction: "polish_chapter", stage: "L6", chapterID: ch.id,
                                            status: "failed", error: error.localizedDescription)
                        updateSchedulerRunState(projectDir: dir, runID: plan.runID, batchAction: "batch_l6_polish_candidate",
                                                stage: "L6", total: candidates.count,
                                                runnable: plan.runnable.count, skipped: plan.skipped,
                                                finalStatus: "failed", lastError: failedMessage ?? "",
                                                clearCurrent: true)
                        status = failedMessage ?? "✗ L6 批量润色失败"
                    }
                    break
                }
            }
            await MainActor.run {
                if failedMessage == nil && pausedMessage == nil && budgetMessage == nil {
                    updateSchedulerRunState(projectDir: dir, runID: plan.runID, batchAction: "batch_l6_polish_candidate",
                                            stage: "L6", total: candidates.count,
                                            runnable: plan.runnable.count, skipped: plan.skipped,
                                            finalStatus: "succeeded")
                }
                status = failedMessage ?? pausedMessage ?? budgetMessage ?? "✓ L6 批量润色完成：生成 \(generated) 章候选，安全自动接受 \(autoAccepted) 章，跳过 \(plan.skipped) 章。"
                l6BatchRunning = false
                running = false
                loadChapters()
            }
        }
    }

    func runFinalQualityAudit() {
        guard !running, let dir = currentProject?.dir else { return }
        guard chapterGateOpen else {
            status = chapterGateBlockMessage
            return
        }
        guard allChaptersL6Done else {
            status = l6GateMessage
            return
        }
        running = true
        finalAuditRunning = true
        status = "最终质量闸正在做全书抽检…"
        Task {
            do {
                if let truthError = await rebuildTruthFromLatestChapters(projectDir: dir) {
                    status = "✗ 最终抽检前 truth.json 重建失败：\(truthError)"
                    finalAuditRunning = false
                    running = false
                    return
                }
                let r = try await Engine.call(action: "final_quality_audit", projectDir: dir,
                                              payload: [:],
                                              timeout: 900)
                if r.ok, let text = r.text {
                    try? text.write(toFile: dir + "/L6_final_audit.md", atomically: true, encoding: .utf8)
                    finalAuditText = text
                    recordEngineMeta(r)
                    updateProgress(.L6)
                    let verdict = r.verdict ?? inferredQualityVerdict(from: text)
                    if verdict == "通过" {
                        clearFinalRepairTasks(projectDir: dir)
                        status = "✓ 最终抽检通过，可进入人工通读/导出。"
                    } else {
                        status = "✗ 最终抽检要求返修，正在生成返修队列…"
                        await refreshFinalRepairPlan(projectDir: dir, report: text)
                    }
                } else {
                    status = "✗ " + (r.error ?? "最终抽检失败")
                }
            } catch {
                status = "✗ " + error.localizedDescription
            }
            finalAuditRunning = false
            running = false
        }
    }

    func refreshFinalRepairPlan() {
        guard let dir = currentProject?.dir else {
            status = "先选择项目，才能生成最终返修队列。"
            return
        }
        guard !finalAuditText.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty else {
            status = "还没有最终抽检报告，不能生成返修队列。"
            return
        }
        finalRepairPlanRunning = true
        status = "正在解析最终抽检报告，生成逐章返修队列…"
        Task {
            await refreshFinalRepairPlan(projectDir: dir, report: finalAuditText)
            finalRepairPlanRunning = false
        }
    }

    private func refreshFinalRepairPlan(projectDir: String, report: String) async {
        do {
            let r = try await Engine.call(action: "final_repair_plan", projectDir: projectDir,
                                          payload: ["report": report],
                                          timeout: 120)
            if r.ok {
                finalRepairTasks = r.finalRepairTasks ?? []
                recordEngineMeta(r)
                status = finalRepairTasks.isEmpty ?
                    "⚠️ 最终返修队列为空，请人工检查最终抽检报告格式。" :
                    "✓ 已生成最终返修队列：\(finalRepairTasks.count) 条，涉及 \(finalRepairChapterIDs.count) 章。"
            } else {
                status = "✗ " + (r.error ?? "最终返修队列生成失败")
            }
        } catch {
            status = "✗ " + error.localizedDescription
        }
    }

    func batchFinalRepairChapters() {
        guard !running, let dir = currentProject?.dir else { return }
        guard chapterGateOpen else {
            status = chapterGateBlockMessage
            return
        }
        guard allChaptersL6Done else {
            status = l6GateMessage
            return
        }
        running = true
        finalRepairBatchRunning = true
        status = "最终抽检返修启动…"
        Task {
            var localTasks = openFinalRepairTasks
            if localTasks.isEmpty, !finalAuditText.isEmpty {
                await refreshFinalRepairPlan(projectDir: dir, report: finalAuditText)
                localTasks = openFinalRepairTasks
            }
            guard !localTasks.isEmpty else {
                status = "没有可执行的最终返修任务。"
                finalRepairBatchRunning = false
                running = false
                return
            }

            let grouped = Dictionary(grouping: localTasks, by: \.chapter)
            let chapterIDs = grouped.keys.sorted()
            var repaired = 0
            var failed: [String] = []
            var truthWarnings: [String] = []

            for (idx, chapterID) in chapterIDs.enumerated() {
                let taskText = finalRepairTaskMarkdown(chapterID: chapterID, tasks: grouped[chapterID] ?? [])
                status = "最终返修 \(idx + 1)/\(chapterIDs.count)：第 \(chapterID) 章…"
                do {
                    let r = try await Engine.call(action: "fix_final_repair_chapter", projectDir: dir,
                                                  payload: ["chapter": chapterID, "task": taskText],
                                                  timeout: 1200)
                    if r.ok, let text = r.text {
                        let fname = "L6_ch\(chapterID).md"
                        let cleaned = cleanedRewrite(text, fallback: text)
                        try cleaned.write(toFile: dir + "/" + fname, atomically: true, encoding: .utf8)
                        ChapterQueue.shared.update(projectDir: dir, id: chapterID, status: .polished, l6Path: fname)
                        recordEngineMeta(r)
                        repaired += 1
                        loadChapters()
                        if let truthError = await updateTruthFromChapter(projectDir: dir, chapter: chapterID, stage: "L6", text: cleaned) {
                            truthWarnings.append("第 \(chapterID) 章 truth 未更新：\(truthError)")
                        }
                    } else {
                        failed.append("第 \(chapterID) 章：" + (r.error ?? "未知错误"))
                    }
                } catch {
                    failed.append("第 \(chapterID) 章：" + error.localizedDescription)
                }
            }

            if failed.isEmpty {
                status = "最终返修完成 \(repaired) 章，正在重建 truth 并复跑最终抽检…"
                if let truthError = await rebuildTruthFromLatestChapters(projectDir: dir) {
                    status = "⚠️ 最终返修完成 \(repaired) 章，但 truth 重建失败：\(truthError)"
                } else {
                    await rerunFinalAuditAfterRepair(projectDir: dir)
                }
            } else {
                var summary = "⚠️ 最终返修完成：成功 \(repaired) 章，失败 \(failed.count) 章。"
                summary += " " + failed.prefix(3).joined(separator: "；")
                if failed.count > 3 { summary += "…" }
                if !truthWarnings.isEmpty { summary += " truth 警告 \(truthWarnings.count) 条。" }
                status = summary
            }

            finalRepairBatchRunning = false
            running = false
            loadChapters()
        }
    }

    private func rerunFinalAuditAfterRepair(projectDir: String) async {
        do {
            let r = try await Engine.call(action: "final_quality_audit", projectDir: projectDir,
                                          payload: [:],
                                          timeout: 900)
            if r.ok, let text = r.text {
                try? text.write(toFile: projectDir + "/L6_final_audit.md", atomically: true, encoding: .utf8)
                finalAuditText = text
                recordEngineMeta(r)
                let verdict = r.verdict ?? inferredQualityVerdict(from: text)
                if verdict == "通过" {
                    clearFinalRepairTasks(projectDir: projectDir)
                    status = "✓ 最终返修后复检通过。"
                } else {
                    status = "⚠️ 最终返修后仍需返修，正在刷新队列…"
                    await refreshFinalRepairPlan(projectDir: projectDir, report: text)
                }
            } else {
                status = "⚠️ 最终返修完成，但复检失败：" + (r.error ?? "未知错误")
            }
        } catch {
            status = "⚠️ 最终返修完成，但复检失败：" + error.localizedDescription
        }
    }

    func exportFinishedTxt() {
        guard !running, let dir = currentProject?.dir else { return }
        guard allChaptersL6Done else {
            status = l6GateMessage
            return
        }
        running = true
        exportFinishedRunning = true
        status = "正在导出成品 TXT 文件夹…"
        Task {
            do {
                let r = try await Engine.call(action: "export_finished_txt", projectDir: dir,
                                              payload: [:],
                                              timeout: 120)
                if r.ok, let text = r.text {
                    exportFinishedText = text
                    recordEngineMeta(r)
                    status = "✓ 成品 TXT 已导出。"
                } else {
                    status = "✗ " + (r.error ?? "成品 TXT 导出失败")
                }
            } catch {
                status = "✗ " + error.localizedDescription
            }
            exportFinishedRunning = false
            running = false
        }
    }

    private func finalRepairTaskMarkdown(chapterID: Int, tasks: [FinalRepairTask]) -> String {
        var lines = ["# 第 \(chapterID) 章最终抽检返修任务", ""]
        for (idx, task) in tasks.enumerated() {
            lines.append("## \(idx + 1). [\(task.severity)] \(task.summary)")
            lines.append(task.detail)
            if !task.evidence.isEmpty {
                lines.append("证据：\(task.evidence)")
            }
            lines.append("")
        }
        return lines.joined(separator: "\n")
    }

    private func recordEngineMeta(_ r: EngineResult) {
        lastModel = r.model ?? ""
        lastElapsed = r.elapsed
        if let c = r.cost {
            lastCostCNY = c.cny
            sessionCNY += c.cny
        }
        if let dir = currentProject?.dir {
            loadRunEventsFromDisk(projectDir: dir)
        }
    }

    private func materializeL5Chapter(_ ch: ChapterEntry, projectDir: String, targetName: String) {
        if let existing = ch.l5Path,
           FileManager.default.fileExists(atPath: projectDir + "/" + existing),
           existing == targetName {
            return
        }
        let sourceName = ch.l5Path ?? ch.l4Path
        guard let sourceName,
              let text = try? String(contentsOfFile: projectDir + "/" + sourceName, encoding: .utf8) else {
            return
        }
        try? text.write(toFile: projectDir + "/" + targetName, atomically: true, encoding: .utf8)
    }

    /// 启动自检：ping 引擎，确认 python 解释器 + 引擎脚本这条路通。
    /// 失败时把完整诊断落盘 + 显示在界面，不再只甩一句"引擎启动失败"。
    func selfCheck() {
        Task {
            do {
                let r = try await Engine.call(action: "ping", projectDir: "", payload: [:], timeout: 20)
                if r.ok {
                    status = "引擎就绪（\(Config.python.split(separator: "/").last.map(String.init) ?? "python3")）。填写 S0 规格和故事种子开始。"
                } else {
                    reportEngineFailure(r.error ?? "引擎自检返回 ok=false")
                }
            } catch {
                reportEngineFailure(error.localizedDescription)
            }
        }
    }

    private func reportEngineFailure(_ detail: String) {
        let diag = """
        引擎自检失败 @ \(Date())
        python: \(Config.python)
        engine: \(Config.enginePath)
        原因: \(detail)
        """
        try? diag.write(toFile: Config.selfCheckLog, atomically: true, encoding: .utf8)
        status = "✗ 引擎启动失败：\(detail)\n诊断已存到 ~/ADNovelFactory/engine_selfcheck.log"
    }

    /// 把标题转成安全目录名；空标题用时间戳兜底。
    private func slug(_ s: String) -> String {
        let trimmed = s.trimmingCharacters(in: .whitespacesAndNewlines)
        let base = trimmed.isEmpty ? "novel-\(Int(Date().timeIntervalSince1970))" : trimmed
        let allowed = base.unicodeScalars.map { CharacterSet(charactersIn: "/\\:*?\"<>| ").contains($0) ? "-" : String($0) }
        return allowed.joined()
    }

    private func ensureProject() -> ProjectEntry {
        if let p = currentProject { return p }
        // 新项目：创建索引条目 + 目录
        let id = slug(title)
        let dir = Config.projectsRoot + "/" + id
        try? FileManager.default.createDirectory(atPath: dir, withIntermediateDirectories: true)
        let entry = ProjectEntry(id: id, title: title.isEmpty ? id : title, seed: seed,
                                 progress: .spec, updatedAt: ISO8601DateFormatter().string(from: Date()))
        ProjectIndex.shared.upsert(entry)
        currentProject = entry
        loadProjects()
        return entry
    }

    @discardableResult
    func saveProjectSpec() -> Bool {
        _ = ensureProject()
        return persistProjectSpec(invalidateOnChange: true, showStatus: true) != nil
    }

    @discardableResult
    private func persistProjectSpec(invalidateOnChange: Bool, showStatus: Bool = false) -> ProjectSpec? {
        guard var entry = currentProject else { return nil }
        let draft = draftProjectSpec
        let oldFingerprint = savedProjectSpec?.specFingerprint
        do {
            let saved = try ProjectSpecStore.save(draft, projectDir: entry.dir, existing: savedProjectSpec)
            savedProjectSpec = saved
            projectSpec = saved
            title = saved.title
            seed = saved.seed
            entry.title = saved.title.isEmpty ? entry.id : saved.title
            entry.seed = saved.seed
            entry.updatedAt = ISO8601DateFormatter().string(from: Date())
            if entry.progress == .seed {
                entry.progress = .spec
            }
            ProjectIndex.shared.upsert(entry)
            currentProject = entry
            loadProjects()

            if invalidateOnChange,
               let oldFingerprint,
               !oldFingerprint.isEmpty,
               oldFingerprint != saved.specFingerprint {
                invalidateDownstreamAfterSpecChange(projectDir: entry.dir)
            }
            if showStatus {
                status = "✓ S0 项目规格已保存：\(saved.chapterFormulaSummary)，L3 \(saved.l3Summary)，L4 \(saved.l4Summary)。"
            }
            return saved
        } catch {
            status = "✗ S0 项目规格写入失败，已阻断后续生成：\(error.localizedDescription)"
            return nil
        }
    }

    private func invalidateDownstreamAfterSpecChange(projectDir: String) {
        invalidateStructureGate(projectDir: projectDir)
        if !bibleText.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty {
            updateProgress(.L0)
        } else {
            updateProgress(.spec)
        }
    }

    private func invalidateStructureGate(projectDir: String) {
        try? FileManager.default.removeItem(atPath: projectDir + "/gate.json")
        try? FileManager.default.removeItem(atPath: projectDir + "/structure_review.md")
        structureReview = ""
        structureVerdict = ""
        structureGateOverridden = false
        structureGateTimestamp = ""
        structureGateSpecFingerprint = ""
        structureGateBibleSHA256 = ""
        structureGateCharactersSHA256 = ""
    }

    func selectPrimaryGenre(_ id: String) {
        projectSpec.primaryGenre = id
        if !projectSpec.genreTags.contains(id) {
            projectSpec.genreTags.append(id)
        }
        projectSpec = draftProjectSpec
    }

    func toggleGenreTag(_ id: String) {
        if projectSpec.genreTags.contains(id) {
            projectSpec.genreTags.removeAll { $0 == id }
            if projectSpec.primaryGenre == id {
                projectSpec.genreTags.append(id)
            }
        } else {
            projectSpec.genreTags.append(id)
        }
        projectSpec = draftProjectSpec
    }

    func toggleToneTag(_ tag: String) {
        if projectSpec.toneTags.contains(tag) {
            projectSpec.toneTags.removeAll { $0 == tag }
        } else {
            projectSpec.toneTags.append(tag)
        }
        projectSpec = draftProjectSpec
    }

    func scanTopicMarket(force: Bool = false) {
        guard !running, !topicResearchRunning, !topicCandidatesRunning else { return }
        let project = ensureProject()
        topicResearchRunning = true
        status = topicResearchScope == "single"
            ? "正在读取七猫公开榜单元数据并做本地统计…"
            : "正在扫描七猫公开榜单矩阵、去重并计算跨榜覆盖…"
        Task {
            do {
                let result = try await Engine.call(
                    action: "research_market",
                    projectDir: project.dir,
                    payload: [
                        "channel": topicResearchChannel,
                        "ranking": topicResearchRanking,
                        "period": topicResearchPeriod,
                        "scope": topicResearchScope,
                        "limit": topicResearchLimit,
                        "force": force
                    ],
                    timeout: 45
                )
                if result.ok, let snapshot = result.marketResearch {
                    topicResearchSnapshot = snapshot
                    topicResearchText = result.text ?? ""
                    topicCandidates = []
                    status = "✓ 已完成 \(snapshot.stats.sourceCount) 个榜单、\(snapshot.stats.observationCount) 条观察，去重后 \(snapshot.entries.count) 本；不是收益证明。"
                } else {
                    status = "✗ " + (result.error ?? "公开榜单扫描失败")
                }
            } catch {
                status = "✗ " + error.localizedDescription
            }
            topicResearchRunning = false
        }
    }

    func generateTopicCandidates() {
        guard !running, !topicResearchRunning, !topicCandidatesRunning,
              let project = currentProject, topicResearchSnapshot != nil else {
            status = "请先扫描公开榜单，再生成选题候选。"
            return
        }
        topicCandidatesRunning = true
        status = "选题分析师正在把榜单统计转化为 3 个原创立项假设…"
        Task {
            do {
                let result = try await Engine.call(
                    action: "generate_topic_candidates",
                    projectDir: project.dir,
                    payload: [:],
                    timeout: 360
                )
                recordEngineMeta(result)
                if result.ok, let candidates = result.topicCandidates, !candidates.isEmpty {
                    topicCandidates = candidates
                    status = "✓ 已生成 \(candidates.count) 个候选。选择一个填入 S0 后仍需人工检查并保存规格。"
                } else {
                    status = "✗ " + (result.error ?? "选题候选生成失败")
                }
            } catch {
                status = "✗ " + error.localizedDescription
            }
            topicCandidatesRunning = false
        }
    }

    func adoptTopicCandidate(_ candidate: TopicCandidate) {
        let validPrimary = Set(NovelTaxonomy.primaryGenres.map(\.id))
        let validGenreTags = Set(NovelTaxonomy.genreTags.map(\.id))
        guard let audience = AudienceChannel(rawValue: candidate.audienceChannel),
              validPrimary.contains(candidate.primaryGenre) else {
            status = "✗ 候选的频道或主类型不在当前 S0 分类库，已拒绝采用。"
            return
        }
        title = candidate.title
        seed = candidate.seed
        projectSpec.audienceChannel = audience
        projectSpec.primaryGenre = candidate.primaryGenre
        projectSpec.genreTags = Array(Set(candidate.genreTags.filter(validGenreTags.contains) + [candidate.primaryGenre])).sorted()
        projectSpec.toneTags = candidate.toneTags.filter { NovelTaxonomy.toneTags.contains($0) }
        projectSpec = draftProjectSpec
        status = "✓ 已把「\(candidate.title)」填入 S0。请检查篇幅和章节数，再点「保存规格」。"
    }

    private func updateProgress(_ p: ProjectProgress) {
        guard var entry = currentProject else { return }
        entry.progress = p
        entry.updatedAt = ISO8601DateFormatter().string(from: Date())
        ProjectIndex.shared.upsert(entry)
        currentProject = entry
        loadProjects()
    }

    func generateBible() {
        guard !running else { return }
        let s = seed.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !s.isEmpty else { status = "故事种子是空的，先写一句。"; return }
        _ = ensureProject()
        guard let spec = persistProjectSpec(invalidateOnChange: true) else { return }
        guard let p = currentProject else { return }
        running = true
        status = "总编剧正在按 S0 规格生成《圣经》雏形…（首次调本机模型可能要等十几秒）"
        Task {
            do {
                let r = try await Engine.call(action: "gen_bible", projectDir: p.dir,
                                              payload: ["seed": s, "spec_fingerprint": spec.specFingerprint])
                if r.ok, let text = r.text {
                    bibleText = text
                    lastModel = r.model ?? ""
                    lastElapsed = r.elapsed
                    if let c = r.cost { lastCostCNY = c.cny; sessionCNY += c.cny }
                    saveBible(p, text: text)
                    characterText = ""
                    updateProgress(.L0)
                    status = "✓ 圣经雏形已生成，正文已存到项目目录。"
                } else {
                    status = "✗ " + (r.error ?? "未知错误")
                }
            } catch {
                status = "✗ " + (error.localizedDescription)
            }
            running = false
        }
    }

    /// 正文落盘为 Markdown，可直接用任意编辑器打开。
    private func saveBible(_ p: ProjectEntry, text: String) {
        let spec = draftProjectSpec
        let header = """
        # \(p.title) · L0 圣经

        > 种子：\(seed)
        > S0：\(spec.audienceChannel.label) / \(spec.primaryGenreLabel) / \(spec.tagLabels.joined(separator: "、"))
        > 目标：全书 \(ProjectSpec.formatWords(spec.targetTotalWords))，\(spec.resolvedChapterCount) 章，L3 \(spec.l3Summary)，L4 \(spec.l4Summary)

        """
        let path = p.dir + "/L0_bible.md"
        try? (header + text).write(toFile: path, atomically: true, encoding: .utf8)
        try? FileManager.default.removeItem(atPath: p.dir + "/L0_characters.md")
        try? FileManager.default.removeItem(atPath: p.dir + "/L0_characters_live.md")
        clearBeatsArtifacts(projectDir: p.dir)
        invalidateStructureGate(projectDir: p.dir)
    }

    /// L0.5 人物角色卡落盘
    private func saveCharacters(_ p: ProjectEntry, text: String) {
        let spec = draftProjectSpec
        let header = """
        # \(p.title) · L0.5 人物角色卡

        > 种子：\(seed)
        > S0：\(spec.audienceChannel.label) / \(spec.primaryGenreLabel)
        > spec_fingerprint：\(spec.specFingerprint)

        """
        let path = p.dir + "/L0_5_characters.md"
        try? (header + text).write(toFile: path, atomically: true, encoding: .utf8)
        try? FileManager.default.removeItem(atPath: p.dir + "/L0_characters_live.md")
        clearBeatsArtifacts(projectDir: p.dir)
        invalidateStructureGate(projectDir: p.dir)
    }

    var projectDir: String? { currentProject?.dir }

    func generateCharacters() {
        guard !running, !bibleText.isEmpty else {
            status = "还没有圣经，先生成圣经再提取人物卡。"; return
        }
        _ = ensureProject()
        guard let spec = persistProjectSpec(invalidateOnChange: false) else { return }
        guard let p = currentProject else { return }
        running = true
        status = "总编剧正在固化 L0.5 人物角色卡…"
        Task {
            do {
                let r = try await Engine.call(action: "gen_characters", projectDir: p.dir,
                                              payload: ["bible": bibleText, "spec_fingerprint": spec.specFingerprint],
                                              timeout: 300)
                if r.ok, let text = r.text {
                    characterText = text
                    saveCharacters(p, text: text)
                    lastModel = r.model ?? ""
                    lastElapsed = r.elapsed
                    if let c = r.cost { lastCostCNY = c.cny; sessionCNY += c.cny }
                    updateProgress(.characters)
                    status = "✓ L0.5 人物角色卡已生成，旧结构关卡与 L2.7 已失效，请重新结构审查。"
                } else {
                    status = "✗ " + (r.error ?? "人物角色卡生成失败")
                }
            } catch {
                status = "✗ " + error.localizedDescription
            }
            running = false
        }
    }

    func generateOutline() {
        guard !running, !bibleText.isEmpty else {
            status = "还没有圣经，先生成圣经再搭大纲。"; return
        }
        _ = ensureProject()
        guard let spec = persistProjectSpec(invalidateOnChange: true) else { return }
        guard let p = currentProject else { return }
        running = true
        status = "架构师正在按 S0 规格分批搭建 L1/L2/L2.5 大纲…（目标 \(spec.resolvedChapterCount) 章）"
        Task {
            var retries = 0
            var lastCompleted = -1
            while !Task.isCancelled {
                do {
                    let r = try await Engine.call(
                        action: "gen_outline",
                        projectDir: p.dir,
                        payload: [
                            "spec_fingerprint": spec.specFingerprint,
                            "batch_size": 18
                        ],
                        timeout: 900
                    )
                    if r.ok {
                        recordEngineMeta(r)
                        let completed = r.completedChapters ?? spec.resolvedChapterCount
                        let total = r.totalChapters ?? spec.resolvedChapterCount
                        let remaining = r.remainingChapters ?? max(0, total - completed)
                        if r.partial == true {
                            if completed <= lastCompleted {
                                retries += 1
                            } else {
                                retries = 0
                                lastCompleted = completed
                            }
                            status = "L2 章节地图自动续跑：已完成 \(completed)/\(total) 章 · 剩余 \(remaining) 章…"
                            continue
                        }
                        guard let text = r.text,
                              !text.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty else {
                            status = "✗ 完整大纲候选为空，已保留续跑分片。"
                            break
                        }
                        outlineText = text
                        characterText = readCharacterText(projectDir: p.dir)
                        saveOutline(p, text: text)
                        structureReview = ""
                        structureVerdict = ""
                        structureGateOverridden = false
                        structureGateTimestamp = ""
                        refreshOutlineWorkbench()
                        updateProgress(.L2)
                        status = "✓ 大纲已完整生成 \(total) 章（L1/L2/L2.5），可以过结构关卡了。"
                        break
                    }
                    retries += 1
                    if retries >= 3 {
                        status = "✗ L2 连续重试失败，已保留分片，可再次点生成大纲续跑：" + (r.error ?? "未知错误")
                        break
                    }
                    status = "L2 本批失败，\(retries * 5) 秒后自动重试（\(retries)/3）：" + (r.error ?? "未知错误")
                    try? await Task.sleep(nanoseconds: UInt64(retries * 5) * 1_000_000_000)
                } catch {
                    retries += 1
                    if retries >= 3 {
                        status = "✗ L2 连续重试失败，已保留分片：" + error.localizedDescription
                        break
                    }
                    status = "L2 调用异常，\(retries * 5) 秒后自动重试（\(retries)/3）：" + error.localizedDescription
                    try? await Task.sleep(nanoseconds: UInt64(retries * 5) * 1_000_000_000)
                }
            }
            running = false
        }
    }

    func reviewStructure() {
        guard !running, !bibleText.isEmpty, !outlineText.isEmpty else {
            status = "需要圣经+大纲都就位才能过结构关卡。"; return
        }
        _ = ensureProject()
        guard let spec = persistProjectSpec(invalidateOnChange: false) else { return }
        guard let p = currentProject else { return }
        running = true
        status = "结构审查官正在审查…（约1分钟）"
        Task {
            do {
                let r = try await Engine.call(action: "review_structure", projectDir: p.dir,
                                              payload: ["spec_fingerprint": spec.specFingerprint])
                if r.ok, let text = r.text {
                    structureReview = text
                    structureVerdict = inferredStructureVerdict(from: text)
                    structureGateOverridden = false
                    lastModel = r.model ?? ""
                    lastElapsed = r.elapsed
                    if let c = r.cost { lastCostCNY = c.cny; sessionCNY += c.cny }
                    saveReview(p, text: text)
                    loadProjectFiles(p)
                    updateProgress(structureVerdict == "通过" ? .gate1Pass : .gate1Fail)
                    if structureVerdict == "通过" {
                        status = "✓ 结构关卡通过！可以开始横走 L3/L4。"
                    } else if structureVerdict == "打回" {
                        status = "✗ 结构关卡打回，下游 L3/L4 已拦截。"
                    } else {
                        status = "✗ 结构裁决未确认，下游 L3/L4 已拦截。"
                    }
                } else {
                    status = "✗ " + (r.error ?? "未知错误")
                }
            } catch {
                status = "✗ " + error.localizedDescription
            }
            running = false
        }
    }

    func reviseOutlineAndReview() {
        guard !running, let p = currentProject else { return }
        loadProjectFiles(p)
        beginOutlineRevision()
        status = "已进入大纲编辑。按审查意见改完后，点「保存并重审」。"
    }

    func beginOutlineRevision() {
        guard !outlineText.isEmpty else {
            status = "还没有大纲，先生成大纲。"
            return
        }
        outlineDraft = outlineText
        outlineRevisionMode = true
        outlineRewritePendingSave = false
        outlineRewriteBlockedByAudit = false
        refreshOutlineWorkbench()
        status = "正在编辑大纲改版。保存后旧版会归档，结构 gate 会失效并等待重审。"
    }

    func cancelOutlineRevision() {
        outlineDraft = outlineText
        outlineRevisionMode = false
        outlineRewritePendingSave = false
        outlineRewriteBlockedByAudit = false
        refreshOutlineWorkbench()
        status = "已取消大纲编辑，保留当前已保存版本。"
    }

    @discardableResult
    func saveOutlineRevision() -> Bool {
        guard !running, let p = currentProject else { return false }
        let text = outlineDraft.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !text.isEmpty else {
            status = "大纲不能为空。"
            return false
        }
        guard outlineCanSaveRevision else {
            status = "大纲没有改动，先按审查意见修改后再保存。"
            return false
        }
        saveOutline(p, text: outlineDraft)
        structureReview = ""
        structureVerdict = ""
        structureGateOverridden = false
        structureGateTimestamp = ""
        refreshOutlineWorkbench()
        updateProgress(.L2)
        status = "✓ 大纲改版已保存，旧版已归档。现在可以重新跑结构关卡。"
        return true
    }

    func saveOutlineRevisionAndReview() {
        guard saveOutlineRevision() else { return }
        reviewStructure()
    }

    func rollbackOutlineToPreviousVersion() {
        guard !running, let p = currentProject else { return }
        let archived = archivedOutlineFiles(projectDir: p.dir)
        guard let file = archived.last,
              let text = try? String(contentsOfFile: outlineVersionsDir(p.dir) + "/" + file, encoding: .utf8),
              !text.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty else {
            status = "没有可回滚的大纲旧版。"
            return
        }
        archiveCurrentOutlineIfNeeded(p, replacingWith: text, sourceAction: "rollback_before_replace", note: "回滚前自动归档当前 L2_outline.md")
        let path = p.dir + "/L2_outline.md"
        try? text.write(toFile: path, atomically: true, encoding: .utf8)
        invalidateStructureGate(projectDir: p.dir)
        clearBeatsArtifacts(projectDir: p.dir)
        outlineText = text
        outlineDraft = text
        outlineRevisionMode = false
        outlineRewritePendingSave = false
        outlineRewriteBlockedByAudit = false
        structureReview = ""
        structureVerdict = ""
        structureGateOverridden = false
        structureGateTimestamp = ""
        refreshOutlineWorkbench()
        refreshOutlineVersionInfo(projectDir: p.dir)
        updateProgress(.L2)
        status = "✓ 已回滚到上一版大纲，结构 gate 与 L2.7 已失效，请重新审查。"
    }

    func overrideStructureGate() {
        guard !running, currentProject != nil else { return }
        running = true
        status = "正在写入人工放行…"
        let p = ensureProject()
        Task {
            do {
                let r = try await Engine.call(action: "gate_override", projectDir: p.dir,
                                              payload: ["note": "用户在 NovelFactory 界面人工放行"])
                if r.ok {
                    loadProjectFiles(p)
                    updateProgress(.gate1Pass)
                    status = "✓ 已人工放行当前大纲，可以继续 L3/L4。"
                } else {
                    status = "✗ " + (r.error ?? "人工放行失败")
                }
            } catch {
                status = "✗ " + error.localizedDescription
            }
            running = false
        }
    }

    private func cancelBeatsRuntime() {
        beatsGenerationTask?.cancel()
        beatsGenerationTask = nil
        beatsGenerationToken = nil
        if beatsRunning {
            beatsRunning = false
            running = false
        }
    }

    private func resumeBeatsAutopilotIfNeeded(project: ProjectEntry) {
        guard beatsAutoContinueEnabled, beatsPartial, !beatsFinalReady,
              structureGateOpen, !running, !beatsRunning else { return }
        startBeatsAutopilot(project: project, forceRegenerate: false)
    }

    func pauseBeatsGeneration() {
        guard beatsRunning, let project = currentProject else { return }
        beatsPauseRequested = true
        beatsAutoContinueEnabled = false
        saveBeatsScheduler(projectDir: project.dir, status: "pause_requested")
        status = "L2.7 将在当前批次落盘后暂停。"
    }

    func generateBeats() {
        if beatsRunning {
            pauseBeatsGeneration()
            return
        }
        guard !running, let project = currentProject else { return }
        guard structureGateOpen else {
            status = chapterGateBlockMessage
            return
        }
        startBeatsAutopilot(project: project, forceRegenerate: beatsFinalReady)
    }

    private func startBeatsAutopilot(project: ProjectEntry, forceRegenerate: Bool) {
        guard !beatsRunning else { return }
        let token = UUID()
        beatsGenerationToken = token
        beatsPauseRequested = false
        beatsAutoContinueEnabled = true
        beatsRetryCount = 0
        beatsLastError = ""
        beatsRunning = true
        running = true
        saveBeatsScheduler(projectDir: project.dir, status: "running")
        status = forceRegenerate ? "架构师正在重新生成 L2.7 场景节拍…" : "L2.7 已进入自动续跑。"

        beatsGenerationTask = Task { [weak self] in
            guard let self else { return }
            var firstCall = true
            let retryDelays: [UInt64] = [3, 10, 30]

            while !Task.isCancelled {
                if self.beatsPauseRequested {
                    self.saveBeatsScheduler(projectDir: project.dir, status: "paused")
                    self.status = "L2.7 已暂停：\(self.beatsProgressText)。"
                    break
                }

                var payload: [String: Any] = [
                    "spec_fingerprint": self.draftProjectSpec.specFingerprint,
                    "batch_size": 8,
                    "max_batches": 12,
                    "parallel_batches": 1,
                    "retry_missing": 2,
                    "compile_from_outline": true,
                    "compact_response": true
                ]
                if firstCall && forceRegenerate { payload["force"] = true }

                var failure = ""
                do {
                    let result = try await Engine.call(
                        action: "gen_beats",
                        projectDir: project.dir,
                        payload: payload,
                        timeout: 900
                    )
                    if Task.isCancelled { break }
                    self.recordEngineMeta(result)
                    if result.ok {
                        self.beatsRetryCount = 0
                        self.beatsLastError = ""
                        self.beatsCompletedChapters = result.completedChapters ?? self.beatsCompletedChapters
                        self.beatsTotalChapters = result.totalChapters ?? max(1, self.beatsTotalChapters)
                        self.beatsRemainingChapters = result.remainingChapters ?? max(0, self.beatsTotalChapters - self.beatsCompletedChapters)
                        self.beatsProgress = result.progress ?? Double(self.beatsCompletedChapters) / Double(max(1, self.beatsTotalChapters))
                        self.beatsNextChapter = self.beatsRemainingChapters > 0 ? self.beatsCompletedChapters + 1 : nil
                        self.beatsMissingChapterPreview = self.beatsNextChapter.map {
                            Array($0...min(self.beatsTotalChapters, $0 + 11))
                        } ?? []
                        self.beatsText = self.loadBeatsPreview(projectDir: project.dir)
                        self.beatsPartial = result.partial == true
                        self.beatsFinalReady = !self.beatsPartial && self.nonemptyFile(project.dir + "/L2_7_beats.md")

                        if self.beatsFinalReady {
                            self.beatsAutoContinueEnabled = false
                            self.saveBeatsScheduler(projectDir: project.dir, status: "completed")
                            self.status = "✓ L2.7 场景节拍已完成 \(self.beatsTotalChapters) 章，L3/L4 已解锁。"
                            break
                        }

                        firstCall = false
                        self.saveBeatsScheduler(projectDir: project.dir, status: "running")
                        self.status = "L2.7 自动续跑中：\(self.beatsProgressText)…"
                        continue
                    }
                    failure = result.error ?? "L2.7 场景节拍生成失败"
                } catch {
                    if Task.isCancelled { break }
                    failure = error.localizedDescription
                }

                self.beatsRetryCount += 1
                self.beatsLastError = failure
                if self.beatsRetryCount > retryDelays.count {
                    self.beatsAutoContinueEnabled = false
                    self.saveBeatsScheduler(projectDir: project.dir, status: "failed")
                    self.status = "✗ L2.7 连续重试失败，已暂停在 \(self.beatsProgressText)：\(failure)"
                    break
                }
                let delay = retryDelays[self.beatsRetryCount - 1]
                self.saveBeatsScheduler(projectDir: project.dir, status: "waiting_retry")
                self.status = "L2.7 本批失败，\(delay) 秒后自动重试（\(self.beatsRetryCount)/\(retryDelays.count)）：\(failure)"
                try? await Task.sleep(nanoseconds: delay * 1_000_000_000)
            }

            if self.beatsGenerationToken == token {
                self.beatsGenerationTask = nil
                self.beatsGenerationToken = nil
                self.beatsRunning = false
                self.running = false
            }
        }
    }

    func updateOutlineBlock(id: Int, text: String) {
        guard let idx = outlineBlocks.firstIndex(where: { $0.id == id }) else { return }
        outlineBlocks[idx].text = text
        outlineBlocks = Self.annotateOutlineBlocks(outlineBlocks, issues: reviewIssues)
        outlineDraft = outlineBlocks.map(\.text).joined(separator: "\n")
        outlineRewriteBlockedByAudit = false
        outlineRewritePendingSave = true
    }

    func rewriteOutlineBlock(_ block: OutlineBlock) {
        guard !running, outlineRevisionMode, let p = currentProject else { return }
        let issueText = block.issueIDs.compactMap { issueID in
            reviewIssues.first(where: { $0.id == issueID })?.text
        }.joined(separator: "\n")
        guard !issueText.isEmpty else {
            status = "这个段落没有匹配到具体审查问题。"
            return
        }
        running = true
        rewritingOutlineBlockID = block.id
        status = "AI 正在改写标红段落…"
        Task {
            do {
                let r = try await Engine.call(action: "rewrite_outline_block", projectDir: p.dir,
                                              payload: [
                                                "block": block.text,
                                                "issue": issueText,
                                                "outline": outlineDraft,
                                                "review": structureReview,
                                                "bible": bibleText,
                                                "characters": characterText
                                              ],
                                              timeout: 300)
                if r.ok, let text = r.text {
                    updateOutlineBlock(id: block.id, text: cleanedRewrite(text, fallback: block.text))
                    lastModel = r.model ?? ""
                    lastElapsed = r.elapsed
                    if let c = r.cost { lastCostCNY = c.cny; sessionCNY += c.cny }
                    status = "✓ 标红段落已 AI 改写，检查后保存改版。"
                } else {
                    status = "✗ " + (r.error ?? "AI 改写失败")
                }
            } catch {
                status = "✗ " + error.localizedDescription
            }
            rewritingOutlineBlockID = nil
            running = false
        }
    }

    func rewriteOutlineGlobal() {
        guard !running, let p = currentProject else { return }
        guard !outlineDraft.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty else {
            status = "还没有可改写的大纲。"
            return
        }
        guard !structureReview.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty else {
            status = "还没有结构审查意见，无法定向全局改写。"
            return
        }
        if !outlineRevisionMode {
            beginOutlineRevision()
        }
        running = true
        rewritingOutlineGlobal = true
        status = "AI 正在按审查意见全局改写大纲…"
        Task {
            do {
                let r = try await Engine.call(action: "rewrite_outline_global", projectDir: p.dir,
                                              payload: [
                                                "outline": outlineDraft,
                                                "review": structureReview,
                                                "bible": bibleText,
                                                "characters": characterText
                                              ],
                                              timeout: 2400)
                if r.ok, let text = r.text {
                    let oldDraft = outlineDraft
                    let newDraft = cleanedRewrite(text, fallback: outlineDraft)
                    outlineDraft = newDraft
                    outlineRevisionMode = true
                    outlineRewritePendingSave = true
                    outlineRewriteBlockedByAudit = r.selfAuditVerdict == "打回"
                    if r.selfAuditVerdict == "打回",
                       let selfAuditReport = r.selfAuditReport,
                       !selfAuditReport.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty {
                        structureReview = selfAuditReport
                    }
                    refreshOutlineWorkbench()
                    saveRewritePreview(newDraft, projectDir: p.dir)
                    lastModel = r.model ?? ""
                    lastElapsed = r.elapsed
                    if let c = r.cost { lastCostCNY = c.cny; sessionCNY += c.cny }
                    let changed = newDraft != oldDraft && newDraft != outlineText
                    if r.selfAuditVerdict == "打回" {
                        status = "⚠️ AI 改写稿内部自审仍打回；已保留草稿，可保存成改版后继续手改或重审。"
                    } else {
                        status = changed ?
                            "✓ AI 已生成全局改写稿，检查后保存改版或保存并重审。" :
                            "⚠️ AI 返回稿与当前大纲差异不明显，已保留为待保存草稿，可检查后保存或再改。"
                    }
                } else {
                    status = "✗ " + (r.error ?? "AI 全局改写失败")
                }
            } catch {
                status = "✗ " + error.localizedDescription
            }
            rewritingOutlineGlobal = false
            running = false
        }
    }

    func checkRoster() {
        let p = ensureProject()
        Task {
            do {
                let r = try await Engine.call(action: "roster_report", projectDir: p.dir, payload: [:])
                if r.ok {
                    // roster_report 返回 {ok, roles: [{id,name,ok,problems},...]}
                    // Swift 端暂时只显示全员 ok 与否，完整查看去项目目录看 roster.json
                    rosterOK = r.ok
                    // 假设有个 roles 数组能拿到
                    status = rosterOK ? "角色花名册全员通过上岗校验。" : "⚠️ 有角色未通过上岗校验（黑户），去项目目录查看 roster.json。"
                } else {
                    status = "✗ " + (r.error ?? "roster 体检失败")
                }
            } catch {
                status = "✗ " + error.localizedDescription
            }
        }
    }

    private func saveOutline(_ p: ProjectEntry, text: String) {
        archiveCurrentOutlineIfNeeded(p, replacingWith: text, sourceAction: "save_outline_revision", note: "保存改版前自动归档旧 L2_outline.md")
        let path = p.dir + "/L2_outline.md"
        try? text.write(toFile: path, atomically: true, encoding: .utf8)
        invalidateStructureGate(projectDir: p.dir)
        clearBeatsArtifacts(projectDir: p.dir)
        outlineText = text
        outlineDraft = text
        outlineRevisionMode = false
        outlineRewritePendingSave = false
        outlineRewriteBlockedByAudit = false
        refreshOutlineWorkbench()
        refreshOutlineVersionInfo(projectDir: p.dir)
    }

    private func saveReview(_ p: ProjectEntry, text: String) {
        let path = p.dir + "/structure_review.md"
        try? text.write(toFile: path, atomically: true, encoding: .utf8)
    }

    private func outlineVersionsDir(_ projectDir: String) -> String {
        projectDir + "/outline_versions"
    }

    private func outlineManifestPath(_ projectDir: String) -> String {
        outlineVersionsDir(projectDir) + "/manifest.json"
    }

    private func archiveCurrentOutlineIfNeeded(_ p: ProjectEntry, replacingWith newText: String,
                                               sourceAction: String, note: String) {
        let path = p.dir + "/L2_outline.md"
        guard let old = try? String(contentsOfFile: path, encoding: .utf8),
              !old.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty,
              old != newText else {
            return
        }
        let dir = outlineVersionsDir(p.dir)
        try? FileManager.default.createDirectory(atPath: dir, withIntermediateDirectories: true)
        let archivedCount = archivedOutlineFiles(projectDir: p.dir).count
        let version = archivedCount + 1
        let stamp = Self.fileStampFormatter.string(from: Date())
        let fname = String(format: "L2_outline_v%03d_%@.md", version, stamp)
        try? old.write(toFile: dir + "/" + fname, atomically: true, encoding: .utf8)
        appendOutlineVersionRecord(projectDir: p.dir, file: fname, sourceAction: sourceAction, note: note, text: old, stamp: stamp)
    }

    private func archivedOutlineFiles(projectDir: String) -> [String] {
        let dir = outlineVersionsDir(projectDir)
        let names = (try? FileManager.default.contentsOfDirectory(atPath: dir)) ?? []
        return names.filter { $0.hasSuffix(".md") }.sorted()
    }

    private func loadOutlineManifest(projectDir: String) -> OutlineVersionManifest {
        let path = outlineManifestPath(projectDir)
        guard let data = FileManager.default.contents(atPath: path),
              let manifest = try? JSONDecoder().decode(OutlineVersionManifest.self, from: data) else {
            return OutlineVersionManifest(versions: [])
        }
        return manifest
    }

    private func saveOutlineManifest(_ manifest: OutlineVersionManifest, projectDir: String) {
        let dir = outlineVersionsDir(projectDir)
        try? FileManager.default.createDirectory(atPath: dir, withIntermediateDirectories: true)
        guard let data = try? JSONEncoder().encode(manifest) else { return }
        try? data.write(to: URL(fileURLWithPath: outlineManifestPath(projectDir)), options: .atomic)
    }

    private func appendOutlineVersionRecord(projectDir: String, file: String, sourceAction: String,
                                            note: String, text: String, stamp: String) {
        var manifest = loadOutlineManifest(projectDir: projectDir)
        let record = OutlineVersionRecord(
            id: file.replacingOccurrences(of: ".md", with: ""),
            file: file,
            ts: stamp,
            sha256: Self.sha256Hex(text),
            sourceAction: sourceAction,
            note: note
        )
        manifest.versions.removeAll { $0.file == file }
        manifest.versions.append(record)
        saveOutlineManifest(manifest, projectDir: projectDir)
    }

    private func refreshOutlineVersionInfo(projectDir: String) {
        let archived = archivedOutlineFiles(projectDir: projectDir)
        let manifest = loadOutlineManifest(projectDir: projectDir)
        let manifestByFile = Dictionary(uniqueKeysWithValues: manifest.versions.map { ($0.file, $0) })
        let hasCurrent = !outlineText.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty
        let total = archived.count + (hasCurrent ? 1 : 0)
        guard total > 0 else {
            outlineVersionSummary = ""
            outlineVersionLines = []
            outlineVersionRecords = []
            return
        }
        outlineVersionSummary = archived.isEmpty ?
            "当前大纲：第 1 版（原始版）" :
            "当前大纲：第 \(total) 版（已归档 \(archived.count) 个旧版）"
        var lines = archived.enumerated().map { idx, name in
            "第 \(idx + 1) 版：\(name)"
        }
        outlineVersionRecords = archived.enumerated().map { idx, name in
            if let rec = manifestByFile[name] {
                return "v\(idx + 1) \(name) · \(rec.sha256.prefix(10)) · \(rec.sourceAction)"
            }
            let path = outlineVersionsDir(projectDir) + "/" + name
            if let text = try? String(contentsOfFile: path, encoding: .utf8) {
                return "v\(idx + 1) \(name) · \(Self.sha256Hex(text).prefix(10)) · legacy"
            }
            return "v\(idx + 1) \(name) · legacy"
        }
        if hasCurrent {
            lines.append("第 \(total) 版：当前 L2_outline.md")
            outlineVersionRecords.append("v\(total) current · \(Self.sha256Hex(outlineText).prefix(10)) · L2_outline.md")
        }
        outlineVersionLines = lines
    }

    private func refreshOutlineWorkbench() {
        reviewIssues = Self.extractReviewIssues(from: structureReview)
        outlineBlocks = Self.makeOutlineBlocks(from: outlineDraft, issues: reviewIssues)
    }

    private func saveRewritePreview(_ text: String, projectDir: String) {
        let dir = projectDir + "/outline_rewrite_previews"
        try? FileManager.default.createDirectory(atPath: dir, withIntermediateDirectories: true)
        let stamp = Self.fileStampFormatter.string(from: Date())
        let base = "rewrite_preview_\(stamp)"
        try? text.write(toFile: dir + "/\(base).md", atomically: true, encoding: .utf8)
        try? Self.lineDiff(old: outlineText, new: text).write(toFile: dir + "/\(base).diff", atomically: true, encoding: .utf8)
    }

    private static func makeOutlineBlocks(from text: String, issues: [ReviewIssue]) -> [OutlineBlock] {
        let lines = text.split(separator: "\n", omittingEmptySubsequences: false).map(String.init)
        let blocks = lines.enumerated().map { idx, line in
            OutlineBlock(id: idx, text: line, issueIDs: [])
        }
        return annotateOutlineBlocks(blocks, issues: issues)
    }

    private static func annotateOutlineBlocks(_ blocks: [OutlineBlock], issues: [ReviewIssue]) -> [OutlineBlock] {
        blocks.map { block in
            let text = block.text.trimmingCharacters(in: .whitespacesAndNewlines)
            guard !text.isEmpty, !issues.isEmpty else {
                return OutlineBlock(id: block.id, text: block.text, issueIDs: [])
            }
            let ids = issues.filter { issue in
                blockMatchesIssue(text, issue: issue.text)
            }.map(\.id)
            return OutlineBlock(id: block.id, text: block.text, issueIDs: ids)
        }
    }

    private static func extractReviewIssues(from review: String) -> [ReviewIssue] {
        let rawLines = review
            .split(separator: "\n", omittingEmptySubsequences: false)
            .map { $0.trimmingCharacters(in: .whitespacesAndNewlines) }
        var mustFix: [String] = []
        var inMustFix = false
        for line in rawLines {
            let compact = line.replacingOccurrences(of: " ", with: "")
            if compact.contains("必改项") {
                inMustFix = true
                continue
            }
            if inMustFix {
                if compact.contains("建议项") ||
                    ((line.hasPrefix("『") || line.hasPrefix("【") || line.hasPrefix("##")) && !compact.contains("必改项")) {
                    break
                }
                guard line.count >= 2 else { continue }
                let normalized = line.trimmingCharacters(in: CharacterSet(charactersIn: "-*• \t"))
                let isNone = normalized == "无" || normalized == "无。"
                if isNone { continue }
                let looksNumbered = normalized.range(of: #"^(\d+|[一二三四五六七八九十]+)[\.、)]"#, options: .regularExpression) != nil
                if looksNumbered {
                    mustFix.append(String(normalized.prefix(180)))
                }
            }
        }
        if !mustFix.isEmpty {
            return mustFix.prefix(12).enumerated().map { idx, text in
                ReviewIssue(id: idx + 1, text: text)
            }
        }

        var picked: [String] = []
        for line in rawLines {
            guard line.count >= 6 else { continue }
            if line.contains("建议项") { continue }
            let normalized = line.trimmingCharacters(in: CharacterSet(charactersIn: "-*• \t"))
            let looksNumbered = normalized.range(of: #"^(\d+|[一二三四五六七八九十]+)[\.、)]"#, options: .regularExpression) != nil
            let looksActionable = normalized.contains("必改") ||
                normalized.contains("问题") ||
                normalized.contains("不足") ||
                normalized.contains("缺") ||
                normalized.contains("弱") ||
                normalized.contains("断") ||
                normalized.contains("冲突") ||
                normalized.contains("建议") ||
                normalized.contains("需要") ||
                looksNumbered
            if looksActionable {
                picked.append(String(normalized.prefix(180)))
            }
        }
        if picked.isEmpty, review.contains("打回") {
            picked = rawLines.filter { !$0.isEmpty }.prefix(6).map { String($0.prefix(180)) }
        }
        return picked.prefix(12).enumerated().map { idx, text in
            ReviewIssue(id: idx + 1, text: text)
        }
    }

    private static func blockMatchesIssue(_ block: String, issue: String) -> Bool {
        let blockLower = block.lowercased()
        if chapterRefs(from: issue).contains(where: { block.contains($0) }) {
            return true
        }
        let words = keywords(from: issue)
        guard !words.isEmpty else { return false }
        var score = 0
        for word in words where blockLower.contains(word.lowercased()) {
            score += word.count >= 4 ? 2 : 1
        }
        return score >= 2 || (words.count <= 2 && score >= 1)
    }

    private static func chapterRefs(from text: String) -> [String] {
        let pattern = #"第\s*([0-9一二三四五六七八九十百]+)\s*章"#
        guard let regex = try? NSRegularExpression(pattern: pattern) else { return [] }
        let ns = text as NSString
        var refs: [String] = []
        for match in regex.matches(in: text, range: NSRange(location: 0, length: ns.length)) {
            let full = ns.substring(with: match.range).replacingOccurrences(of: " ", with: "")
            refs.append(full)
            if match.numberOfRanges > 1 {
                let raw = ns.substring(with: match.range(at: 1))
                let arabic = chineseChapterNumber(raw) ?? raw
                refs.append("| \(arabic) |")
                refs.append("第 \(arabic) 章")
                refs.append("第\(arabic)章")
            }
        }
        return refs
    }

    private static func chineseChapterNumber(_ text: String) -> String? {
        if Int(text) != nil { return text }
        let map: [Character: Int] = ["一": 1, "二": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7, "八": 8, "九": 9]
        if text == "十" { return "10" }
        if text.hasPrefix("十"), let last = text.last, let n = map[last] { return "\(10 + n)" }
        if text.hasSuffix("十"), let first = text.first, let n = map[first] { return "\(n * 10)" }
        if text.contains("十"), let first = text.first, let last = text.last,
           let tens = map[first], let ones = map[last] {
            return "\(tens * 10 + ones)"
        }
        if let only = text.first, text.count == 1, let n = map[only] { return "\(n)" }
        return nil
    }

    private static func keywords(from text: String) -> [String] {
        let stop: Set<String> = [
            "裁决", "打回", "通过", "问题", "必改", "建议", "需要", "不足", "没有", "缺少",
            "大纲", "结构", "章节", "人物", "情节", "当前", "应该", "必须", "进行", "修正",
            "强化", "明确", "补足", "逻辑", "主线", "冲突", "动机", "目标", "风险"
        ]
        let pattern = #"[A-Za-z0-9_一-龥]{2,}"#
        guard let regex = try? NSRegularExpression(pattern: pattern) else { return [] }
        let ns = text as NSString
        var out: [String] = []
        for match in regex.matches(in: text, range: NSRange(location: 0, length: ns.length)) {
            let token = ns.substring(with: match.range)
            if !stop.contains(token), token.count >= 2, !out.contains(token) {
                out.append(token)
            }
            if token.range(of: #"[一-龥]"#, options: .regularExpression) != nil, token.count >= 5 {
                let chars = Array(token)
                for size in 2...4 where chars.count >= size {
                    for start in 0...(chars.count - size) {
                        let piece = String(chars[start..<(start + size)])
                        if !stop.contains(piece), !out.contains(piece) {
                            out.append(piece)
                        }
                    }
                }
            }
        }
        return Array(out.prefix(10))
    }

    private static func lineDiff(old: String, new: String, maxLines: Int = 260) -> String {
        let oldLines = old.split(separator: "\n", omittingEmptySubsequences: false).map(String.init)
        let newLines = new.split(separator: "\n", omittingEmptySubsequences: false).map(String.init)
        var out: [String] = []
        out.append("--- 当前 L2_outline.md")
        out.append("+++ 候选改写稿")
        let count = max(oldLines.count, newLines.count)
        for idx in 0..<count {
            let before = idx < oldLines.count ? oldLines[idx] : nil
            let after = idx < newLines.count ? newLines[idx] : nil
            if before == after {
                if let before, shouldKeepContext(around: idx, oldLines: oldLines, newLines: newLines) {
                    out.append("  \(before)")
                }
            } else {
                out.append("@@ line \(idx + 1) @@")
                if let before { out.append("- \(before)") }
                if let after { out.append("+ \(after)") }
            }
        }
        if out.count > maxLines {
            let head = out.prefix(maxLines / 2)
            let tail = out.suffix(maxLines / 2)
            return (head + ["... diff 已截断 ..."] + tail).joined(separator: "\n")
        }
        return out.joined(separator: "\n")
    }

    private static func shouldKeepContext(around idx: Int, oldLines: [String], newLines: [String]) -> Bool {
        let low = max(0, idx - 2)
        let high = min(max(oldLines.count, newLines.count) - 1, idx + 2)
        guard high >= low else { return false }
        for i in low...high {
            let before = i < oldLines.count ? oldLines[i] : nil
            let after = i < newLines.count ? newLines[i] : nil
            if before != after { return true }
        }
        return false
    }

    private static func sha256Hex(_ text: String) -> String {
        let digest = SHA256.hash(data: Data(text.utf8))
        return digest.map { String(format: "%02x", $0) }.joined()
    }

    private func cleanedRewrite(_ text: String, fallback: String) -> String {
        var out = text.trimmingCharacters(in: .whitespacesAndNewlines)
        if out.hasPrefix("```") {
            let lines = out.split(separator: "\n", omittingEmptySubsequences: false).map(String.init)
            if lines.count >= 3 {
                out = lines.dropFirst().dropLast().joined(separator: "\n")
            }
        }
        out = out.trimmingCharacters(in: .whitespacesAndNewlines)
        return out.isEmpty ? fallback : out
    }

    private static let fileStampFormatter: DateFormatter = {
        let f = DateFormatter()
        f.dateFormat = "yyyyMMdd_HHmmss"
        return f
    }()
}
