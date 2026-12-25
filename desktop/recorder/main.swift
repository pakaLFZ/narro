/// Records a window or a display without its pointer, and logs where the pointer was, so narro can draw a better one.
import AppKit
import AVFoundation
import ScreenCaptureKit

/// The widest and tallest picture the H.264 encoder in a Mac takes.
let largest = CGSize(width: 4096, height: 2304)
let pollsPerSecond = 120.0
/// A picture reaches us a little after it was on the screen; a still screen sends none at all.
let lateness = 0.25

struct Trouble: Error {
    let reason: String
}

func write(_ value: Any, to file: URL) throws {
    try JSONSerialization.data(withJSONObject: value, options: [.sortedKeys, .withoutEscapingSlashes]).write(to: file, options: .atomic)
}

func option(_ name: String) -> String? {
    guard let place = CommandLine.arguments.firstIndex(of: name) else { return nil }
    return CommandLine.arguments.dropFirst(place + 1).first
}

func rounded(_ value: Double) -> Double {
    (value * 100_000).rounded() / 100_000
}

func allowed() -> Bool {
    CGPreflightScreenCaptureAccess() || CGRequestScreenCaptureAccess()
}

func describe(_ option: CGWindowListOption, _ window: CGWindowID = kCGNullWindowID) -> [[CFString: Any]] {
    CGWindowListCopyWindowInfo(option, window) as? [[CFString: Any]] ?? []
}

func bounds(_ window: [CFString: Any]) -> CGRect {
    CGRect(dictionaryRepresentation: window[kCGWindowBounds] as! CFDictionary) ?? .zero
}

func choices() -> [String: Any] {
    guard allowed() else {
        return ["allowed": false, "displays": [], "windows": []]
    }
    var displays: [[String: Any]] = []
    var scales: [(CGRect, CGFloat)] = []
    for screen in NSScreen.screens {
        let id = screen.deviceDescription[NSDeviceDescriptionKey("NSScreenNumber")] as! CGDirectDisplayID
        displays.append(["id": id, "title": screen.localizedName, "width": screen.frame.width, "height": screen.frame.height, "scale": screen.backingScaleFactor])
        scales.append((CGDisplayBounds(id), screen.backingScaleFactor))
    }
    var windows: [[String: Any]] = []
    for window in describe([.optionOnScreenOnly, .excludeDesktopElements]) {
        let area = bounds(window)
        let title = window[kCGWindowName] as? String ?? ""
        guard window[kCGWindowLayer] as? Int == 0, window[kCGWindowAlpha] as? Double != 0, !title.isEmpty, area.width >= 100, area.height >= 100 else { continue }
        let middle = CGPoint(x: area.midX, y: area.midY)
        let scale = scales.first { $0.0.contains(middle) }?.1 ?? 1
        windows.append(["id": window[kCGWindowNumber]!, "app": window[kCGWindowOwnerName] ?? "", "title": title, "width": area.width, "height": area.height, "scale": scale])
    }
    return ["allowed": true, "displays": displays, "windows": windows]
}

/// Writes the pictures at a constant rate, repeating the last one while the screen is still, and the sound beside them.
final class Film: NSObject, SCStreamOutput, SCStreamDelegate, @unchecked Sendable {
    let queue = DispatchQueue(label: "film", qos: .userInteractive)
    let fps: Int
    let writer: AVAssetWriter
    let picture: AVAssetWriterInput
    let pictures: AVAssetWriterInputPixelBufferAdaptor
    let sound = AVAssetWriterInput(mediaType: .audio, outputSettings: [AVFormatIDKey: kAudioFormatMPEG4AAC, AVSampleRateKey: 48000, AVNumberOfChannelsKey: 2, AVEncoderBitRateKey: 192_000])
    var began: () -> Void = {}
    var ended: (String) -> Void = { _ in }
    var firstFrame: CMTime?
    private var latest: CVPixelBuffer?
    private var frames = 0

    init(file: URL, size: CGSize, fps: Int, withSound: Bool) throws {
        self.fps = fps
        writer = try AVAssetWriter(outputURL: file, fileType: .mp4)
        picture = AVAssetWriterInput(mediaType: .video, outputSettings: [
            AVVideoCodecKey: AVVideoCodecType.h264,
            AVVideoWidthKey: size.width,
            AVVideoHeightKey: size.height,
            AVVideoColorPropertiesKey: [
                AVVideoColorPrimariesKey: AVVideoColorPrimaries_ITU_R_709_2,
                AVVideoTransferFunctionKey: AVVideoTransferFunction_ITU_R_709_2,
                AVVideoYCbCrMatrixKey: AVVideoYCbCrMatrix_ITU_R_709_2,
            ],
            AVVideoCompressionPropertiesKey: [
                AVVideoAverageBitRateKey: size.width * size.height * Double(fps) * 0.08,
                AVVideoExpectedSourceFrameRateKey: fps,
                AVVideoMaxKeyFrameIntervalDurationKey: 1,
                AVVideoProfileLevelKey: AVVideoProfileLevelH264HighAutoLevel,
            ],
        ])
        pictures = AVAssetWriterInputPixelBufferAdaptor(assetWriterInput: picture)
        picture.expectsMediaDataInRealTime = true
        picture.mediaTimeScale = CMTimeScale(fps * 1000)
        sound.expectsMediaDataInRealTime = true
        writer.add(picture)
        if withSound {
            writer.add(sound)
        }
        writer.startWriting()
        super.init()
    }

    func stream(_ stream: SCStream, didOutputSampleBuffer sample: CMSampleBuffer, of type: SCStreamOutputType) {
        if type == .audio {
            if firstFrame != nil, sound.isReadyForMoreMediaData {
                sound.append(sample)
            }
            return
        }
        guard let image = sample.imageBuffer else { return }
        if firstFrame == nil {
            firstFrame = sample.presentationTimeStamp
            writer.startSession(atSourceTime: sample.presentationTimeStamp)
            began()
        }
        fill(until: sample.presentationTimeStamp.seconds)
        latest = image
    }

    func stream(_ stream: SCStream, didStopWithError error: Error) {
        ended(error.localizedDescription)
    }

    /// Returns false while the encoder is behind; the next call goes on from there.
    @discardableResult func fill(until moment: Double) -> Bool {
        guard let firstFrame, let latest else { return true }
        let due = Int(((moment - firstFrame.seconds) * Double(fps)).rounded())
        while frames < due {
            guard picture.isReadyForMoreMediaData else { return false }
            pictures.append(latest, withPresentationTime: firstFrame + CMTime(value: CMTimeValue(frames), timescale: CMTimeScale(fps)))
            frames += 1
        }
        return true
    }

    func finish(at moment: Double) async throws {
        guard firstFrame != nil else {
            throw Trouble(reason: "No picture came from the screen.")
        }
        while writer.status == .writing, !queue.sync(execute: { fill(until: moment) }) {
            try await Task.sleep(for: .milliseconds(5))
        }
        picture.markAsFinished()
        await writer.finishWriting()
        if writer.status != .completed {
            throw Trouble(reason: "The video could not be written: \(writer.error?.localizedDescription ?? "unknown reason").")
        }
    }
}

/// Where the pointer is and whether a button is down, asked for rather than listened to, which needs no permission.
final class Pointer {
    let area: () -> CGRect?
    private var samples: [(Double, CGPoint)] = []
    private var buttons: [(Double, CGPoint, Bool)] = []
    private var wasDown = false
    private var presses: UInt32?

    init(area: @escaping () -> CGRect?) {
        self.area = area
    }

    /// False when the recorded window is gone.
    func look() -> Bool {
        guard let area = area() else { return false }
        let now = CACurrentMediaTime()
        let mouse = NSEvent.mouseLocation
        let place = CGPoint(x: (mouse.x - area.minX) / area.width, y: (CGDisplayBounds(CGMainDisplayID()).height - mouse.y - area.minY) / area.height)
        samples.append((now, place))
        let down = NSEvent.pressedMouseButtons != 0
        let count = CGEventSource.counterForEventType(.combinedSessionState, eventType: .leftMouseDown)
        let tappedBetweenLooks = count != presses ?? count && !down && !wasDown
        if down != wasDown || tappedBetweenLooks {
            buttons.append((now, place, down || tappedBetweenLooks))
        }
        if tappedBetweenLooks {
            buttons.append((now, place, false))
        }
        wasDown = down
        presses = count
        return true
    }

    func log(from zero: Double) -> [String: Any] {
        var path: [[Double]] = []
        for (moment, place) in samples where moment >= zero {
            path.append([rounded(moment - zero), rounded(place.x), rounded(place.y)])
        }
        var changes: [[String: Any]] = []
        for (moment, place, down) in buttons where moment >= zero {
            changes.append(["t": rounded(moment - zero), "x": rounded(place.x), "y": rounded(place.y), "down": down])
        }
        return ["samples": path, "buttons": changes]
    }
}

@MainActor func record(into folder: URL) async throws -> String? {
    guard allowed() else {
        throw Trouble(reason: "macOS does not let narro recorder see the screen.")
    }
    let window = CGWindowID(option("--window") ?? "") ?? kCGNullWindowID
    let display = CGDirectDisplayID(option("--display") ?? "") ?? kCGNullDirectDisplay
    let content = try await SCShareableContent.excludingDesktopWindows(false, onScreenWindowsOnly: false)
    let filter: SCContentFilter
    if let found = content.windows.first(where: { $0.windowID == window }) {
        filter = SCContentFilter(desktopIndependentWindow: found)
    } else if let found = content.displays.first(where: { $0.displayID == display }) {
        filter = SCContentFilter(display: found, excludingWindows: [])
    } else {
        throw Trouble(reason: "That window or display is not there any more.")
    }

    let points = filter.contentRect.size
    let scale = min(CGFloat(filter.pointPixelScale), largest.width / points.width, largest.height / points.height)
    let size = CGSize(width: (points.width * scale / 2).rounded() * 2, height: (points.height * scale / 2).rounded() * 2)
    let fps = max(1, Int(option("--fps") ?? "") ?? 60)
    let sound = CommandLine.arguments.contains("--sound")
    let setup = SCStreamConfiguration()
    setup.width = Int(size.width)
    setup.height = Int(size.height)
    setup.minimumFrameInterval = CMTime(value: 1, timescale: CMTimeScale(fps))
    setup.pixelFormat = kCVPixelFormatType_420YpCbCr8BiPlanarVideoRange
    setup.colorSpaceName = CGColorSpace.sRGB
    setup.colorMatrix = CGDisplayStream.yCbCrMatrix_ITU_R_709_2
    setup.queueDepth = 8
    setup.showsCursor = false
    setup.ignoreShadowsSingleWindow = true
    setup.capturesAudio = sound

    let video = folder.appending(path: "screen.mp4")
    try? FileManager.default.removeItem(at: video)
    let film = try Film(file: video, size: size, fps: fps, withSound: sound)
    let pointer = Pointer {
        if window == kCGNullWindowID {
            return CGDisplayBounds(display)
        }
        return describe(.optionIncludingWindow, window).first.map(bounds)
    }
    let stream = SCStream(filter: filter, configuration: setup, delegate: film)
    try stream.addStreamOutput(film, type: .screen, sampleHandlerQueue: film.queue)
    if sound {
        try stream.addStreamOutput(film, type: .audio, sampleHandlerQueue: film.queue)
    }

    let (ends, end) = AsyncStream.makeStream(of: String?.self)
    let state = folder.appending(path: "state.json")
    film.began = {
        try? write(["state": "recording", "since": Date.now.ISO8601Format(), "pid": ProcessInfo.processInfo.processIdentifier], to: state)
    }
    film.ended = { reason in
        end.yield("macOS ended the recording: \(reason)")
    }
    var signals: [DispatchSourceSignal] = []
    for number in [SIGTERM, SIGINT] {
        signal(number, SIG_IGN)
        let source = DispatchSource.makeSignalSource(signal: number, queue: .main)
        source.setEventHandler { end.yield(nil) }
        source.resume()
        signals.append(source)
    }
    let seconds = Double(option("--seconds") ?? "") ?? .infinity
    let stop = folder.appending(path: "stop").path
    let clock = DispatchSource.makeTimerSource(flags: .strict, queue: .main)
    clock.schedule(deadline: .now(), repeating: 1 / pollsPerSecond, leeway: .nanoseconds(0))
    clock.setEventHandler {
        let now = CACurrentMediaTime()
        if !pointer.look() {
            end.yield("The window was closed.")
        }
        film.queue.async {
            film.fill(until: now - lateness)
            if let first = film.firstFrame, now - first.seconds >= seconds {
                end.yield(nil)
            }
        }
        if FileManager.default.fileExists(atPath: stop) {
            end.yield(nil)
        }
    }
    let awake = ProcessInfo.processInfo.beginActivity(options: [.userInitiated, .latencyCritical, .idleDisplaySleepDisabled], reason: "Recording the screen")
    clock.resume()
    try await stream.startCapture()

    var reason: String?
    for await given in ends {
        reason = given
        break
    }
    let moment = CACurrentMediaTime()
    clock.cancel()
    try? await stream.stopCapture()
    signals.removeAll()
    ProcessInfo.processInfo.endActivity(awake)
    try await film.finish(at: moment)
    try write(pointer.log(from: film.firstFrame!.seconds), to: folder.appending(path: "pointer.json"))
    return reason
}

let command = CommandLine.arguments.dropFirst().first
guard let out = option("--out"), command == "list" || command == "record" else {
    FileHandle.standardError.write(Data("recorder list --out FILE\nrecorder record --display ID | --window ID --out FOLDER [--sound] [--fps 60] [--seconds N]\n".utf8))
    exit(2)
}
let target = URL(filePath: out)
NSApplication.shared.setActivationPolicy(.accessory)
if command == "list" {
    try write(choices(), to: target)
    exit(0)
}
Task { @MainActor in
    let state = target.appending(path: "state.json")
    do {
        try FileManager.default.createDirectory(at: target, withIntermediateDirectories: true)
        var facts = ["state": "done"]
        facts["reason"] = try await record(into: target)
        try write(facts, to: state)
        exit(0)
    } catch {
        let reason = (error as? Trouble)?.reason ?? error.localizedDescription
        try? write(["state": "failed", "reason": reason], to: state)
        exit(1)
    }
}
NSApplication.shared.run()
