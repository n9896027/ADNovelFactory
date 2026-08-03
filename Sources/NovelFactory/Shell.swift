import Foundation

private final class LockedData {
    private let lock = NSLock()
    private var value = Data()

    func set(_ data: Data) {
        lock.lock()
        value = data
        lock.unlock()
    }

    func get() -> Data {
        lock.lock()
        let data = value
        lock.unlock()
        return data
    }
}

private final class LockedFlag {
    private let lock = NSLock()
    private var value = false

    func setTrue() {
        lock.lock()
        value = true
        lock.unlock()
    }

    func get() -> Bool {
        lock.lock()
        let current = value
        lock.unlock()
        return current
    }
}

/// 极薄的子进程封装：异步执行、超时自杀、捕获 stdout/stderr。
enum Shell {
    struct Result {
        let out: String
        let err: String
        let code: Int32
        var ok: Bool { code == 0 }
    }

    /// 与 run 同语义，但 stdin 喂一段数据（给 validator / 其它需要 stdin JSON 的工具用）。
    static func runWithStdin(_ launchPath: String, _ args: [String],
                             stdin: Data, timeout: TimeInterval = 60) async -> Result {
        await withCheckedContinuation { (cont: CheckedContinuation<Result, Never>) in
            DispatchQueue.global(qos: .userInitiated).async {
                let proc = Process()
                proc.executableURL = URL(fileURLWithPath: launchPath)
                proc.arguments = args
                let inPipe = Pipe()
                let outPipe = Pipe()
                let errPipe = Pipe()
                proc.standardInput = inPipe
                proc.standardOutput = outPipe
                proc.standardError = errPipe
                do { try proc.run() } catch {
                    cont.resume(returning: Result(out: "", err: error.localizedDescription, code: -1))
                    return
                }

                let outBox = LockedData()
                let errBox = LockedData()
                let readGroup = DispatchGroup()
                readGroup.enter()
                DispatchQueue.global(qos: .utility).async {
                    outBox.set(outPipe.fileHandleForReading.readDataToEndOfFile())
                    readGroup.leave()
                }
                readGroup.enter()
                DispatchQueue.global(qos: .utility).async {
                    errBox.set(errPipe.fileHandleForReading.readDataToEndOfFile())
                    readGroup.leave()
                }
                DispatchQueue.global(qos: .utility).async {
                    try? inPipe.fileHandleForWriting.write(contentsOf: stdin)
                    try? inPipe.fileHandleForWriting.close()
                }

                let timedOut = LockedFlag()
                let timer = DispatchSource.makeTimerSource(queue: .global())
                timer.schedule(deadline: .now() + timeout)
                timer.setEventHandler {
                    if proc.isRunning {
                        timedOut.setTrue()
                        proc.terminate()
                    }
                }
                timer.resume()
                proc.waitUntilExit()
                readGroup.wait()
                timer.cancel()
                var errText = String(data: errBox.get(), encoding: .utf8) ?? ""
                if timedOut.get() && errText.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty {
                    errText = "进程超过 \(Int(timeout)) 秒未返回，已终止。"
                }
                cont.resume(returning: Result(
                    out: String(data: outBox.get(), encoding: .utf8) ?? "",
                    err: errText,
                    code: proc.terminationStatus))
            }
        }
    }

    static func run(_ launchPath: String, _ args: [String], timeout: TimeInterval = 60) async -> Result {
        await withCheckedContinuation { (cont: CheckedContinuation<Result, Never>) in
            DispatchQueue.global(qos: .userInitiated).async {
                let proc = Process()
                proc.executableURL = URL(fileURLWithPath: launchPath)
                proc.arguments = args
                let outPipe = Pipe()
                let errPipe = Pipe()
                proc.standardOutput = outPipe
                proc.standardError = errPipe
                do {
                    try proc.run()
                } catch {
                    cont.resume(returning: Result(out: "", err: error.localizedDescription, code: -1))
                    return
                }
                let timedOut = LockedFlag()
                let timer = DispatchSource.makeTimerSource(queue: .global())
                timer.schedule(deadline: .now() + timeout)
                timer.setEventHandler {
                    if proc.isRunning {
                        timedOut.setTrue()
                        proc.terminate()
                    }
                }
                timer.resume()

                let outBox = LockedData()
                let errBox = LockedData()
                let readGroup = DispatchGroup()
                readGroup.enter()
                DispatchQueue.global(qos: .utility).async {
                    outBox.set(outPipe.fileHandleForReading.readDataToEndOfFile())
                    readGroup.leave()
                }
                readGroup.enter()
                DispatchQueue.global(qos: .utility).async {
                    errBox.set(errPipe.fileHandleForReading.readDataToEndOfFile())
                    readGroup.leave()
                }
                proc.waitUntilExit()
                readGroup.wait()
                timer.cancel()
                var errText = String(data: errBox.get(), encoding: .utf8) ?? ""
                if timedOut.get() && errText.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty {
                    errText = "进程超过 \(Int(timeout)) 秒未返回，已终止。"
                }

                cont.resume(returning: Result(
                    out: String(data: outBox.get(), encoding: .utf8) ?? "",
                    err: errText,
                    code: proc.terminationStatus))
            }
        }
    }
}
