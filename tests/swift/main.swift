import Foundation

enum SmokeTestError: Error, CustomStringConvertible {
    case failed(String)

    var description: String {
        switch self {
        case .failed(let message): return message
        }
    }
}

func expect(_ condition: @autoclosure () -> Bool, _ message: String) throws {
    if !condition() {
        throw SmokeTestError.failed(message)
    }
}

func testNormalizationIsDeterministic() throws {
    var first = ProjectSpec.defaultSpec(title: "  示例  ", seed: "  一句话种子  ")
    first.genreTags = ["rebirth", "xuanhuan", "rebirth"]
    first.toneTags = ["热血", "爽文", "热血"]

    var second = first
    second.genreTags = ["xuanhuan", "rebirth"]
    second.toneTags = ["爽文", "热血"]

    let normalizedFirst = first.normalized(existing: nil)
    let normalizedSecond = second.normalized(existing: nil)
    try expect(normalizedFirst.title == "示例", "title normalization failed")
    try expect(normalizedFirst.seed == "一句话种子", "seed normalization failed")
    try expect(normalizedFirst.specFingerprint == normalizedSecond.specFingerprint, "fingerprint is not deterministic")
    try expect(normalizedFirst.genreTags == normalizedSecond.genreTags, "genre order is not deterministic")
    try expect(normalizedFirst.toneTags == normalizedSecond.toneTags, "tone order is not deterministic")
}

func testRevisionChangesOnlyWithContent() throws {
    let original = ProjectSpec.defaultSpec(title: "示例", seed: "种子")
    let unchanged = original.normalized(existing: original)
    try expect(unchanged.specRevision == original.specRevision, "unchanged specification incremented revision")

    var edited = original
    edited.seed = "新的种子"
    let revised = edited.normalized(existing: original)
    try expect(revised.specRevision == original.specRevision + 1, "edited specification did not increment revision")
    try expect(revised.specFingerprint != original.specFingerprint, "edited specification retained old fingerprint")
}

func testProjectSpecRoundTrip() throws {
    let projectDir = FileManager.default.temporaryDirectory
        .appendingPathComponent("adnovelfactory-spec-\(UUID().uuidString)")
    defer { try? FileManager.default.removeItem(at: projectDir) }

    let expected = ProjectSpec.defaultSpec(title: "回归项目", seed: "安全的测试种子")
    let saved = try ProjectSpecStore.save(expected, projectDir: projectDir.path, existing: nil)
    let loaded = ProjectSpecStore.load(projectDir: projectDir.path, fallbackTitle: "", fallbackSeed: "")
    try expect(loaded == saved, "project specification round trip changed data")
    try expect(!loaded.specFingerprint.isEmpty, "project specification fingerprint is empty")
}

func testChapterQueueParsing() throws {
    let projectDir = FileManager.default.temporaryDirectory
        .appendingPathComponent("adnovelfactory-queue-\(UUID().uuidString)")
    defer { try? FileManager.default.removeItem(at: projectDir) }
    try FileManager.default.createDirectory(at: projectDir, withIntermediateDirectories: true)

    var spec = ProjectSpec.defaultSpec(title: "三章示例", seed: "测试")
    spec.mode = .regression
    spec.chapterCount = ChapterCountSpec(mode: .locked, value: 3)
    spec = spec.normalized(existing: nil)
    let outline = """
    | 章次 | 视角 | 章名 | 任务 | 情绪 |
    | --- | --- | --- | --- | --- |
    | 1 | 甲 | 开端 | 建立目标 | 惊 |
    | 2 | 乙 | 转折 | 暴露代价 | 紧 |
    | 3 | 甲 | 收束 | 完成选择 | 释 |

    """

    let chapters = ChapterQueue.shared.initFromOutline(
        projectDir: projectDir.path,
        outlineText: outline,
        spec: spec
    )
    try expect(chapters.map(\.id) == [1, 2, 3], "chapter IDs were parsed incorrectly")
    try expect(chapters.map(\.title) == ["开端", "转折", "收束"], "chapter titles were parsed incorrectly")
    let reloaded = ChapterQueue.shared.load(projectDir: projectDir.path)
    try expect(reloaded.map(\.id) == chapters.map(\.id), "chapter queue IDs did not round trip")
    try expect(reloaded.map(\.status.rawValue) == chapters.map(\.status.rawValue), "chapter queue status did not round trip")
}

func testMarketResearchSnapshotCompatibility() throws {
    let matrixJSON = """
    {
      "source": {"id":"qimao_public_rankings","label":"七猫中文网公开榜单","url":"https://www.qimao.com/paihang/"},
      "sources": [{"id":"boy:new:date","label":"男频 / 新书榜 / 日榜","url":"https://www.qimao.com/paihang/boy/new/date/","entry_count":20}],
      "scope":"channel","scope_label":"频道全榜","channel":"boy","channel_label":"男频",
      "ranking":"all","ranking_label":"5 类榜单","period":"all","period_label":"日榜 + 月榜（可用项）",
      "requested_limit":20,"fetched_at":"2026-08-07T00:00:00Z",
      "entries":[{
        "rank":1,"best_rank":1,"appearance_count":2,"book_id":"1","title":"测试书名","author":"",
        "category":"悬疑","subcategory":"推理悬疑","status":"连载中","word_count_label":"20万字",
        "word_count":200000,"heat_label":"10万","heat":100000,"rank_tag":"","updated_at":"2026-08-07 01:00:00",
        "url":"https://www.qimao.com/shuku/1/","appearances":[{"source_id":"boy:new:date","source_label":"男频 / 新书榜 / 日榜","channel":"boy","ranking":"new","period":"date","rank":1,"heat":100000}]
      }],
      "stats":{"sample_size":1,"observation_count":2,"source_count":1,"cross_list_books":1,"cross_list_share":1.0,
        "genres":[],"subgenres":[],"total_heat":100000,"top3_heat_share":1.0,"median_word_count":200000,
        "updated_today":1,"title_signals":{}}
    }
    """
    let matrix = try JSONDecoder().decode(MarketResearchSnapshot.self, from: Data(matrixJSON.utf8))
    try expect(matrix.scope == "channel", "matrix scope did not decode")
    try expect(matrix.stats.observationCount == 2 && matrix.stats.crossListBooks == 1, "matrix statistics did not decode")
    try expect(matrix.entries.first?.appearanceCount == 2, "matrix appearances did not decode")

    let legacyJSON = """
    {
      "source":{"id":"qimao_public_rankings","label":"七猫中文网公开榜单","url":"https://www.qimao.com/paihang/boy/new/date/"},
      "channel":"boy","channel_label":"男频","ranking":"new","ranking_label":"新书榜","period":"date","period_label":"日榜",
      "requested_limit":20,"fetched_at":"2026-08-07T00:00:00Z",
      "entries":[{"rank":1,"book_id":"1","title":"旧快照","author":"","category":"悬疑","subcategory":"","status":"连载中","word_count_label":"10万字","word_count":100000,"heat_label":"1万","heat":10000,"rank_tag":"","updated_at":"","url":"https://www.qimao.com/shuku/1/"}],
      "stats":{"sample_size":1,"genres":[],"subgenres":[],"total_heat":10000,"top3_heat_share":1.0,"median_word_count":100000,"updated_today":0,"title_signals":{}}
    }
    """
    let legacy = try JSONDecoder().decode(MarketResearchSnapshot.self, from: Data(legacyJSON.utf8))
    try expect(legacy.scope == nil, "legacy snapshot unexpectedly gained a scope")
    try expect(legacy.stats.observationCount == 1 && legacy.stats.sourceCount == 1, "legacy statistics defaults are incompatible")
}

do {
    try testNormalizationIsDeterministic()
    try testRevisionChangesOnlyWithContent()
    try testProjectSpecRoundTrip()
    try testChapterQueueParsing()
    try testMarketResearchSnapshotCompatibility()
    print("OK: Swift model smoke tests (5 passed)")
} catch {
    fputs("ERROR: Swift model smoke test failed: \(error)\n", stderr)
    exit(1)
}
