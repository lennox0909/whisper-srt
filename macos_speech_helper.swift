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

let args = CommandLine.arguments
if args.count < 2 || args.contains("--help") || args.contains("-h") {
    emitError("用法：macos_speech_helper <audio_wav_path> [locale=zh-TW] [--allow-cloud]", code: 2)
}

let audioPath = args[1]
let localeId = (args.count >= 3 && !args[2].hasPrefix("--")) ? args[2] : "zh-TW"
let allowCloud = args.contains("--allow-cloud")
let fileURL = URL(fileURLWithPath: audioPath)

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
