import Foundation

// MARK: - 项目索引（M2.5）—— 多项目管理 + 持久化加载

/// 项目进度枚举
enum ProjectProgress: String, Codable {
    case spec = "S0规格"
    case seed = "种子"         // 只有标题+种子
    case L0 = "L0圣经"
    case characters = "人物卡"
    case L2 = "大纲"
    case gate1Pass = "结构通过"
    case gate1Fail = "结构打回"
    case L3 = "L3草稿"
    case L4 = "L4扩容"
    case L5 = "L5质检"
    case L6 = "L6成品"

    var allowsChapterGeneration: Bool {
        switch self {
        case .gate1Pass, .L3, .L4, .L5, .L6:
            return true
        case .spec, .seed, .L0, .characters, .L2, .gate1Fail:
            return false
        }
    }

    var isStructureRejected: Bool {
        self == .gate1Fail
    }
}

/// 项目索引条目（轻量级，列表用）
struct ProjectEntry: Identifiable, Codable {
    let id: String               // 目录名 slug
    var title: String
    var seed: String
    var progress: ProjectProgress
    var updatedAt: String        // ISO8601 字符串，避免解码器日期格式问题

    var dir: String { Config.projectsRoot + "/" + id }
}

/// 项目索引管理器
class ProjectIndex {
    static let shared = ProjectIndex()
    private let indexPath = Config.home + "/ADNovelFactory/projects_index.json"
    private let legacyIndexPath = Config.home + "/NovelFactory/projects_index.json"

    func load() -> [ProjectEntry] {
        var byID: [String: ProjectEntry] = [:]

        for entry in readIndex(path: legacyIndexPath) {
            byID[entry.id] = entry
        }
        for entry in readIndex(path: indexPath) {
            byID[entry.id] = entry
        }
        for entry in scanProjectsRoot() where byID[entry.id] == nil {
            byID[entry.id] = entry
        }

        let entries = Array(byID.values).sorted { $0.updatedAt > $1.updatedAt }
        if !entries.isEmpty {
            save(entries)
        }
        return entries
    }

    func save(_ entries: [ProjectEntry]) {
        guard let data = try? JSONEncoder().encode(entries) else { return }
        try? data.write(to: URL(fileURLWithPath: indexPath))
    }

    func upsert(_ entry: ProjectEntry) {
        var all = load()
        if let idx = all.firstIndex(where: { $0.id == entry.id }) {
            all[idx] = entry
        } else {
            all.append(entry)
        }
        save(all)
    }

    func delete(id: String) {
        var all = load()
        all.removeAll { $0.id == id }
        save(all)
        // 删索引后不删目录——用户可能想留文件，让他手动去 Finder 删
    }

    func get(id: String) -> ProjectEntry? {
        load().first { $0.id == id }
    }

    private func readIndex(path: String) -> [ProjectEntry] {
        guard let data = FileManager.default.contents(atPath: path),
              let entries = try? JSONDecoder().decode([ProjectEntry].self, from: data) else {
            return []
        }
        return entries
    }

    private func scanProjectsRoot() -> [ProjectEntry] {
        let root = Config.projectsRoot
        guard let items = try? FileManager.default.contentsOfDirectory(atPath: root) else {
            return []
        }
        return items.compactMap { id in
            if id.hasPrefix(".") || id.hasPrefix("codex_l0_l6_regression_") {
                return nil
            }
            let dir = root + "/" + id
            var isDir: ObjCBool = false
            guard FileManager.default.fileExists(atPath: dir, isDirectory: &isDir), isDir.boolValue else {
                return nil
            }
            guard FileManager.default.fileExists(atPath: dir + "/project_spec.json")
                    || FileManager.default.fileExists(atPath: dir + "/L0_bible.md")
                    || FileManager.default.fileExists(atPath: dir + "/L2_outline.md") else {
                return nil
            }
            return entryFromProjectDir(id: id, dir: dir)
        }
    }

    private func entryFromProjectDir(id: String, dir: String) -> ProjectEntry {
        let spec = readSpecSummary(dir: dir)
        let progress = inferProgress(dir: dir)
        return ProjectEntry(
            id: id,
            title: spec.title.isEmpty ? id : spec.title,
            seed: spec.seed,
            progress: progress,
            updatedAt: newestUpdateISO(dir: dir)
        )
    }

    private func readSpecSummary(dir: String) -> (title: String, seed: String) {
        let path = dir + "/project_spec.json"
        guard let data = FileManager.default.contents(atPath: path),
              let obj = try? JSONSerialization.jsonObject(with: data) as? [String: Any] else {
            return ("", "")
        }
        return (
            (obj["title"] as? String) ?? "",
            (obj["seed"] as? String) ?? ""
        )
    }

    private func inferProgress(dir: String) -> ProjectProgress {
        if FileManager.default.fileExists(atPath: dir + "/L6_ch1.md") { return .L6 }
        if FileManager.default.fileExists(atPath: dir + "/L5_ch1_review.md") { return .L5 }
        if FileManager.default.fileExists(atPath: dir + "/L4_ch1.md") { return .L4 }
        if FileManager.default.fileExists(atPath: dir + "/L3_ch1.md") { return .L3 }
        if let data = FileManager.default.contents(atPath: dir + "/gate.json"),
           let gate = try? JSONSerialization.jsonObject(with: data) as? [String: Any] {
            let verdict = (gate["verdict"] as? String) ?? ""
            let override = (gate["override"] as? Bool) ?? false
            if override || verdict == "通过" { return .gate1Pass }
            if verdict == "打回" { return .gate1Fail }
        }
        if FileManager.default.fileExists(atPath: dir + "/L2_outline.md") { return .L2 }
        if FileManager.default.fileExists(atPath: dir + "/L0_characters.md") { return .characters }
        if FileManager.default.fileExists(atPath: dir + "/L0_bible.md") { return .L0 }
        if FileManager.default.fileExists(atPath: dir + "/project_spec.json") { return .spec }
        return .seed
    }

    private func newestUpdateISO(dir: String) -> String {
        let fm = FileManager.default
        let files = (try? fm.contentsOfDirectory(atPath: dir)) ?? []
        let dates = files.compactMap { name -> Date? in
            let path = dir + "/" + name
            return (try? fm.attributesOfItem(atPath: path)[.modificationDate]) as? Date
        }
        let date = dates.max() ?? Date()
        return ISO8601DateFormatter().string(from: date)
    }
}
