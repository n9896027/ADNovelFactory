import Foundation

// MARK: - 章节队列（M3）—— 横走量产的任务队列

/// 章节状态
enum ChapterStatus: String, Codable {
    case pending = "待写"
    case draftDone = "L3草稿"
    case expandDone = "L4扩容"
    case needsFix = "待返工"
    case reviewed = "已审查"
    case fixed = "已返工"
    case polished = "L6成品"
}

/// 一个章节的元数据（轻量级，不含正文）
struct ChapterEntry: Identifiable, Codable {
    let id: Int                  // 章次（1-based）
    var title: String
    var pov: String              // 视角人物
    var task: String             // 核心任务（一句话）
    var emotion: String          // 情绪色彩（爽/泪/惊/平/混）
    var status: ChapterStatus
    var l3Path: String?          // L3 草稿文件名（相对项目目录）
    var l4Path: String?          // L4 扩容文件名
    var l5ReportPath: String?    // L5 质检报告文件名
    var l5Path: String?          // L5 定稿/返工稿文件名
    var l6Path: String?          // L6 润色成品文件名
    var specFingerprint: String? // 初始化队列时绑定的 S0 规格指纹
    var targetL3Min: Int?
    var targetL3Max: Int?
    var targetL4Min: Int?
    var targetL4Max: Int?
}

/// 章节队列管理器
class ChapterQueue {
    static let shared = ChapterQueue()

    func queuePath(projectDir: String) -> String {
        projectDir + "/chapters.json"
    }

    func load(projectDir: String) -> [ChapterEntry] {
        let path = queuePath(projectDir: projectDir)
        guard let data = FileManager.default.contents(atPath: path),
              let entries = try? JSONDecoder().decode([ChapterEntry].self, from: data) else {
            return []
        }
        return entries
    }

    func save(projectDir: String, chapters: [ChapterEntry]) {
        let path = queuePath(projectDir: projectDir)
        guard let data = try? JSONEncoder().encode(chapters) else { return }
        try? data.write(to: URL(fileURLWithPath: path))
    }

    func update(projectDir: String, id: Int, status: ChapterStatus,
                l3Path: String? = nil, l4Path: String? = nil,
                l5ReportPath: String? = nil, l5Path: String? = nil, l6Path: String? = nil) {
        var chapters = load(projectDir: projectDir)
        if let idx = chapters.firstIndex(where: { $0.id == id }) {
            chapters[idx].status = status
            if let p = l3Path { chapters[idx].l3Path = p }
            if let p = l4Path { chapters[idx].l4Path = p }
            if let p = l5ReportPath { chapters[idx].l5ReportPath = p }
            if let p = l5Path { chapters[idx].l5Path = p }
            if let p = l6Path { chapters[idx].l6Path = p }
            save(projectDir: projectDir, chapters: chapters)
        }
    }

    /// 从大纲 markdown 解析章节地图，初始化队列（只在队列不存在时调用）
    func initFromOutline(projectDir: String, outlineText: String, spec: ProjectSpec? = nil) -> [ChapterEntry] {
        // 找形如「| 1 | 主角 | 章名 | 任务 | 情绪 |」的表格行
        var chapters: [ChapterEntry] = []
        let lines = outlineText.split(separator: "\n")
        var inTable = false
        for line in lines {
            let trimmed = line.trimmingCharacters(in: .whitespaces)
            if trimmed.contains("章次") && trimmed.contains("视角") && trimmed.starts(with: "|") {
                inTable = true
                continue
            }
            if trimmed.starts(with: "|") && trimmed.contains("---") {
                continue  // 跳过分隔行
            }
            if inTable && trimmed.starts(with: "|") {
                let parts = trimmed.split(separator: "|").map { $0.trimmingCharacters(in: .whitespaces) }
                // 至少要有：| 章次 | 视角 | 章名 | 任务 | 情绪 |  → 6 个元素（含首尾空）
                if parts.count >= 5, let chNum = Self.chapterNumber(from: String(parts[0])) {
                    let ch = ChapterEntry(
                        id: chNum,
                        title: parts.count > 2 ? String(parts[2]) : "",
                        pov: parts.count > 1 ? String(parts[1]) : "",
                        task: parts.count > 3 ? String(parts[3]) : "",
                        emotion: parts.count > 4 ? String(parts[4]) : "",
                        status: .pending,
                        l3Path: nil,
                        l4Path: nil,
                        l5ReportPath: nil,
                        l5Path: nil,
                        l6Path: nil,
                        specFingerprint: spec?.specFingerprint,
                        targetL3Min: spec?.l3Words.min,
                        targetL3Max: spec?.l3Words.max,
                        targetL4Min: spec?.l4Words.min,
                        targetL4Max: spec?.l4Words.max
                    )
                    chapters.append(ch)
                }
            }
            // 遇到空行或下一节标题就退出表格
            if inTable && (trimmed.isEmpty || (trimmed.starts(with: "#") || trimmed.starts(with: "【"))) {
                break
            }
        }
        if let expected = spec?.resolvedChapterCount {
            let ids = Set(chapters.map(\.id))
            let required = Set(1...expected)
            guard chapters.count == expected, ids == required else {
                return []
            }
        }
        if !chapters.isEmpty {
            chapters.sort { $0.id < $1.id }
            save(projectDir: projectDir, chapters: chapters)
        }
        return chapters
    }

    private static func chapterNumber(from raw: String) -> Int? {
        let cleaned = raw
            .replacingOccurrences(of: "*", with: "")
            .replacingOccurrences(of: "`", with: "")
            .replacingOccurrences(of: "第", with: "")
            .replacingOccurrences(of: "章", with: "")
            .trimmingCharacters(in: .whitespacesAndNewlines)
        if let range = cleaned.range(of: #"\d+"#, options: .regularExpression) {
            return Int(cleaned[range])
        }
        let numerals: [Character: Int] = [
            "零": 0, "〇": 0, "一": 1, "二": 2, "两": 2, "三": 3, "四": 4,
            "五": 5, "六": 6, "七": 7, "八": 8, "九": 9
        ]
        if cleaned == "十" { return 10 }
        if cleaned.hasPrefix("十"), let last = cleaned.last, let value = numerals[last] {
            return 10 + value
        }
        if cleaned.contains("十") {
            let parts = cleaned.split(separator: "十", omittingEmptySubsequences: false)
            let tens = parts.first?.first.flatMap { numerals[$0] } ?? 1
            let ones = parts.count > 1 ? (parts[1].first.flatMap { numerals[$0] } ?? 0) : 0
            return tens * 10 + ones
        }
        if cleaned.count == 1, let first = cleaned.first {
            return numerals[first]
        }
        return nil
    }
}
