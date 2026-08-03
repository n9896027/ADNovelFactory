import Foundation

/// 单一事实源：所有外部路径集中此处。
enum Config {
    /// Python3 解释器（引擎纯标准库，无需 venv）。
    /// 优先 Homebrew 真解释器：从 Finder 启动的 GUI app 环境极简，/usr/bin/python3
    /// 是 CLT stub，无激活开发者目录时会直接崩且无输出（"引擎启动失败"的元凶）。
    static var python: String {
        let candidates = [
            "/opt/homebrew/bin/python3",   // Apple Silicon Homebrew
            "/usr/local/bin/python3",      // Intel Homebrew
            "/usr/bin/python3",            // CLT stub 兜底
        ]
        for p in candidates where FileManager.default.isExecutableFile(atPath: p) {
            return p
        }
        return "/usr/bin/python3"
    }

    /// 引擎自检日志：启动时 ping 引擎，把完整 {python/code/out/err} 落这里，便于定位。
    static var selfCheckLog: String { home + "/ADNovelFactory/engine_selfcheck.log" }

    static var home: String { NSHomeDirectory() }

    /// 小说项目根目录。正文以 Markdown 保存，可直接用任意编辑器打开。
    static var projectsRoot: String {
        let dir = home + "/ADNovelFactory/projects"
        try? FileManager.default.createDirectory(atPath: dir, withIntermediateDirectories: true)
        return dir
    }

    /// Python 引擎脚本路径：开发时读源码目录，打包后读 .app bundle 里的副本。
    static var enginePath: String {
        // 1) 开发者显式覆盖。
        if let override = ProcessInfo.processInfo.environment["ADNOVELFACTORY_ENGINE_PATH"],
           FileManager.default.fileExists(atPath: override) {
            return override
        }

        // 2) 打包后：<App>.app/Contents/Resources/engine/novel_engine.py
        if let res = Bundle.main.resourcePath {
            let bundled = res + "/engine/novel_engine.py"
            if FileManager.default.fileExists(atPath: bundled) { return bundled }
        }
        // 3) 开发时：从当前可执行文件路径推导。
        let execPath = Bundle.main.executablePath ?? ""
        let devPath = (execPath as NSString).deletingLastPathComponent
            .replacingOccurrences(of: "/.build/debug", with: "")
            .replacingOccurrences(of: "/.build/release", with: "")
        let enginePath = devPath + "/engine/novel_engine.py"
        if FileManager.default.fileExists(atPath: enginePath) { return enginePath }

        // 4) 最终兜底：从仓库根目录运行 swift run。
        return FileManager.default.currentDirectoryPath + "/engine/novel_engine.py"
    }
}
