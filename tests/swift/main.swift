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

do {
    try testNormalizationIsDeterministic()
    try testRevisionChangesOnlyWithContent()
    try testProjectSpecRoundTrip()
    try testChapterQueueParsing()
    print("OK: Swift model smoke tests (4 passed)")
} catch {
    fputs("ERROR: Swift model smoke test failed: \(error)\n", stderr)
    exit(1)
}
