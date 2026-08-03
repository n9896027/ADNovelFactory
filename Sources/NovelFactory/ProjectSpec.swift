import CryptoKit
import Foundation

enum AudienceChannel: String, Codable, CaseIterable, Identifiable {
    case male
    case female
    case general
    case experimental

    var id: String { rawValue }

    var label: String {
        switch self {
        case .male: return "男频"
        case .female: return "女频"
        case .general: return "通用"
        case .experimental: return "实验"
        }
    }
}

enum ChapterCountMode: String, Codable, CaseIterable, Identifiable {
    case auto
    case locked

    var id: String { rawValue }

    var label: String {
        switch self {
        case .auto: return "自动"
        case .locked: return "锁定"
        }
    }
}

enum ProjectSpecMode: String, Codable, CaseIterable, Identifiable {
    case production
    case regression

    var id: String { rawValue }

    var label: String {
        switch self {
        case .production: return "生产"
        case .regression: return "回归"
        }
    }
}

struct WordRange: Codable, Equatable {
    var min: Int
    var max: Int

    var normalized: WordRange {
        let low = Swift.max(500, min)
        let high = Swift.max(low, max)
        return WordRange(min: low, max: high)
    }

    var average: Int {
        (min + max) / 2
    }
}

struct ChapterCountSpec: Codable, Equatable {
    var mode: ChapterCountMode
    var value: Int

    enum CodingKeys: String, CodingKey {
        case mode
        case value
    }

    init(mode: ChapterCountMode, value: Int) {
        self.mode = mode
        self.value = value
    }

    init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: CodingKeys.self)
        mode = (try? c.decode(ChapterCountMode.self, forKey: .mode)) ?? .locked
        value = (try? c.decode(Int.self, forKey: .value)) ?? 14
    }

    func encode(to encoder: Encoder) throws {
        var c = encoder.container(keyedBy: CodingKeys.self)
        try c.encode(mode, forKey: .mode)
        try c.encode(value, forKey: .value)
    }
}

struct GenreOption: Identifiable, Equatable {
    let id: String
    let label: String
    let group: String
}

struct ProjectSpec: Codable, Equatable {
    var schemaVersion: Int
    var specRevision: Int
    var specFingerprint: String
    var mode: ProjectSpecMode
    var title: String
    var seed: String
    var audienceChannel: AudienceChannel
    var primaryGenre: String
    var genreTags: [String]
    var toneTags: [String]
    var targetTotalWords: Int
    var l4Words: WordRange
    var chapterCount: ChapterCountSpec
    var l3Words: WordRange
    var pacingModel: String
    var sourceTaxonomyVersion: String

    enum CodingKeys: String, CodingKey {
        case schemaVersion = "schema_version"
        case specRevision = "spec_revision"
        case specFingerprint = "spec_fingerprint"
        case mode
        case title
        case seed
        case audienceChannel = "audience_channel"
        case primaryGenre = "primary_genre"
        case genreTags = "genre_tags"
        case toneTags = "tone_tags"
        case targetTotalWords = "target_total_words"
        case l4Words = "l4_words"
        case chapterCount = "chapter_count"
        case l3Words = "l3_words"
        case pacingModel = "pacing_model"
        case sourceTaxonomyVersion = "source_taxonomy_version"
    }

    static func defaultSpec(title: String = "", seed: String = "") -> ProjectSpec {
        ProjectSpec(
            schemaVersion: 1,
            specRevision: 1,
            specFingerprint: "",
            mode: .production,
            title: title,
            seed: seed,
            audienceChannel: .male,
            primaryGenre: "xuanhuan",
            genreTags: ["eastern_xuanhuan", "rebirth"],
            toneTags: ["爽文", "热血"],
            targetTotalWords: 120_000,
            l4Words: WordRange(min: 8_000, max: 10_000),
            chapterCount: ChapterCountSpec(mode: .auto, value: 14),
            l3Words: WordRange(min: 2_000, max: 3_000),
            pacingModel: "standard",
            sourceTaxonomyVersion: NovelTaxonomy.version
        ).normalized(existing: nil)
    }

    func normalized(existing: ProjectSpec?) -> ProjectSpec {
        var next = self
        next.schemaVersion = 1
        next.mode = mode
        next.title = title.trimmingCharacters(in: .whitespacesAndNewlines)
        next.seed = seed.trimmingCharacters(in: .whitespacesAndNewlines)
        next.genreTags = Array(Set(genreTags)).sorted()
        if !next.genreTags.contains(next.primaryGenre) {
            next.genreTags.insert(next.primaryGenre, at: 0)
        }
        next.toneTags = Array(Set(toneTags.map { $0.trimmingCharacters(in: .whitespacesAndNewlines) }
            .filter { !$0.isEmpty })).sorted()
        let isRegression = next.mode == .regression
        next.targetTotalWords = Self.clamp(
            targetTotalWords,
            min: isRegression ? 3_000 : 30_000,
            max: isRegression ? 15_000 : 5_000_000
        )
        next.l4Words = WordRange(
            min: Self.roundToHundreds(Self.clamp(l4Words.min, min: isRegression ? 800 : 1_500, max: isRegression ? 5_000 : 50_000)),
            max: Self.roundToHundreds(Self.clamp(l4Words.max, min: isRegression ? 1_000 : 1_500, max: isRegression ? 6_000 : 60_000))
        ).normalized
        if next.l4Words.max - next.l4Words.min < 500 {
            next.l4Words.max = next.l4Words.min + 500
        }

        let autoCount = Self.derivedChapterCount(totalWords: next.targetTotalWords, l4Words: next.l4Words, mode: next.mode)
        switch next.chapterCount.mode {
        case .auto:
            next.chapterCount.value = autoCount
        case .locked:
            next.chapterCount.value = Self.clamp(next.chapterCount.value, min: isRegression ? 3 : 1, max: isRegression ? 10 : 800)
        }

        next.l3Words = Self.derivedL3Range(l4Words: next.l4Words, mode: next.mode)
        next.pacingModel = next.pacingModel.isEmpty ? "standard" : next.pacingModel
        next.sourceTaxonomyVersion = NovelTaxonomy.version
        let newFingerprint = next.contentFingerprint
        let oldFingerprint = existing?.contentFingerprint
        next.specRevision = (existing == nil || oldFingerprint == newFingerprint)
            ? (existing?.specRevision ?? Swift.max(1, next.specRevision))
            : Swift.max(1, (existing?.specRevision ?? 1) + 1)
        next.specFingerprint = newFingerprint
        return next
    }

    var resolvedChapterCount: Int {
        chapterCount.value
    }

    var chapterFormulaSummary: String {
        "\(Self.formatWords(targetTotalWords)) / L4 \(Self.formatWords(l4Words.average)) ≈ \(resolvedChapterCount) 章"
    }

    var l3Summary: String {
        "\(Self.formatWords(l3Words.min))-\(Self.formatWords(l3Words.max))"
    }

    var l4Summary: String {
        "\(Self.formatWords(l4Words.min))-\(Self.formatWords(l4Words.max))"
    }

    var primaryGenreLabel: String {
        NovelTaxonomy.label(for: primaryGenre)
    }

    var tagLabels: [String] {
        genreTags.map { NovelTaxonomy.label(for: $0) }
    }

    var contentFingerprint: String {
        let body = [
            "schema=\(schemaVersion)",
            "mode=\(mode.rawValue)",
            "title=\(title.trimmingCharacters(in: .whitespacesAndNewlines))",
            "seed=\(seed.trimmingCharacters(in: .whitespacesAndNewlines))",
            "audience=\(audienceChannel.rawValue)",
            "primary=\(primaryGenre)",
            "genres=\(genreTags.sorted().joined(separator: ","))",
            "tones=\(toneTags.sorted().joined(separator: ","))",
            "total=\(targetTotalWords)",
            "l4=\(l4Words.min)-\(l4Words.max)",
            "chapter=\(chapterCount.mode.rawValue)-\(chapterCount.value)",
            "l3=\(l3Words.min)-\(l3Words.max)",
            "pacing=\(pacingModel)",
            "taxonomy=\(NovelTaxonomy.version)"
        ].joined(separator: "\n")
        let digest = SHA256.hash(data: Data(body.utf8))
        return digest.map { String(format: "%02x", $0) }.joined()
    }

    static func derivedChapterCount(totalWords: Int, l4Words: WordRange, mode: ProjectSpecMode = .production) -> Int {
        let average = Swift.max(1, l4Words.normalized.average)
        return clamp(
            Int(ceil(Double(totalWords) / Double(average))),
            min: mode == .regression ? 3 : 1,
            max: mode == .regression ? 10 : 800
        )
    }

    static func derivedL3Range(l4Words: WordRange, mode: ProjectSpecMode = .production) -> WordRange {
        let avg = Double(l4Words.normalized.average)
        let center = clamp(
            Int((avg * 0.28).rounded()),
            min: mode == .regression ? 500 : 1_200,
            max: mode == .regression ? 1_500 : 3_500
        )
        return WordRange(
            min: roundToHundreds(Int(Double(center) * 0.8)),
            max: roundToHundreds(Int(Double(center) * 1.2))
        ).normalized
    }

    static func formatWords(_ value: Int) -> String {
        if value >= 10_000 {
            let wan = Double(value) / 10_000.0
            return wan.truncatingRemainder(dividingBy: 1) == 0
                ? "\(Int(wan))万"
                : String(format: "%.1f万", wan)
        }
        return "\(value)"
    }

    static func clamp(_ value: Int, min: Int, max: Int) -> Int {
        Swift.min(Swift.max(value, min), max)
    }

    static func roundToHundreds(_ value: Int) -> Int {
        Int((Double(value) / 100.0).rounded()) * 100
    }
}

extension ProjectSpec {
    init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: CodingKeys.self)
        schemaVersion = (try? c.decode(Int.self, forKey: .schemaVersion)) ?? 1
        specRevision = (try? c.decode(Int.self, forKey: .specRevision)) ?? 1
        specFingerprint = (try? c.decode(String.self, forKey: .specFingerprint)) ?? ""
        title = (try? c.decode(String.self, forKey: .title)) ?? ""
        seed = (try? c.decode(String.self, forKey: .seed)) ?? ""
        audienceChannel = (try? c.decode(AudienceChannel.self, forKey: .audienceChannel)) ?? .male
        primaryGenre = (try? c.decode(String.self, forKey: .primaryGenre)) ?? "xuanhuan"
        genreTags = (try? c.decode([String].self, forKey: .genreTags)) ?? ["xuanhuan"]
        toneTags = (try? c.decode([String].self, forKey: .toneTags)) ?? []
        targetTotalWords = (try? c.decode(Int.self, forKey: .targetTotalWords)) ?? 120_000
        l4Words = (try? c.decode(WordRange.self, forKey: .l4Words)) ?? WordRange(min: 8_000, max: 10_000)
        chapterCount = (try? c.decode(ChapterCountSpec.self, forKey: .chapterCount)) ?? ChapterCountSpec(mode: .auto, value: 14)
        if let decodedMode = try? c.decode(ProjectSpecMode.self, forKey: .mode) {
            mode = decodedMode
        } else if targetTotalWords < 30_000 || chapterCount.value <= 10 && l4Words.max <= 6_000 {
            mode = .regression
        } else {
            mode = .production
        }
        l3Words = (try? c.decode(WordRange.self, forKey: .l3Words)) ?? WordRange(min: 2_000, max: 3_000)
        pacingModel = (try? c.decode(String.self, forKey: .pacingModel)) ?? "standard"
        sourceTaxonomyVersion = (try? c.decode(String.self, forKey: .sourceTaxonomyVersion)) ?? NovelTaxonomy.version
    }
}

enum NovelTaxonomy {
    static let version = "2026-06-v1"

    static let primaryGenres: [GenreOption] = [
        GenreOption(id: "xuanhuan", label: "玄幻", group: "男频主类"),
        GenreOption(id: "xianxia", label: "仙侠", group: "男频主类"),
        GenreOption(id: "dushi", label: "都市", group: "男频主类"),
        GenreOption(id: "lishi", label: "历史", group: "男频主类"),
        GenreOption(id: "kehuan", label: "科幻", group: "男频主类"),
        GenreOption(id: "youxi", label: "游戏", group: "男频主类"),
        GenreOption(id: "qihuan", label: "奇幻", group: "男频主类"),
        GenreOption(id: "wuxia", label: "武侠", group: "男频主类"),
        GenreOption(id: "xuanyi", label: "悬疑", group: "通用主类"),
        GenreOption(id: "guyan", label: "古代言情", group: "女频主类"),
        GenreOption(id: "xianyan", label: "现代言情", group: "女频主类"),
        GenreOption(id: "xuanhuan_yanqing", label: "玄幻言情", group: "女频主类"),
        GenreOption(id: "xianxia_qiyuan", label: "仙侠奇缘", group: "女频主类"),
        GenreOption(id: "qingchun", label: "浪漫青春", group: "女频主类"),
        GenreOption(id: "danmei", label: "纯爱", group: "关系向")
    ]

    static let genreTags: [GenreOption] = [
        GenreOption(id: "eastern_xuanhuan", label: "东方玄幻", group: "世界观"),
        GenreOption(id: "eastern_xianxia", label: "东方仙侠", group: "世界观"),
        GenreOption(id: "cultivation", label: "修真升级", group: "世界观"),
        GenreOption(id: "rebirth", label: "重生", group: "开局机制"),
        GenreOption(id: "transmigration", label: "穿越", group: "开局机制"),
        GenreOption(id: "system", label: "系统", group: "金手指"),
        GenreOption(id: "apocalypse", label: "末世", group: "世界观"),
        GenreOption(id: "infinite_flow", label: "无限流", group: "结构"),
        GenreOption(id: "mystery_case", label: "悬疑探案", group: "结构"),
        GenreOption(id: "court_intrigue", label: "宫廷权谋", group: "结构"),
        GenreOption(id: "business", label: "商战经营", group: "结构"),
        GenreOption(id: "farming", label: "种田", group: "节奏"),
        GenreOption(id: "sweet_romance", label: "甜宠", group: "关系"),
        GenreOption(id: "strong_female", label: "大女主", group: "关系"),
        GenreOption(id: "no_cp", label: "无CP", group: "关系"),
        GenreOption(id: "double_male", label: "双男主", group: "关系"),
        GenreOption(id: "double_female", label: "双女主", group: "关系"),
        GenreOption(id: "revenge", label: "复仇", group: "驱动"),
        GenreOption(id: "counterattack", label: "逆袭", group: "驱动"),
        GenreOption(id: "slice_of_life", label: "日常", group: "节奏")
    ]

    static let toneTags = ["爽文", "热血", "轻松", "群像", "悬疑", "甜宠", "虐恋", "暗黑", "治愈", "权谋"]

    static func label(for id: String) -> String {
        if let option = (primaryGenres + genreTags).first(where: { $0.id == id }) {
            return option.label
        }
        return id
    }
}

enum ProjectSpecStore {
    static let filename = "project_spec.json"

    static func path(projectDir: String) -> String {
        projectDir + "/" + filename
    }

    static func load(projectDir: String, fallbackTitle: String, fallbackSeed: String) -> ProjectSpec {
        if let data = FileManager.default.contents(atPath: path(projectDir: projectDir)),
           let spec = try? JSONDecoder().decode(ProjectSpec.self, from: data) {
            return spec.specFingerprint.isEmpty ? spec.normalized(existing: spec) : spec
        }
        return ProjectSpec.defaultSpec(title: fallbackTitle, seed: fallbackSeed)
    }

    static func save(_ spec: ProjectSpec, projectDir: String, existing: ProjectSpec?) throws -> ProjectSpec {
        try FileManager.default.createDirectory(atPath: projectDir, withIntermediateDirectories: true)
        let normalized = spec.normalized(existing: existing)
        let encoder = JSONEncoder()
        encoder.outputFormatting = [.prettyPrinted, .sortedKeys]
        let data = try encoder.encode(normalized)
        try data.write(to: URL(fileURLWithPath: path(projectDir: projectDir)), options: .atomic)
        return normalized
    }
}
