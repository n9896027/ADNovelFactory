import Foundation

/// Swift→Python 引擎的薄封装：组 JSON → Shell.runWithStdin 喂子进程 → 解 JSON。
enum Engine {

    enum EngineError: Error, LocalizedError {
        case launchFailed(String)
        case badJSON(String)
        var errorDescription: String? {
            switch self {
            case .launchFailed(let s): return "引擎启动失败：\(s)"
            case .badJSON(let s): return "引擎返回的不是合法 JSON：\(s)"
            }
        }
    }

    /// 调一次引擎。action + payload 组成请求，project_dir 让引擎把成本记到对应项目。
    static func call(action: String, projectDir: String, payload: [String: Any],
                     timeout: TimeInterval = 300) async throws -> EngineResult {
        let req: [String: Any] = [
            "action": action,
            "project_dir": projectDir,
            "payload": payload,
        ]
        let data = try JSONSerialization.data(withJSONObject: req)
        let r = await Shell.runWithStdin(Config.python, [Config.enginePath],
                                         stdin: data, timeout: timeout)
        // 子进程崩溃（非 0 退出且无 stdout）→ 带上 stderr，别吞。
        if r.code != 0 && r.out.isEmpty {
            let why = r.err.isEmpty ? "进程退出码 \(r.code)，无任何输出" : r.err
            throw EngineError.launchFailed(why)
        }
        // 引擎只在 stdout 末行打 JSON；宽松取最后一段非空行。
        let line = r.out.split(separator: "\n").last.map(String.init) ?? r.out
        guard let outData = line.data(using: .utf8),
              let result = try? JSONDecoder().decode(EngineResult.self, from: outData) else {
            throw EngineError.badJSON(r.out + (r.err.isEmpty ? "" : "\n[stderr] " + r.err))
        }
        return result
    }
}
