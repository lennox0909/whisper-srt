import Foundation
import Speech

struct SegmentOutput: Codable {
    let start: Double
    let end: Double
    let text: String
}

struct TranscriptionOutput: Codable {
    let text: String
    let segments: [SegmentOutput]
}

func emitError(_ message: String, code: Int32 = 1) -> Never {
    if let data = (message + "\n").data(using: .utf8) {
        FileHandle.standardError.write(data)
    }
    exit(code)
}

func emitJSON(_ output: TranscriptionOutput) -> Never {
    let encoder = JSONEncoder()
    encoder.outputFormatting = [.withoutEscapingSlashes]
    do {
        let data = try encoder.encode(output)
        FileHandle.standardOutput.write(data)
        FileHandle.standardOutput.write(Data([0x0A]))
        exit(0)
    } catch {
        emitError("JSON 編碼失敗：\(error.localizedDescription)")
    }
}

func waitUntil(_ condition: @escaping () -> Bool, timeoutSeconds: Double = 300.0) -> Bool {
    let deadline = Date().addingTimeInterval(timeoutSeconds)
    while !condition() && Date() < deadline {
        RunLoop.current.run(mode: .default, before: Date().addingTimeInterval(0.05))
    }
    return condition()
}

func parseContextTerms(_ raw: String) -> [String] {
    let separators = CharacterSet(charactersIn: ",，、;；\r\n")
    var seen = Set<String>()
    var results: [String] = []
    for part in raw.components(separatedBy: separators) {
        let trimmed = part.trimmingCharacters(in: .whitespacesAndNewlines)
        if !trimmed.isEmpty && !seen.contains(trimmed) {
            seen.insert(trimmed)
            results.append(trimmed)
        }
    }
    return results
}

let args = CommandLine.arguments
if args.count < 2 || args.contains("--help") || args.contains("-h") {
    emitError(
        "用法：macos_speech_helper <audio_wav_path> [locale=zh-TW] [--allow-cloud] [--context \"term1,term2\"] [--context-file path]",
        code: 2
    )
}

let audioPath = args[1]
let localeId = (args.count >= 3 && !args[2].hasPrefix("--")) ? args[2] : "zh-TW"
let allowCloud = args.contains("--allow-cloud")
let fileURL = URL(fileURLWithPath: audioPath)

var contextualTerms: [String] = []
var idx = 2
while idx < args.count {
    if args[idx] == "--context", idx + 1 < args.count {
        contextualTerms.append(contentsOf: parseContextTerms(args[idx + 1]))
        idx += 2
        continue
    }
    if args[idx] == "--context-file", idx + 1 < args.count {
        let ctxPath = args[idx + 1]
        if let content = try? String(contentsOfFile: ctxPath, encoding: .utf8) {
            contextualTerms.append(contentsOf: parseContextTerms(content))
        }
        idx += 2
        continue
    }
    idx += 1
}

// 去重並維持原順序
if !contextualTerms.isEmpty {
    var seen = Set<String>()
    contextualTerms = contextualTerms.filter { seen.insert($0).inserted }
}

guard FileManager.default.fileExists(atPath: audioPath) else {
    emitError("找不到音訊檔案：\(audioPath)")
}

// 1. 檢查並請求 macOS 語音辨識權限
var authDone = false
var authStatus: SFSpeechRecognizerAuthorizationStatus = .notDetermined
SFSpeechRecognizer.requestAuthorization { status in
    authStatus = status
    authDone = true
}

_ = waitUntil({ authDone }, timeoutSeconds: 60.0)

guard authStatus == .authorized else {
    emitError(
        "未取得 macOS 語音辨識權限（狀態：\(authStatus.rawValue)）。"
            + "請至「系統設定 > 隱私權與安全性 > 語音辨識」允許終端機或本應用程式存取。"
    )
}

// 2. 初始化系統內建語音辨識器
let locale = Locale(identifier: localeId)
guard let recognizer = SFSpeechRecognizer(locale: locale) else {
    emitError("macOS 不支援語系：\(localeId)")
}

guard recognizer.isAvailable else {
    emitError("macOS 語音辨識服務目前無法使用，請確認「系統設定 > 鍵盤 > 聽寫」已啟用並下載離線語系套件。")
}

let request = SFSpeechURLRecognitionRequest(url: fileURL)
request.shouldReportPartialResults = false
if #available(macOS 13.0, *) {
    request.addsPunctuation = true
}
if !contextualTerms.isEmpty {
    request.contextualStrings = contextualTerms
}

if !allowCloud {
    guard recognizer.supportsOnDeviceRecognition else {
        emitError(
            "語系 \(localeId) 尚未啟用本機離線模型。"
                + "請至「系統設定 > 鍵盤 > 聽寫」開啟聽寫並下載「\(localeId)」語言包，或改用 --allow-cloud。"
        )
    }
    request.requiresOnDeviceRecognition = true
}

// 3. 執行音訊辨識
var taskDone = false
var finalResult: SFSpeechRecognitionResult?
var taskError: Error?

let task = recognizer.recognitionTask(with: request) { result, error in
    if let error = error {
        taskError = error
        taskDone = true
        return
    }
    if let result = result {
        finalResult = result
        if result.isFinal {
            taskDone = true
        }
    }
}

if !waitUntil({ taskDone }, timeoutSeconds: 300.0) {
    task.cancel()
    emitError("語音辨識逾時（超過 300 秒）。")
}

if let error = taskError {
    let nsErr = error as NSError
    let desc = nsErr.localizedDescription.lowercased()
    // 靜音片段常見錯誤碼（1110 = No speech detected），視為空段落而非失敗
    if nsErr.code == 1110 || nsErr.code == 203 || desc.contains("no speech") {
        emitJSON(TranscriptionOutput(text: "", segments: []))
    }
    emitError("macOS 語音辨識錯誤（code \(nsErr.code)）：\(nsErr.localizedDescription)")
}

guard let result = finalResult else {
    emitJSON(TranscriptionOutput(text: "", segments: []))
}

let transcription = result.bestTranscription
let segments: [SegmentOutput] = transcription.segments.compactMap { seg in
    let txt = seg.substring.trimmingCharacters(in: .whitespacesAndNewlines)
    guard !txt.isEmpty else { return nil }
    let start = max(0.0, seg.timestamp)
    let end = max(start, seg.timestamp + max(0.0, seg.duration))
    return SegmentOutput(start: start, end: end, text: txt)
}

emitJSON(TranscriptionOutput(text: transcription.formattedString, segments: segments))
