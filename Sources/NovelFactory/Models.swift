import Foundation

// MARK: - 引擎往返的数据模型（与 engine/novel_engine.py 的 JSON 协议一一对应）

/// 引擎返回的 token 用量。
struct Usage: Codable {
    let input: Int
    let output: Int
}

/// 引擎返回的单次成本。
struct Cost: Codable {
    let usd: Double
    let cny: Double
}

struct EngineConfigFile: Codable {
    var provider: String
    var providers: [String: EngineProviderProfile]?
    var agentModels: [String: AgentModelSetting]?

    static let defaultConfig = EngineConfigFile(
        provider: "northdipper",
        providers: EngineProviderProfile.defaultProfiles,
        agentModels: AgentModelSetting.defaultRoleSettings(defaultRef: "northdipper::deepseek-v4-flash")
    )

    init(provider: String, providers: [String: EngineProviderProfile]? = nil, agentModels: [String: AgentModelSetting]? = nil) {
        self.provider = provider
        self.providers = providers
        self.agentModels = agentModels
    }

    enum CodingKeys: String, CodingKey {
        case provider, providers
        case agentModels = "agent_models"
    }
}

struct EngineProviderProfile: Codable, Identifiable {
    var id: String
    var label: String
    var kind: String
    var enabled: Bool
    var baseURL: String
    var defaultModel: String
    var modelsText: String
    var apiKeyService: String
    var timeout: Int
    var freeLimited: Bool
    var note: String

    enum CodingKeys: String, CodingKey {
        case id, label, kind, enabled, timeout, note
        case baseURL = "base_url"
        case defaultModel = "default_model"
        case modelsText = "models_text"
        case apiKeyService = "api_key_service"
        case freeLimited = "free_limited"
    }

    var modelNames: [String] {
        let pieces = modelsText
            .split(whereSeparator: { $0 == "," || $0 == "\n" || $0 == "，" })
            .map { String($0).trimmingCharacters(in: .whitespacesAndNewlines) }
            .filter { !$0.isEmpty }
        let all = ([defaultModel] + pieces).filter { !$0.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty }
        return Array(NSOrderedSet(array: all)) as? [String] ?? all
    }

    static var defaultProfiles: [String: EngineProviderProfile] {
        let profiles = [
            EngineProviderProfile(id: "northdipper", label: "NorthDipper 中转站", kind: "openai", enabled: true,
                                  baseURL: "https://northdipper.ai/v1", defaultModel: "deepseek-v4-flash",
                                  modelsText: "deepseek-v4-flash,deepseek-v4-pro,qwen3.7-plus",
                                  apiKeyService: "NovelFactoryNorthDipperAPIKey",
                                  timeout: 600, freeLimited: false, note: "默认中转站，支持多模型按量计费"),
            EngineProviderProfile(id: "northdipper_2", label: "NorthDipper 通道 2", kind: "openai", enabled: false,
                                  baseURL: "https://northdipper.ai/v1", defaultModel: "deepseek-v4-pro",
                                  modelsText: "deepseek-v4-pro",
                                  apiKeyService: "NovelFactoryNorthDipperAPIKey_2",
                                  timeout: 600, freeLimited: false, note: "第二把 NorthDipper Key，可填写该 Key 支持的模型清单"),
            EngineProviderProfile(id: "northdipper_3", label: "NorthDipper 通道 3", kind: "openai", enabled: false,
                                  baseURL: "https://northdipper.ai/v1", defaultModel: "",
                                  modelsText: "",
                                  apiKeyService: "NovelFactoryNorthDipperAPIKey_3",
                                  timeout: 600, freeLimited: false, note: "第三把 NorthDipper Key，可用于只开放特定模型的账号"),
            EngineProviderProfile(id: "mlx", label: "MLX 本机", kind: "mlx", enabled: true,
                                  baseURL: "http://127.0.0.1:8080/v1",
                                  defaultModel: "local",
                                  modelsText: "local",
                                  apiKeyService: "",
                                  timeout: 1200, freeLimited: false,
                                  note: "本机模型，不产生 API 成本。通过 MLX_MODEL 或脚本参数指定模型后，运行 scripts/mlx_server.sh start。")
        ]
        return Dictionary(uniqueKeysWithValues: profiles.map { ($0.id, $0) })
    }
}

struct AgentModelSetting: Codable {
    var tier: String
    var modelRef: String

    enum CodingKeys: String, CodingKey {
        case tier
        case modelRef = "model_ref"
    }

    static func defaultRoleSettings(defaultRef: String) -> [String: AgentModelSetting] {
        var out: [String: AgentModelSetting] = [:]
        for role in AgentRoleDescriptor.defaultRoles {
            // 根据角色推荐不同的模型
            let modelRef: String
            switch role.recommendedTier {
            case "quality":
                // 质量优先：L0/L2/Gate/L5 Audit
                modelRef = "northdipper::deepseek-v4-pro"
            case "fast":
                // 快速响应：truth 档案
                modelRef = "northdipper::deepseek-v4-flash"
            default:
                // 平衡：L3/L4/L6
                modelRef = "northdipper::deepseek-v4-flash"
            }
            out[role.id] = AgentModelSetting(tier: role.recommendedTier, modelRef: modelRef)
        }
        return out
    }
}

struct AgentRoleDescriptor: Identifiable {
    let id: String
    let name: String
    let stage: String
    let recommendedTier: String

    static let defaultRoles: [AgentRoleDescriptor] = [
        .init(id: "market_analyst", name: "选题分析师", stage: "S-1", recommendedTier: "quality"),
        .init(id: "chief_writer", name: "总编剧", stage: "L0/L0.5/L0.6", recommendedTier: "quality"),
        .init(id: "architect", name: "架构师", stage: "L2/改纲", recommendedTier: "quality"),
        .init(id: "structure_auditor", name: "结构审查官", stage: "Gate", recommendedTier: "quality"),
        .init(id: "draft_writer", name: "草稿写手", stage: "L3", recommendedTier: "balanced"),
        .init(id: "expand_writer", name: "扩容/返工写手", stage: "L4/L5 Fix", recommendedTier: "balanced"),
        .init(id: "batch_auditor", name: "质量闸", stage: "L5/L6 Audit", recommendedTier: "quality"),
        .init(id: "polisher", name: "润色师", stage: "L6", recommendedTier: "balanced"),
        .init(id: "truth_archivist", name: "真相档案官", stage: "truth.json", recommendedTier: "fast")
    ]
}

struct ProviderModelOption: Identifiable {
    let id: String
    let label: String
    let providerID: String
    let providerLabel: String
    let providerKind: String
    let modelName: String
    let freeLimited: Bool

    init(id: String, label: String, providerID: String = "", providerLabel: String = "",
         providerKind: String = "", modelName: String = "", freeLimited: Bool = false) {
        self.id = id
        self.label = label
        self.providerID = providerID
        self.providerLabel = providerLabel
        self.providerKind = providerKind
        self.modelName = modelName
        self.freeLimited = freeLimited
    }
}

struct ProviderProbeResult: Codable, Identifiable {
    var providerID: String
    var label: String
    var model: String
    var kind: String
    var ok: Bool
    var error: String?
    var elapsed: Double?

    var id: String { providerID }

    enum CodingKeys: String, CodingKey {
        case label, model, kind, ok, error, elapsed
        case providerID = "provider_id"
    }
}

struct MarketResearchSource: Codable {
    let id: String
    let label: String
    let url: String
    let entryCount: Int?
    let error: String?

    enum CodingKeys: String, CodingKey {
        case id, label, url, error
        case entryCount = "entry_count"
    }
}

struct MarketGenreStat: Codable, Identifiable {
    let name: String
    let count: Int
    let share: Double
    let averageHeat: Int?

    var id: String { name }

    enum CodingKeys: String, CodingKey {
        case name, count, share
        case averageHeat = "average_heat"
    }
}

struct MarketResearchStats: Codable {
    let sampleSize: Int
    let observationCount: Int
    let sourceCount: Int
    let crossListBooks: Int
    let crossListShare: Double
    let genres: [MarketGenreStat]
    let subgenres: [MarketGenreStat]
    let totalHeat: Int
    let top3HeatShare: Double
    let medianWordCount: Int
    let updatedToday: Int
    let titleSignals: [String: Int]

    enum CodingKeys: String, CodingKey {
        case genres, subgenres
        case sampleSize = "sample_size"
        case observationCount = "observation_count"
        case sourceCount = "source_count"
        case crossListBooks = "cross_list_books"
        case crossListShare = "cross_list_share"
        case totalHeat = "total_heat"
        case top3HeatShare = "top3_heat_share"
        case medianWordCount = "median_word_count"
        case updatedToday = "updated_today"
        case titleSignals = "title_signals"
    }

    init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: CodingKeys.self)
        sampleSize = c.decodeFlexibleIntIfPresent(forKey: .sampleSize) ?? 0
        observationCount = c.decodeFlexibleIntIfPresent(forKey: .observationCount) ?? sampleSize
        sourceCount = c.decodeFlexibleIntIfPresent(forKey: .sourceCount) ?? (sampleSize > 0 ? 1 : 0)
        crossListBooks = c.decodeFlexibleIntIfPresent(forKey: .crossListBooks) ?? 0
        crossListShare = c.decodeFlexibleDoubleIfPresent(forKey: .crossListShare) ?? 0
        genres = (try? c.decode([MarketGenreStat].self, forKey: .genres)) ?? []
        subgenres = (try? c.decode([MarketGenreStat].self, forKey: .subgenres)) ?? []
        totalHeat = c.decodeFlexibleIntIfPresent(forKey: .totalHeat) ?? 0
        top3HeatShare = c.decodeFlexibleDoubleIfPresent(forKey: .top3HeatShare) ?? 0
        medianWordCount = c.decodeFlexibleIntIfPresent(forKey: .medianWordCount) ?? 0
        updatedToday = c.decodeFlexibleIntIfPresent(forKey: .updatedToday) ?? 0
        titleSignals = (try? c.decode([String: Int].self, forKey: .titleSignals)) ?? [:]
    }
}

struct MarketBookAppearance: Codable, Identifiable {
    let sourceID: String
    let sourceLabel: String
    let channel: String
    let ranking: String
    let period: String
    let rank: Int
    let heat: Int

    var id: String { sourceID }

    enum CodingKeys: String, CodingKey {
        case channel, ranking, period, rank, heat
        case sourceID = "source_id"
        case sourceLabel = "source_label"
    }
}

struct MarketBookEntry: Codable, Identifiable {
    let rank: Int
    let bookID: String
    let title: String
    let author: String
    let category: String
    let subcategory: String
    let status: String
    let wordCountLabel: String
    let wordCount: Int
    let heatLabel: String
    let heat: Int
    let rankTag: String
    let updatedAt: String
    let url: String
    let bestRank: Int?
    let appearanceCount: Int?
    let appearances: [MarketBookAppearance]?

    var id: String { bookID.isEmpty ? "\(rank)-\(title)" : bookID }

    enum CodingKeys: String, CodingKey {
        case rank, title, author, category, subcategory, status, heat, url, appearances
        case bookID = "book_id"
        case wordCountLabel = "word_count_label"
        case wordCount = "word_count"
        case heatLabel = "heat_label"
        case rankTag = "rank_tag"
        case updatedAt = "updated_at"
        case bestRank = "best_rank"
        case appearanceCount = "appearance_count"
    }
}

struct MarketResearchSnapshot: Codable {
    let source: MarketResearchSource
    let sources: [MarketResearchSource]?
    let scope: String?
    let scopeLabel: String?
    let channel: String
    let channelLabel: String
    let ranking: String
    let rankingLabel: String
    let period: String
    let periodLabel: String
    let requestedLimit: Int
    let fetchedAt: String
    let entries: [MarketBookEntry]
    let stats: MarketResearchStats

    enum CodingKeys: String, CodingKey {
        case source, sources, scope, channel, ranking, period, entries, stats
        case scopeLabel = "scope_label"
        case channelLabel = "channel_label"
        case rankingLabel = "ranking_label"
        case periodLabel = "period_label"
        case requestedLimit = "requested_limit"
        case fetchedAt = "fetched_at"
    }
}

struct TopicCandidate: Codable, Identifiable {
    let id: String
    let title: String
    let alternateTitles: [String]
    let audienceChannel: String
    let primaryGenre: String
    let genreTags: [String]
    let toneTags: [String]
    let seed: String
    let coreHook: String
    let protagonist: String
    let contrast: String
    let mechanism: String
    let keyRelationships: [String]
    let openingPlan: [String]
    let differentiation: String
    let evidence: [String]
    let risks: [String]
    let confidence: String

    enum CodingKeys: String, CodingKey {
        case id, title, seed, protagonist, contrast, mechanism, differentiation, evidence, risks, confidence
        case alternateTitles = "alternate_titles"
        case audienceChannel = "audience_channel"
        case primaryGenre = "primary_genre"
        case genreTags = "genre_tags"
        case toneTags = "tone_tags"
        case coreHook = "core_hook"
        case keyRelationships = "key_relationships"
        case openingPlan = "opening_plan"
    }
}

struct TopicCandidateArchive: Codable {
    let candidates: [TopicCandidate]
}



struct TruthArchive: Codable {
    var facts: [TruthFact]
    var conflicts: [TruthConflict]
    var chapters: [String: TruthChapter]
    var version: Int
    var updatedAt: String

    static let empty = TruthArchive(facts: [], conflicts: [], chapters: [:], version: 2, updatedAt: "")

    init(facts: [TruthFact], conflicts: [TruthConflict], chapters: [String: TruthChapter], version: Int, updatedAt: String) {
        self.facts = facts
        self.conflicts = conflicts
        self.chapters = chapters
        self.version = version
        self.updatedAt = updatedAt
    }

    enum CodingKeys: String, CodingKey {
        case facts, conflicts, chapters, version
        case updatedAt = "updated_at"
    }

    init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: CodingKeys.self)
        facts = (try? c.decode([TruthFact].self, forKey: .facts)) ?? []
        conflicts = (try? c.decode([TruthConflict].self, forKey: .conflicts)) ?? []
        chapters = (try? c.decode([String: TruthChapter].self, forKey: .chapters)) ?? [:]
        version = (try? c.decode(Int.self, forKey: .version)) ?? 2
        updatedAt = c.decodeFlexibleStringIfPresent(forKey: .updatedAt) ?? ""
    }
}

struct TruthFact: Codable, Identifiable {
    var id: String
    var category: String
    var key: String
    var value: String
    var source: String
    var chapters: [Int]
    var status: String
    var evidence: String
    var createdAt: String
    var updatedAt: String

    enum CodingKeys: String, CodingKey {
        case id, category, key, value, source, chapters, status, evidence
        case createdAt = "created_at"
        case updatedAt = "updated_at"
    }

    init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: CodingKeys.self)
        id = c.decodeFlexibleStringIfPresent(forKey: .id) ?? UUID().uuidString
        category = c.decodeFlexibleStringIfPresent(forKey: .category) ?? "other"
        key = c.decodeFlexibleStringIfPresent(forKey: .key) ?? "未命名事实"
        value = c.decodeFlexibleStringIfPresent(forKey: .value) ?? ""
        source = c.decodeFlexibleStringIfPresent(forKey: .source) ?? ""
        chapters = c.decodeFlexibleIntArrayIfPresent(forKey: .chapters)
        status = c.decodeFlexibleStringIfPresent(forKey: .status) ?? "active"
        evidence = c.decodeFlexibleStringIfPresent(forKey: .evidence) ?? ""
        createdAt = c.decodeFlexibleStringIfPresent(forKey: .createdAt) ?? ""
        updatedAt = c.decodeFlexibleStringIfPresent(forKey: .updatedAt) ?? ""
    }
}

struct TruthConflict: Codable, Identifiable {
    var id: String
    var category: String
    var key: String
    var value: String
    var severity: String
    var source: String
    var chapters: [Int]
    var status: String
    var evidence: String
    var createdAt: String
    var updatedAt: String

    enum CodingKeys: String, CodingKey {
        case id, category, key, value, severity, source, chapters, status, evidence
        case createdAt = "created_at"
        case updatedAt = "updated_at"
    }

    init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: CodingKeys.self)
        id = c.decodeFlexibleStringIfPresent(forKey: .id) ?? UUID().uuidString
        category = c.decodeFlexibleStringIfPresent(forKey: .category) ?? "other"
        key = c.decodeFlexibleStringIfPresent(forKey: .key) ?? "未命名冲突"
        value = c.decodeFlexibleStringIfPresent(forKey: .value) ?? ""
        severity = c.decodeFlexibleStringIfPresent(forKey: .severity) ?? "P1"
        source = c.decodeFlexibleStringIfPresent(forKey: .source) ?? ""
        chapters = c.decodeFlexibleIntArrayIfPresent(forKey: .chapters)
        status = c.decodeFlexibleStringIfPresent(forKey: .status) ?? "open"
        evidence = c.decodeFlexibleStringIfPresent(forKey: .evidence) ?? ""
        createdAt = c.decodeFlexibleStringIfPresent(forKey: .createdAt) ?? ""
        updatedAt = c.decodeFlexibleStringIfPresent(forKey: .updatedAt) ?? ""
    }
}

struct TruthChapter: Codable {
    var title: String
    var pov: String
    var timeAnchor: String
    var location: String
    var exitState: String
    var source: String
    var updatedAt: String

    enum CodingKeys: String, CodingKey {
        case title, pov, location, source
        case timeAnchor = "time_anchor"
        case exitState = "exit_state"
        case updatedAt = "updated_at"
    }

    init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: CodingKeys.self)
        title = c.decodeFlexibleStringIfPresent(forKey: .title) ?? ""
        pov = c.decodeFlexibleStringIfPresent(forKey: .pov) ?? ""
        timeAnchor = c.decodeFlexibleStringIfPresent(forKey: .timeAnchor) ?? ""
        location = c.decodeFlexibleStringIfPresent(forKey: .location) ?? ""
        exitState = c.decodeFlexibleStringIfPresent(forKey: .exitState) ?? ""
        source = c.decodeFlexibleStringIfPresent(forKey: .source) ?? ""
        updatedAt = c.decodeFlexibleStringIfPresent(forKey: .updatedAt) ?? ""
    }
}

struct TruthStats: Codable {
    let facts: Int
    let conflicts: Int
    let unresolvedConflicts: Int
    let bySeverity: [String: Int]

    enum CodingKeys: String, CodingKey {
        case facts, conflicts
        case unresolvedConflicts = "unresolved_conflicts"
        case bySeverity = "by_severity"
    }

    init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: CodingKeys.self)
        facts = (try? c.decode(Int.self, forKey: .facts)) ?? 0
        conflicts = (try? c.decode(Int.self, forKey: .conflicts)) ?? 0
        unresolvedConflicts = (try? c.decode(Int.self, forKey: .unresolvedConflicts)) ?? 0
        bySeverity = (try? c.decode([String: Int].self, forKey: .bySeverity)) ?? [:]
    }
}

struct StoryStateArchive: Codable {
    var schemaVersion: Int
    var kind: String
    var entries: [StoryStateEntry]
    var updatedAt: String

    static let empty = StoryStateArchive(schemaVersion: 1, kind: "", entries: [], updatedAt: "")

    enum CodingKeys: String, CodingKey {
        case kind, entries
        case schemaVersion = "schema_version"
        case updatedAt = "updated_at"
    }

    init(schemaVersion: Int, kind: String, entries: [StoryStateEntry], updatedAt: String) {
        self.schemaVersion = schemaVersion
        self.kind = kind
        self.entries = entries
        self.updatedAt = updatedAt
    }

    init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: CodingKeys.self)
        schemaVersion = c.decodeFlexibleIntIfPresent(forKey: .schemaVersion) ?? 1
        kind = c.decodeFlexibleStringIfPresent(forKey: .kind) ?? ""
        entries = (try? c.decode([StoryStateEntry].self, forKey: .entries)) ?? []
        updatedAt = c.decodeFlexibleStringIfPresent(forKey: .updatedAt) ?? ""
    }
}

struct StoryStateEntry: Codable, Identifiable {
    var id: String
    var group: String
    var key: String
    var value: String
    var source: String
    var chapters: [Int]
    var origin: String
    var originID: String
    var status: String
    var createdAt: String
    var updatedAt: String

    enum CodingKeys: String, CodingKey {
        case id, group, key, value, source, chapters, origin, status
        case originID = "origin_id"
        case createdAt = "created_at"
        case updatedAt = "updated_at"
    }

    init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: CodingKeys.self)
        id = c.decodeFlexibleStringIfPresent(forKey: .id) ?? UUID().uuidString
        group = c.decodeFlexibleStringIfPresent(forKey: .group) ?? ""
        key = c.decodeFlexibleStringIfPresent(forKey: .key) ?? "未命名"
        value = c.decodeFlexibleStringIfPresent(forKey: .value) ?? ""
        source = c.decodeFlexibleStringIfPresent(forKey: .source) ?? ""
        chapters = c.decodeFlexibleIntArrayIfPresent(forKey: .chapters)
        origin = c.decodeFlexibleStringIfPresent(forKey: .origin) ?? ""
        originID = c.decodeFlexibleStringIfPresent(forKey: .originID) ?? ""
        status = c.decodeFlexibleStringIfPresent(forKey: .status) ?? ""
        createdAt = c.decodeFlexibleStringIfPresent(forKey: .createdAt) ?? ""
        updatedAt = c.decodeFlexibleStringIfPresent(forKey: .updatedAt) ?? ""
    }
}

struct StateStats: Codable {
    var worldEntries: Int
    var foreshadowingEntries: Int
    var foreshadowingByStatus: [String: Int]
    var truthFacts: Int
    var truthConflicts: Int

    static let empty = StateStats(worldEntries: 0, foreshadowingEntries: 0, foreshadowingByStatus: [:], truthFacts: 0, truthConflicts: 0)

    enum CodingKeys: String, CodingKey {
        case worldEntries = "world_entries"
        case foreshadowingEntries = "foreshadowing_entries"
        case foreshadowingByStatus = "foreshadowing_by_status"
        case truthFacts = "truth_facts"
        case truthConflicts = "truth_conflicts"
    }

    init(worldEntries: Int, foreshadowingEntries: Int, foreshadowingByStatus: [String: Int], truthFacts: Int, truthConflicts: Int) {
        self.worldEntries = worldEntries
        self.foreshadowingEntries = foreshadowingEntries
        self.foreshadowingByStatus = foreshadowingByStatus
        self.truthFacts = truthFacts
        self.truthConflicts = truthConflicts
    }

    init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: CodingKeys.self)
        worldEntries = c.decodeFlexibleIntIfPresent(forKey: .worldEntries) ?? 0
        foreshadowingEntries = c.decodeFlexibleIntIfPresent(forKey: .foreshadowingEntries) ?? 0
        foreshadowingByStatus = (try? c.decode([String: Int].self, forKey: .foreshadowingByStatus)) ?? [:]
        truthFacts = c.decodeFlexibleIntIfPresent(forKey: .truthFacts) ?? 0
        truthConflicts = c.decodeFlexibleIntIfPresent(forKey: .truthConflicts) ?? 0
    }
}

struct RunEvent: Decodable, Identifiable {
    var eventID: String
    var runID: String
    var tsStart: String
    var tsEnd: String
    var action: String
    var stage: String
    var chapter: String
    var role: String
    var provider: String
    var providerLabel: String
    var model: String
    var status: String
    var elapsed: Double
    var usage: Usage?
    var cost: Cost?
    var pricingUnknown: Bool
    var wordCount: Int?
    var wordRange: WordRange?
    var fallbackUsed: Bool
    var fallbackFrom: String
    var fallbackSummary: String
    var verdict: String
    var error: String

    var id: String { eventID }

    enum CodingKeys: String, CodingKey {
        case action, stage, chapter, role, provider, model, status, elapsed, usage, cost, verdict, error
        case eventID = "event_id"
        case runID = "run_id"
        case tsStart = "ts_start"
        case tsEnd = "ts_end"
        case providerLabel = "provider_label"
        case pricingUnknown = "pricing_unknown"
        case wordCount = "word_count"
        case wordRange = "word_range"
        case fallbackUsed = "fallback_used"
        case fallbackFrom = "fallback_from"
        case fallbackSummary = "fallback_summary"
    }

    init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: CodingKeys.self)
        eventID = c.decodeFlexibleStringIfPresent(forKey: .eventID) ?? UUID().uuidString
        runID = c.decodeFlexibleStringIfPresent(forKey: .runID) ?? ""
        tsStart = c.decodeFlexibleStringIfPresent(forKey: .tsStart) ?? ""
        tsEnd = c.decodeFlexibleStringIfPresent(forKey: .tsEnd) ?? ""
        action = c.decodeFlexibleStringIfPresent(forKey: .action) ?? ""
        stage = c.decodeFlexibleStringIfPresent(forKey: .stage) ?? ""
        chapter = c.decodeFlexibleStringIfPresent(forKey: .chapter) ?? ""
        role = c.decodeFlexibleStringIfPresent(forKey: .role) ?? ""
        provider = c.decodeFlexibleStringIfPresent(forKey: .provider) ?? ""
        providerLabel = c.decodeFlexibleStringIfPresent(forKey: .providerLabel) ?? ""
        model = c.decodeFlexibleStringIfPresent(forKey: .model) ?? ""
        status = c.decodeFlexibleStringIfPresent(forKey: .status) ?? ""
        elapsed = c.decodeFlexibleDoubleIfPresent(forKey: .elapsed) ?? 0
        usage = try? c.decode(Usage.self, forKey: .usage)
        cost = try? c.decode(Cost.self, forKey: .cost)
        pricingUnknown = (try? c.decode(Bool.self, forKey: .pricingUnknown)) ?? false
        wordCount = c.decodeFlexibleIntIfPresent(forKey: .wordCount)
        wordRange = try? c.decode(WordRange.self, forKey: .wordRange)
        fallbackUsed = (try? c.decode(Bool.self, forKey: .fallbackUsed)) ?? false
        fallbackFrom = c.decodeFlexibleStringIfPresent(forKey: .fallbackFrom) ?? ""
        fallbackSummary = c.decodeFlexibleStringIfPresent(forKey: .fallbackSummary) ?? ""
        verdict = c.decodeFlexibleStringIfPresent(forKey: .verdict) ?? ""
        error = c.decodeFlexibleStringIfPresent(forKey: .error) ?? ""
    }
}

struct FinalRepairTask: Codable, Identifiable {
    let id: String
    let chapter: Int
    let title: String
    let severity: String
    let source: String
    let summary: String
    let detail: String
    let evidence: String
    let status: String
    let createdAt: String

    enum CodingKeys: String, CodingKey {
        case id, chapter, title, severity, source, summary, detail, evidence, status
        case createdAt = "created_at"
    }

    init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: CodingKeys.self)
        id = c.decodeFlexibleStringIfPresent(forKey: .id) ?? UUID().uuidString
        chapter = c.decodeFlexibleIntIfPresent(forKey: .chapter) ?? 0
        title = c.decodeFlexibleStringIfPresent(forKey: .title) ?? ""
        severity = c.decodeFlexibleStringIfPresent(forKey: .severity) ?? "P1"
        source = c.decodeFlexibleStringIfPresent(forKey: .source) ?? ""
        summary = c.decodeFlexibleStringIfPresent(forKey: .summary) ?? ""
        detail = c.decodeFlexibleStringIfPresent(forKey: .detail) ?? ""
        evidence = c.decodeFlexibleStringIfPresent(forKey: .evidence) ?? ""
        status = c.decodeFlexibleStringIfPresent(forKey: .status) ?? "open"
        createdAt = c.decodeFlexibleStringIfPresent(forKey: .createdAt) ?? ""
    }
}

/// gen_bible 等生成动作的统一返回体。
struct EngineResult: Codable {
    let ok: Bool
    let text: String?
    let model: String?
    let stage: String?
    let usage: Usage?
    let cost: Cost?
    let elapsed: Double?
    let error: String?
    let msg: String?
    let provider: String?
    let verdict: String?
    let selfAuditVerdict: String?
    let selfAuditReport: String?
    let truth: TruthArchive?
    let truthStats: TruthStats?
    let world: StoryStateArchive?
    let foreshadowing: StoryStateArchive?
    let stateStats: StateStats?
    let probeResults: [ProviderProbeResult]?
    let finalRepairTasks: [FinalRepairTask]?
    let checkerReport: CheckerReport?
    let marketResearch: MarketResearchSnapshot?
    let topicCandidates: [TopicCandidate]?
    let partial: Bool?
    let progress: Double?
    let completedChapters: Int?
    let totalChapters: Int?
    let remainingChapters: Int?

    enum CodingKeys: String, CodingKey {
        case ok, text, model, stage, usage, cost, elapsed, error, msg, provider, verdict, truth, world, foreshadowing
        case partial, progress
        case selfAuditVerdict = "self_audit_verdict"
        case selfAuditReport = "self_audit_report"
        case truthStats = "truth_stats"
        case stateStats = "state_stats"
        case probeResults = "probe_results"
        case finalRepairTasks = "final_repair_tasks"
        case checkerReport = "checker_report"
        case marketResearch = "market_research"
        case topicCandidates = "topic_candidates"
        case completedChapters = "completed_chapters"
        case totalChapters = "total_chapters"
        case remainingChapters = "remaining_chapters"
    }
}

struct CheckerReport: Codable {
    let action: String?
    let chapter: Int?
    let generatedAt: String?
    let summary: CheckerSummary?

    enum CodingKeys: String, CodingKey {
        case action, chapter, summary
        case generatedAt = "generated_at"
    }
}

struct CheckerSummary: Codable {
    let total: Int?
    let ok: Int?
    let p0: Int?
    let p1: Int?
    let p2: Int?
    let blocking: Int?
}

/// 一个小说项目（M1 只存内存 + 正文落盘；M2 起补真相档案/角色卡 SQLite）。
struct NovelProject: Identifiable {
    let id: String          // 目录名（slug）
    var title: String
    var seed: String
    var dir: String         // 绝对路径
}

private extension KeyedDecodingContainer {
    func decodeFlexibleStringIfPresent(forKey key: Key) -> String? {
        if let value = try? decodeIfPresent(String.self, forKey: key) {
            return value
        }
        if let value = try? decodeIfPresent(Int.self, forKey: key) {
            return String(value)
        }
        if let value = try? decodeIfPresent(Double.self, forKey: key) {
            return String(value)
        }
        if let value = try? decodeIfPresent(Bool.self, forKey: key) {
            return value ? "true" : "false"
        }
        return nil
    }

    func decodeFlexibleIntArrayIfPresent(forKey key: Key) -> [Int] {
        if let values = try? decodeIfPresent([Int].self, forKey: key) {
            return values
        }
        if let values = try? decodeIfPresent([String].self, forKey: key) {
            return values.compactMap { Int($0.trimmingCharacters(in: .whitespacesAndNewlines)) }
        }
        if let value = try? decodeIfPresent(Int.self, forKey: key) {
            return [value]
        }
        if let value = try? decodeIfPresent(String.self, forKey: key),
           let intValue = Int(value.trimmingCharacters(in: .whitespacesAndNewlines)) {
            return [intValue]
        }
        return []
    }

    func decodeFlexibleDoubleIfPresent(forKey key: Key) -> Double? {
        if let value = try? decodeIfPresent(Double.self, forKey: key) {
            return value
        }
        if let value = try? decodeIfPresent(Int.self, forKey: key) {
            return Double(value)
        }
        if let value = try? decodeIfPresent(String.self, forKey: key) {
            return Double(value.trimmingCharacters(in: .whitespacesAndNewlines))
        }
        return nil
    }

    func decodeFlexibleIntIfPresent(forKey key: Key) -> Int? {
        if let value = try? decodeIfPresent(Int.self, forKey: key) {
            return value
        }
        if let value = try? decodeIfPresent(Double.self, forKey: key) {
            return Int(value)
        }
        if let value = try? decodeIfPresent(String.self, forKey: key) {
            return Int(value.trimmingCharacters(in: .whitespacesAndNewlines))
        }
        return nil
    }
}
