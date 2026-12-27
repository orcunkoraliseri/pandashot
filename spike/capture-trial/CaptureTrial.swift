import AppKit
import CoreGraphics
import CoreMedia
import CoreVideo
import Foundation
import ImageIO
import ScreenCaptureKit
import UniformTypeIdentifiers

struct CliOptions {
    var outPath: String = ""
    var statusPath: String = ""
    var showWindow: Bool = false
    var windowReadyPath: String = ""
    var proceedFile: String = ""
}

func parseOptions() -> CliOptions {
    var opts = CliOptions()
    let args = Array(CommandLine.arguments.dropFirst())
    var idx = 0
    while idx < args.count {
        switch args[idx] {
        case "--out":
            if idx + 1 < args.count { opts.outPath = args[idx + 1]; idx += 1 }
        case "--status":
            if idx + 1 < args.count { opts.statusPath = args[idx + 1]; idx += 1 }
        case "--show-window":
            opts.showWindow = true
        case "--window-ready":
            if idx + 1 < args.count { opts.windowReadyPath = args[idx + 1]; idx += 1 }
        case "--proceed-file":
            if idx + 1 < args.count { opts.proceedFile = args[idx + 1]; idx += 1 }
        default:
            break
        }
        idx += 1
    }
    return opts
}

func writeStatus(_ path: String, payload: [String: Any]) {
    guard !path.isEmpty else { return }
    let url = URL(fileURLWithPath: path)
    let parent = url.deletingLastPathComponent()
    try? FileManager.default.createDirectory(at: parent, withIntermediateDirectories: true)
    if let data = try? JSONSerialization.data(
        withJSONObject: payload,
        options: [.prettyPrinted, .sortedKeys]
    ) {
        try? data.write(to: url, options: .atomic)
    }
}

func stopLogFileURL() -> URL {
    // Bundle.main.bundleURL is .../spike/capture-trial/build/PandaShotCaptureTrial.app
    return Bundle.main.bundleURL
        .standardizedFileURL
        .deletingLastPathComponent() // .../spike/capture-trial/build
        .deletingLastPathComponent() // .../spike/capture-trial
        .appendingPathComponent("out", isDirectory: true)
        .appendingPathComponent("stop-log.jsonl")
}

func appendStopLog(entry: [String: Any]) {
    let url = stopLogFileURL()
    let parent = url.deletingLastPathComponent()
    try? FileManager.default.createDirectory(at: parent, withIntermediateDirectories: true)
    guard let jsonData = try? JSONSerialization.data(
        withJSONObject: entry,
        options: [.sortedKeys]
    ) else { return }
    var lineData = jsonData
    lineData.append(0x0A)
    if !FileManager.default.fileExists(atPath: url.path) {
        FileManager.default.createFile(atPath: url.path, contents: nil)
    }
    if let handle = try? FileHandle(forWritingTo: url) {
        defer { try? handle.close() }
        _ = try? handle.seekToEnd()
        try? handle.write(contentsOf: lineData)
        try? handle.synchronize()
    }
}

final class AnchorPanel: NSPanel {
    override var canBecomeKey: Bool { false }
    override var canBecomeMain: Bool { false }
}

final class SingleFrameOutput: NSObject, SCStreamOutput, SCStreamDelegate {
    private let lock = NSLock()
    private var finished = false
    private let onComplete: (Result<(Data, Int, Int, Data?, String, Int), Error>) -> Void

    init(onComplete: @escaping (Result<(Data, Int, Int, Data?, String, Int), Error>) -> Void) {
        self.onComplete = onComplete
    }

    private func completeOnce(_ result: Result<(Data, Int, Int, Data?, String, Int), Error>) {
        lock.lock()
        if finished {
            lock.unlock()
            return
        }
        finished = true
        lock.unlock()
        onComplete(result)
    }

    func stream(
        _ stream: SCStream,
        didOutputSampleBuffer sampleBuffer: CMSampleBuffer,
        of type: SCStreamOutputType
    ) {
        guard type == .screen else { return }
        guard CMSampleBufferIsValid(sampleBuffer) else { return }

        if let attachments = CMSampleBufferGetSampleAttachmentsArray(
            sampleBuffer,
            createIfNecessary: false
        ) as? [[SCStreamFrameInfo: Any]],
           let first = attachments.first,
           let statusRaw = first[.status] as? Int,
           let status = SCFrameStatus(rawValue: statusRaw),
           status != .complete {
            return
        }

        guard let pixelBuffer = CMSampleBufferGetImageBuffer(sampleBuffer) else {
            return
        }

        CVPixelBufferLockBaseAddress(pixelBuffer, .readOnly)
        defer { CVPixelBufferUnlockBaseAddress(pixelBuffer, .readOnly) }

        let width = CVPixelBufferGetWidth(pixelBuffer)
        let height = CVPixelBufferGetHeight(pixelBuffer)
        let srcBytesPerRow = CVPixelBufferGetBytesPerRow(pixelBuffer)
        let dstBytesPerRow = width * 4

        guard let baseAddr = CVPixelBufferGetBaseAddress(pixelBuffer) else {
            completeOnce(
                .failure(NSError(domain: "CaptureTrial", code: 10, userInfo: [
                    NSLocalizedDescriptionKey: "Pixel buffer base address is nil"
                ]))
            )
            return
        }

        var tightData = Data(count: dstBytesPerRow * height)
        tightData.withUnsafeMutableBytes { dstRaw in
            guard let dstPtr = dstRaw.baseAddress else { return }
            for row in 0..<height {
                let srcPtr = baseAddr.advanced(by: row * srcBytesPerRow)
                let dstRowPtr = dstPtr.advanced(by: row * dstBytesPerRow)
                memcpy(dstRowPtr, srcPtr, dstBytesPerRow)
            }
        }

        var iccData: Data?
        var frameIccSource = "none"
        if let attached = CVBufferCopyAttachment(
            pixelBuffer,
            kCVImageBufferICCProfileKey,
            nil
        ), CFGetTypeID(attached) == CFDataGetTypeID() {
            let data = (attached as! CFData) as Data
            if !data.isEmpty {
                iccData = data
                frameIccSource = "kCVImageBufferICCProfileKey"
            }
        }
        if iccData == nil,
           let attachedCs = CVBufferCopyAttachment(
               pixelBuffer,
               kCVImageBufferCGColorSpaceKey,
               nil
           ), CFGetTypeID(attachedCs) == CGColorSpace.typeID {
            let cgCs = attachedCs as! CGColorSpace
            if let data = cgCs.copyICCData() as Data?, !data.isEmpty {
                iccData = data
                frameIccSource = "kCVImageBufferCGColorSpaceKey"
            }
        }

        let fmt = Int(CVPixelBufferGetPixelFormatType(pixelBuffer))
        completeOnce(.success((tightData, width, height, iccData, frameIccSource, fmt)))
    }

    func stream(_ stream: SCStream, didStopWithError error: Error) {
        completeOnce(.failure(error))
    }
}

final class CaptureAppDelegate: NSObject, NSApplicationDelegate {
    let options: CliOptions
    var anchorPanel: AnchorPanel?
    var anchorWindowID: CGWindowID = 0
    var overlayWindow: NSWindow?
    var stream: SCStream?
    var output: SingleFrameOutput?
    var timeoutWorkItem: DispatchWorkItem?
    var stopTimeoutWorkItem: DispatchWorkItem?
    var streamStartCalled: Bool = false
    var streamStartCompleted: Bool = false
    var pendingSuccessPayload: [String: Any]?
    var waitedForStartHandler: Bool = false
    var teardownStarted: Bool = false
    var hasExited: Bool = false

    init(options: CliOptions) {
        self.options = options
    }

    private func mainScreenForCapture() -> NSScreen? {
        let mainId = CGMainDisplayID()
        for screen in NSScreen.screens {
            if let num = screen.deviceDescription[
                NSDeviceDescriptionKey("NSScreenNumber")
            ] as? NSNumber, CGDirectDisplayID(num.uint32Value) == mainId {
                return screen
            }
        }
        return NSScreen.main ?? NSScreen.screens.first
    }

    private func createAnchorPanel() -> Bool {
        guard let screen = mainScreenForCapture() else {
            finishError("No main screen found for anchor panel", permissionDenied: false)
            return false
        }
        let sf = screen.frame
        let panel = AnchorPanel(
            contentRect: NSRect(x: sf.origin.x, y: sf.origin.y, width: 1, height: 1),
            styleMask: [.borderless, .nonactivatingPanel],
            backing: .buffered,
            defer: false
        )
        panel.isFloatingPanel = true
        panel.hidesOnDeactivate = false
        panel.isOpaque = false
        panel.backgroundColor = .clear
        panel.hasShadow = false
        panel.alphaValue = 0.01
        panel.ignoresMouseEvents = true
        panel.level = NSWindow.Level(rawValue: Int(CGWindowLevelForKey(.mainMenuWindow)) + 100)
        panel.collectionBehavior = [.canJoinAllSpaces, .fullScreenAuxiliary, .stationary]
        panel.orderFrontRegardless()
        panel.display()
        let winNum = panel.windowNumber
        if winNum <= 0 {
            finishError("Anchor panel did not receive a valid window number", permissionDenied: false)
            return false
        }
        self.anchorPanel = panel
        self.anchorWindowID = CGWindowID(winNum)
        return true
    }

    func applicationDidFinishLaunching(_ notification: Notification) {
        if options.outPath.isEmpty {
            finishError(
                "Missing --out path",
                permissionDenied: false,
                shouldStopStream: false
            )
            return
        }

        guard createAnchorPanel() else { return }

        if options.showWindow {
            showTrialWindow()
        } else {
            startCapture()
        }
    }

    private func showTrialWindow() {
        guard let screen = mainScreenForCapture() else {
            finishError("No main screen found", permissionDenied: false)
            return
        }
        let w: CGFloat = 400
        let h: CGFloat = 300
        let sf = screen.frame
        let rect = NSRect(
            x: sf.origin.x + (sf.width - w) / 2.0,
            y: sf.origin.y + (sf.height - h) / 2.0,
            width: w,
            height: h
        )
        let win = NSWindow(
            contentRect: rect,
            styleMask: [.borderless],
            backing: .buffered,
            defer: false
        )
        win.isOpaque = true
        win.hasShadow = false
        win.backgroundColor = NSColor(srgbRed: 1.0, green: 0.0, blue: 1.0, alpha: 1.0)
        win.level = NSWindow.Level(rawValue: Int(CGWindowLevelForKey(.mainMenuWindow)) + 100)
        win.collectionBehavior = [.canJoinAllSpaces, .fullScreenAuxiliary, .stationary]
        win.orderFrontRegardless()
        win.display()
        self.overlayWindow = win

        DispatchQueue.main.asyncAfter(deadline: .now() + 0.3) { [weak self] in
            guard let self = self else { return }
            let bundleId = Bundle.main.bundleIdentifier ?? ""
            writeStatus(self.options.windowReadyPath, payload: [
                "window_id": self.overlayWindow?.windowNumber ?? 0,
                "bundle_id": bundleId,
                "build_stamp": kBuildStamp,
            ])
            self.waitForProceedAndCapture(deadline: Date().addingTimeInterval(20.0))
        }
    }

    private func waitForProceedAndCapture(deadline: Date) {
        if options.proceedFile.isEmpty ||
            FileManager.default.fileExists(atPath: options.proceedFile) {
            startCapture()
            return
        }
        if Date() >= deadline {
            finishError("Timed out waiting for --proceed-file", permissionDenied: false)
            return
        }
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.05) { [weak self] in
            self?.waitForProceedAndCapture(deadline: deadline)
        }
    }

    private func startCapture() {
        let timer = DispatchWorkItem { [weak self] in
            guard let self = self, !self.teardownStarted else { return }
            let msg: String
            if self.pendingSuccessPayload != nil && !self.streamStartCompleted {
                msg = "Capture timed out waiting for startCapture completion handler after frame arrived"
            } else if self.streamStartCalled && !self.streamStartCompleted {
                msg = "Capture timed out waiting for startCapture completion handler"
            } else {
                msg = "Capture timed out waiting for complete frame"
            }
            self.finishError(
                msg,
                permissionDenied: false,
                shouldStopStream: self.stream != nil && self.streamStartCalled
            )
        }
        timeoutWorkItem = timer
        DispatchQueue.main.asyncAfter(deadline: .now() + 12.0, execute: timer)

        guard anchorWindowID != 0 else {
            finishError("Anchor panel was not created", permissionDenied: false)
            return
        }

        waitForAnchorAndStartStream(deadline: Date().addingTimeInterval(3.0), attempts: 0)
    }

    private func waitForAnchorAndStartStream(deadline: Date, attempts: Int) {
        let attempt = attempts + 1
        SCShareableContent.getExcludingDesktopWindows(
            false,
            onScreenWindowsOnly: true
        ) { [weak self] content, error in
            DispatchQueue.main.async {
                guard let self = self, !self.teardownStarted else { return }
                if let error = error {
                    let nsErr = error as NSError
                    let denied = Self.isPermissionDenied(nsErr)
                    self.finishError(
                        "SCShareableContent failed: \(nsErr.domain) (\(nsErr.code)) \(nsErr.localizedDescription)",
                        permissionDenied: denied
                    )
                    return
                }
                guard let content = content else {
                    self.finishError("SCShareableContent returned nil", permissionDenied: false)
                    return
                }

                let mainDisplayId = CGMainDisplayID()
                guard let targetDisplay = content.displays.first(where: {
                    $0.displayID == mainDisplayId
                }) ?? content.displays.first else {
                    self.finishError("No SCDisplay found", permissionDenied: false)
                    return
                }

                let bundleId = Bundle.main.bundleIdentifier ?? "org.pandashot.t00-capture-trial"
                let anchorListed = content.windows.contains { $0.windowID == self.anchorWindowID }
                let ownApps = content.applications.filter {
                    $0.bundleIdentifier == bundleId
                }
                let overlayListed: Bool
                if self.options.showWindow {
                    if let ov = self.overlayWindow {
                        let ovId = CGWindowID(ov.windowNumber)
                        overlayListed = content.windows.contains { $0.windowID == ovId }
                    } else {
                        overlayListed = false
                    }
                } else {
                    overlayListed = true
                }

                if !(anchorListed && !ownApps.isEmpty && overlayListed) {
                    if Date() < deadline {
                        DispatchQueue.main.asyncAfter(deadline: .now() + 0.08) { [weak self] in
                            guard let self = self, !self.teardownStarted else { return }
                            self.waitForAnchorAndStartStream(deadline: deadline, attempts: attempt)
                        }
                        return
                    }
                    self.finishError(
                        "Anchor panel (window_id=\(self.anchorWindowID)) not listed by ScreenCaptureKit after \(attempt) attempts (anchor_listed=\(anchorListed), own_apps=\(ownApps.count), overlay_listed=\(overlayListed)); refusing to capture.",
                        permissionDenied: false
                    )
                    return
                }

                let ownWindowCount = content.windows.filter {
                    $0.owningApplication?.bundleIdentifier == bundleId
                }.count

                let filter = SCContentFilter(
                    display: targetDisplay,
                    excludingApplications: ownApps,
                    exceptingWindows: []
                )

                let config = SCStreamConfiguration()
                if let mode = CGDisplayCopyDisplayMode(targetDisplay.displayID) {
                    config.width = mode.pixelWidth
                    config.height = mode.pixelHeight
                } else {
                    config.width = Int(targetDisplay.width)
                    config.height = Int(targetDisplay.height)
                }
                config.pixelFormat = kCVPixelFormatType_32BGRA
                config.showsCursor = false
                config.scalesToFit = false
                config.queueDepth = 3
                // Leave colorSpaceName unset so macOS 13 uses the display's exact profile.

                let displayIcc = CGDisplayCopyColorSpace(targetDisplay.displayID).copyICCData() as Data?
                let queue = DispatchQueue(label: "org.pandashot.t00.capture", qos: .userInitiated)
                let anchorIdSnapshot = self.anchorWindowID

                let output = SingleFrameOutput { [weak self] result in
                    guard let self = self else { return }
                    switch result {
                    case .failure(let err):
                        let nsErr = err as NSError
                        self.finishError(
                            "Stream error: \(nsErr.domain) (\(nsErr.code)) \(nsErr.localizedDescription)",
                            permissionDenied: Self.isPermissionDenied(nsErr),
                            shouldStopStream: false
                        )
                    case .success(let (bgraData, w, h, frameIcc, frameIccSource, fmt)):
                        self.savePngAndFinish(
                            bgraData: bgraData,
                            width: w,
                            height: h,
                            frameIcc: frameIcc,
                            frameIccSource: frameIccSource,
                            displayIcc: displayIcc,
                            pixelFormat: fmt,
                            anchorWindowId: Int(anchorIdSnapshot),
                            anchorPollAttempts: attempt,
                            excludedAppCount: ownApps.count,
                            excludedWindowCount: ownWindowCount,
                            bundleId: bundleId
                        )
                    }
                }
                let stream = SCStream(filter: filter, configuration: config, delegate: output)

                self.stream = stream
                self.output = output

                do {
                    try stream.addStreamOutput(output, type: .screen, sampleHandlerQueue: queue)
                } catch {
                    self.finishError(
                        "addStreamOutput failed: \(error.localizedDescription)",
                        permissionDenied: false,
                        shouldStopStream: false
                    )
                    return
                }

                self.streamStartCalled = true
                stream.startCapture { [weak self] startErr in
                    DispatchQueue.main.async {
                        guard let self = self, !self.teardownStarted else { return }
                        if let startErr = startErr {
                            let nsErr = startErr as NSError
                            self.finishError(
                                "startCapture failed: \(nsErr.domain) (\(nsErr.code)) \(nsErr.localizedDescription)",
                                permissionDenied: Self.isPermissionDenied(nsErr),
                                shouldStopStream: false
                            )
                            return
                        }
                        self.streamStartCompleted = true
                        if let payload = self.pendingSuccessPayload {
                            self.pendingSuccessPayload = nil
                            self.beginTeardown(payload: payload, shouldStopStream: true)
                        }
                    }
                }
            }
        }
    }

    private func savePngAndFinish(
        bgraData: Data,
        width: Int,
        height: Int,
        frameIcc: Data?,
        frameIccSource: String,
        displayIcc: Data?,
        pixelFormat: Int,
        anchorWindowId: Int,
        anchorPollAttempts: Int,
        excludedAppCount: Int,
        excludedWindowCount: Int,
        bundleId: String
    ) {
        let iccSource: String
        let chosenIcc: Data?
        if let fIcc = frameIcc, !fIcc.isEmpty {
            chosenIcc = fIcc
            iccSource = frameIccSource
        } else if let dIcc = displayIcc, !dIcc.isEmpty {
            chosenIcc = dIcc
            iccSource = "CGDisplayCopyColorSpace"
        } else {
            chosenIcc = nil
            iccSource = "none"
        }

        guard let iccData = chosenIcc,
              let colorSpace = CGColorSpace(iccData: iccData as CFData) else {
            finishError(
                "Could not build CGColorSpace from ICC data",
                permissionDenied: false,
                shouldStopStream: true
            )
            return
        }

        guard let provider = CGDataProvider(data: bgraData as CFData) else {
            finishError(
                "Could not create CGDataProvider",
                permissionDenied: false,
                shouldStopStream: true
            )
            return
        }

        let bitmapInfo = CGBitmapInfo(
            rawValue: CGBitmapInfo.byteOrder32Little.rawValue
                | CGImageAlphaInfo.noneSkipFirst.rawValue
        )
        guard let cgImage = CGImage(
            width: width,
            height: height,
            bitsPerComponent: 8,
            bitsPerPixel: 32,
            bytesPerRow: width * 4,
            space: colorSpace,
            bitmapInfo: bitmapInfo,
            provider: provider,
            decode: nil,
            shouldInterpolate: false,
            intent: .defaultIntent
        ) else {
            finishError(
                "Could not create CGImage",
                permissionDenied: false,
                shouldStopStream: true
            )
            return
        }

        let outURL = URL(fileURLWithPath: options.outPath)
        try? FileManager.default.createDirectory(
            at: outURL.deletingLastPathComponent(),
            withIntermediateDirectories: true
        )
        guard let dest = CGImageDestinationCreateWithURL(
            outURL as CFURL,
            UTType.png.identifier as CFString,
            1,
            nil
        ) else {
            finishError(
                "Could not create CGImageDestination",
                permissionDenied: false,
                shouldStopStream: true
            )
            return
        }
        CGImageDestinationAddImage(dest, cgImage, nil)
        guard CGImageDestinationFinalize(dest) else {
            finishError(
                "CGImageDestinationFinalize failed",
                permissionDenied: false,
                shouldStopStream: true
            )
            return
        }

        let iccMatchesDisplay = (frameIcc != nil && displayIcc != nil && frameIcc == displayIcc)
        let payload: [String: Any] = [
            "ok": true,
            "permission_denied": false,
            "width": width,
            "height": height,
            "pixel_format": pixelFormat,
            "icc_source": iccSource,
            "frame_icc_source": frameIccSource,
            "icc_bytes": iccData.count,
            "frame_icc_bytes": frameIcc?.count ?? 0,
            "display_icc_bytes": displayIcc?.count ?? 0,
            "icc_matches_display": iccMatchesDisplay,
            "anchor_window_id": anchorWindowId,
            "anchor_listed": true,
            "anchor_poll_attempts": anchorPollAttempts,
            "excluded_app_count": excludedAppCount,
            "excluded_window_count": excludedWindowCount,
            "bundle_id": bundleId,
            "build_stamp": kBuildStamp,
        ]
        DispatchQueue.main.async {
            guard !self.teardownStarted else { return }
            if self.streamStartCompleted {
                self.waitedForStartHandler = false
                self.beginTeardown(payload: payload, shouldStopStream: true)
            } else {
                self.waitedForStartHandler = true
                self.pendingSuccessPayload = payload
                // Keep the 12 s timer running until startCapture completion returns.
            }
        }
    }

    private func finishError(
        _ message: String,
        permissionDenied: Bool,
        shouldStopStream: Bool = false
    ) {
        let payload: [String: Any] = [
            "ok": false,
            "permission_denied": permissionDenied,
            "error": message,
            "build_stamp": kBuildStamp,
        ]
        DispatchQueue.main.async {
            self.beginTeardown(payload: payload, shouldStopStream: shouldStopStream)
        }
    }

    private func beginTeardown(payload basePayload: [String: Any], shouldStopStream: Bool) {
        if self.teardownStarted { return }
        self.teardownStarted = true
        self.timeoutWorkItem?.cancel()
        self.timeoutWorkItem = nil

        guard shouldStopStream, let activeStream = self.stream else {
            finalizeAndExit(
                basePayload: basePayload,
                stopCalled: false,
                stopTimedOut: false,
                stopError: nil,
                stopMs: 0.0
            )
            return
        }

        // Keep self.stream alive until stopCapture's completion handler runs.
        let stopStartNs = DispatchTime.now().uptimeNanoseconds
        let stopTimer = DispatchWorkItem { [weak self] in
            guard let self = self else { return }
            let elapsedNs = DispatchTime.now().uptimeNanoseconds - stopStartNs
            let stopMs = ((Double(elapsedNs) / 1_000_000.0) * 100.0).rounded() / 100.0
            // Do not nil self.stream on timeout; let the process exit.
            self.finalizeAndExit(
                basePayload: basePayload,
                stopCalled: true,
                stopTimedOut: true,
                stopError: nil,
                stopMs: stopMs
            )
        }
        self.stopTimeoutWorkItem = stopTimer
        DispatchQueue.main.asyncAfter(deadline: .now() + 1.5, execute: stopTimer)

        activeStream.stopCapture { [weak self] stopErr in
            DispatchQueue.main.async {
                guard let self = self else { return }
                let elapsedNs = DispatchTime.now().uptimeNanoseconds - stopStartNs
                let stopMs = ((Double(elapsedNs) / 1_000_000.0) * 100.0).rounded() / 100.0
                let errStr: String?
                if let stopErr = stopErr {
                    let nsErr = stopErr as NSError
                    errStr = "\(nsErr.domain) (\(nsErr.code)) \(nsErr.localizedDescription)"
                } else {
                    errStr = nil
                }
                self.stream = nil
                self.output = nil
                self.finalizeAndExit(
                    basePayload: basePayload,
                    stopCalled: true,
                    stopTimedOut: false,
                    stopError: errStr,
                    stopMs: stopMs
                )
            }
        }
    }

    private func finalizeAndExit(
        basePayload: [String: Any],
        stopCalled: Bool,
        stopTimedOut: Bool,
        stopError: String?,
        stopMs: Double
    ) {
        if self.hasExited { return }
        self.hasExited = true
        self.stopTimeoutWorkItem?.cancel()
        self.stopTimeoutWorkItem = nil

        var payload = basePayload
        payload["stop_timed_out"] = stopTimedOut
        payload["stop_error"] = stopError ?? NSNull()
        payload["stop_ms"] = stopMs
        payload["waited_for_start_handler"] = self.waitedForStartHandler

        writeStatus(options.statusPath, payload: payload)

        let formatter = ISO8601DateFormatter()
        formatter.formatOptions = [.withInternetDateTime, .withFractionalSeconds]
        let logEntry: [String: Any] = [
            "timestamp_utc": formatter.string(from: Date()),
            "pid": Int(ProcessInfo.processInfo.processIdentifier),
            "build_stamp": kBuildStamp,
            "ok": (payload["ok"] as? Bool) ?? false,
            "show_window": options.showWindow,
            "stop_called": stopCalled,
            "stop_timed_out": stopTimedOut,
            "stop_error": stopError ?? NSNull(),
            "stop_ms": stopMs,
            "waited_for_start_handler": self.waitedForStartHandler,
            "error": (payload["error"] as? String) ?? NSNull(),
        ]
        appendStopLog(entry: logEntry)

        overlayWindow?.orderOut(nil)
        anchorPanel?.orderOut(nil)
        DispatchQueue.main.async {
            NSApp.terminate(nil)
        }
    }

    private static func isPermissionDenied(_ error: NSError) -> Bool {
        if error.domain == SCStreamErrorDomain &&
            error.code == SCStreamError.Code.userDeclined.rawValue {
            return true
        }
        let lower = error.localizedDescription.lowercased()
        return lower.contains("declined") || lower.contains("permission")
            || lower.contains("tcc") || lower.contains("not authorized")
    }
}

@main
struct CaptureTrialMain {
    static func main() {
        let opts = parseOptions()
        let app = NSApplication.shared
        app.setActivationPolicy(.accessory)
        let delegate = CaptureAppDelegate(options: opts)
        app.delegate = delegate
        withExtendedLifetime(delegate) {
            app.run()
        }
    }
}
