import AppKit
import CoreGraphics
import CoreMedia
import CoreVideo
import Foundation
import ImageIO
import ScreenCaptureKit
import UniformTypeIdentifiers

struct HelperOptions {
    var outPath: String = ""
    var statusPath: String = ""
    var excludeBundleId: String = ""
    var expectWindowIds: [CGWindowID] = []
    var mode: String = "normal" // normal | exit_without_stop | hang_after_ready
    var displayId: CGDirectDisplayID = CGMainDisplayID()
}

func parseHelperOptions() -> HelperOptions {
    var opts = HelperOptions()
    let args = Array(CommandLine.arguments.dropFirst())
    var idx = 0
    while idx < args.count {
        switch args[idx] {
        case "--out":
            if idx + 1 < args.count { opts.outPath = args[idx + 1]; idx += 1 }
        case "--status":
            if idx + 1 < args.count { opts.statusPath = args[idx + 1]; idx += 1 }
        case "--exclude-bundle-id":
            if idx + 1 < args.count { opts.excludeBundleId = args[idx + 1]; idx += 1 }
        case "--expect-window-id":
            if idx + 1 < args.count {
                if let raw = UInt32(args[idx + 1]), raw > 0 {
                    opts.expectWindowIds.append(CGWindowID(raw))
                }
                idx += 1
            }
        case "--mode":
            if idx + 1 < args.count { opts.mode = args[idx + 1]; idx += 1 }
        case "--display-id":
            if idx + 1 < args.count {
                if let raw = UInt32(args[idx + 1]) {
                    opts.displayId = CGDirectDisplayID(raw)
                }
                idx += 1
            }
        default:
            break
        }
        idx += 1
    }
    return opts
}

func writeJsonAtomic(_ path: String, payload: [String: Any]) {
    guard !path.isEmpty else { return }
    let url = URL(fileURLWithPath: path)
    let parent = url.deletingLastPathComponent()
    try? FileManager.default.createDirectory(at: parent, withIntermediateDirectories: true)
    guard let data = try? JSONSerialization.data(
        withJSONObject: payload,
        options: [.prettyPrinted, .sortedKeys]
    ) else { return }
    let tmpUrl = url.appendingPathExtension("tmp-\(getpid())")
    try? data.write(to: tmpUrl, options: [])
    if let fd = try? FileHandle(forWritingTo: tmpUrl) {
        try? fd.synchronize()
        try? fd.close()
    }
    _ = rename(tmpUrl.path, url.path)
}

func emitStdoutLine(_ line: String) {
    let text = line + "\n"
    text.withCString { ptr in
        _ = fputs(ptr, stdout)
        fflush(stdout)
    }
}

final class AnchorPanel: NSPanel {
    override var canBecomeKey: Bool { false }
    override var canBecomeMain: Bool { false }
}

final class HelperSingleFrameOutput: NSObject, SCStreamOutput, SCStreamDelegate {
    private let lock = NSLock()
    private var finished = false
    private let onComplete: (Result<(Data, Int, Int, Data?, String, Int), Error>) -> Void

    init(
        onComplete: @escaping (Result<(Data, Int, Int, Data?, String, Int), Error>) -> Void
    ) {
        self.onComplete = onComplete
    }

    private func completeOnce(
        _ result: Result<(Data, Int, Int, Data?, String, Int), Error>
    ) {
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
                .failure(NSError(domain: "CaptureHelper", code: 10, userInfo: [
                    NSLocalizedDescriptionKey: "Pixel buffer base address is nil",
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

final class CaptureHelperDelegate: NSObject, NSApplicationDelegate {
    let options: HelperOptions
    var anchorPanel: AnchorPanel?
    var anchorWindowID: CGWindowID = 0
    var stream: SCStream?
    var output: HelperSingleFrameOutput?
    var timeoutWorkItem: DispatchWorkItem?
    var stopTimeoutWorkItem: DispatchWorkItem?
    var streamStartCompleted = false
    var pendingSuccessPayload: [String: Any]?
    var waitedForStartHandler = false
    var teardownStarted = false
    var hasExited = false

    init(options: HelperOptions) {
        self.options = options
    }

    private func screenForDisplay(_ displayId: CGDirectDisplayID) -> NSScreen? {
        for screen in NSScreen.screens {
            if let num = screen.deviceDescription[
                NSDeviceDescriptionKey("NSScreenNumber")
            ] as? NSNumber, CGDirectDisplayID(num.uint32Value) == displayId {
                return screen
            }
        }
        return NSScreen.main ?? NSScreen.screens.first
    }

    private func createAnchorPanel() -> Bool {
        guard let screen = screenForDisplay(options.displayId) else {
            finishError("No screen found for anchor panel", permissionDenied: false)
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
        panel.level = NSWindow.Level(
            rawValue: Int(CGWindowLevelForKey(.mainMenuWindow)) + 100
        )
        panel.collectionBehavior = [.canJoinAllSpaces, .fullScreenAuxiliary, .stationary]
        panel.orderFrontRegardless()
        panel.display()

        let winId = panel.windowNumber
        if winId <= 0 {
            finishError("Failed to allocate anchor window ID", permissionDenied: false)
            return false
        }
        self.anchorPanel = panel
        self.anchorWindowID = CGWindowID(winId)
        return true
    }

    func applicationDidFinishLaunching(_ notification: Notification) {
        guard !options.outPath.isEmpty else {
            finishError("Missing --out argument", permissionDenied: false)
            return
        }

        let timer = DispatchWorkItem { [weak self] in
            guard let self = self, !self.teardownStarted else { return }
            let msg: String
            if self.pendingSuccessPayload != nil {
                msg = "Helper timed out waiting for startCapture completion after frame"
            } else {
                msg = "Helper capture timed out after 12 seconds"
            }
            self.finishError(
                msg,
                permissionDenied: false,
                shouldStopStream: self.stream != nil
            )
        }
        self.timeoutWorkItem = timer
        DispatchQueue.main.asyncAfter(deadline: .now() + 12.0, execute: timer)

        guard createAnchorPanel() else { return }
        waitForWindowsAndStart(deadline: Date().addingTimeInterval(3.0), attempts: 0)
    }

    private func waitForWindowsAndStart(deadline: Date, attempts: Int) {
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
                        "SCShareableContent failed: \(nsErr.domain) (\(nsErr.code)) "
                            + nsErr.localizedDescription,
                        permissionDenied: denied
                    )
                    return
                }
                guard let content = content else {
                    self.finishError("SCShareableContent returned nil", permissionDenied: false)
                    return
                }

                guard let targetDisplay = content.displays.first(where: {
                    $0.displayID == self.options.displayId
                }) ?? content.displays.first else {
                    self.finishError("No SCDisplay found", permissionDenied: false)
                    return
                }

                let myPid = ProcessInfo.processInfo.processIdentifier
                let excludeBid = self.options.excludeBundleId
                let anchorListed = content.windows.contains {
                    $0.windowID == self.anchorWindowID
                }

                var missingExpectedIds: [CGWindowID] = []
                for wid in self.options.expectWindowIds {
                    if !content.windows.contains(where: { $0.windowID == wid }) {
                        missingExpectedIds.append(wid)
                    }
                }

                // Exclude helper itself + parent/PandaShot bundle + owner of expected windows.
                var expectedOwnerPids = Set<pid_t>()
                for win in content.windows where self.options.expectWindowIds.contains(win.windowID) {
                    if let owner = win.owningApplication {
                        expectedOwnerPids.insert(owner.processID)
                    }
                }
                let excludedApps = content.applications.filter { app in
                    if app.processID == myPid { return true }
                    if !excludeBid.isEmpty && app.bundleIdentifier == excludeBid { return true }
                    if expectedOwnerPids.contains(app.processID) { return true }
                    return false
                }
                let excludedPidSet = Set(excludedApps.map { $0.processID })
                let helperAppListed = excludedPidSet.contains(myPid)
                let allExpectedOwnersExcluded = expectedOwnerPids.isSubset(of: excludedPidSet)
                let allOwnWindowsExcluded = content.windows.allSatisfy { win in
                    guard let owner = win.owningApplication else { return true }
                    let isOwn = owner.processID == myPid
                        || (!excludeBid.isEmpty && owner.bundleIdentifier == excludeBid)
                    return !isOwn || excludedPidSet.contains(owner.processID)
                }

                if !(anchorListed && helperAppListed && missingExpectedIds.isEmpty
                     && allExpectedOwnersExcluded && allOwnWindowsExcluded) {
                    if Date() < deadline {
                        DispatchQueue.main.asyncAfter(deadline: .now() + 0.08) { [weak self] in
                            guard let self = self, !self.teardownStarted else { return }
                            self.waitForWindowsAndStart(deadline: deadline, attempts: attempt)
                        }
                        return
                    }
                    self.finishError(
                        "Required windows not listed/excluded by ScreenCaptureKit after "
                            + "\(attempt) attempts (anchor_listed=\(anchorListed), "
                            + "helper_app_listed=\(helperAppListed), "
                            + "missing_expected=\(missingExpectedIds), "
                            + "all_expected_excluded=\(allExpectedOwnersExcluded), "
                            + "all_own_excluded=\(allOwnWindowsExcluded)); refusing to capture.",
                        permissionDenied: false
                    )
                    return
                }

                let excludedWindowCount = content.windows.filter { win in
                    guard let owner = win.owningApplication else { return false }
                    return excludedPidSet.contains(owner.processID)
                }.count

                let filter = SCContentFilter(
                    display: targetDisplay,
                    excludingApplications: excludedApps,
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

                let displayIcc = CGDisplayCopyColorSpace(targetDisplay.displayID).copyICCData() as Data?
                let queue = DispatchQueue(label: "org.pandashot.helper-trial.capture", qos: .userInitiated)
                let anchorIdSnapshot = self.anchorWindowID

                let output = HelperSingleFrameOutput { [weak self] result in
                    guard let self = self else { return }
                    switch result {
                    case .failure(let err):
                        let nsErr = err as NSError
                        self.finishError(
                            "Stream error: \(nsErr.domain) (\(nsErr.code)) "
                                + nsErr.localizedDescription,
                            permissionDenied: Self.isPermissionDenied(nsErr),
                            shouldStopStream: false
                        )
                    case .success(let (bgraData, w, h, frameIcc, frameIccSource, fmt)):
                        self.savePngAndSignalReady(
                            bgraData: bgraData,
                            width: w,
                            height: h,
                            frameIcc: frameIcc,
                            frameIccSource: frameIccSource,
                            displayIcc: displayIcc,
                            pixelFormat: fmt,
                            anchorWindowId: Int(anchorIdSnapshot),
                            anchorPollAttempts: attempt,
                            excludedAppCount: excludedApps.count,
                            excludedWindowCount: excludedWindowCount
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
                        permissionDenied: false
                    )
                    return
                }

                stream.startCapture { [weak self] startErr in
                    DispatchQueue.main.async {
                        guard let self = self, !self.teardownStarted else { return }
                        if let startErr = startErr {
                            let nsErr = startErr as NSError
                            self.finishError(
                                "startCapture failed: \(nsErr.domain) (\(nsErr.code)) "
                                    + nsErr.localizedDescription,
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

    private func savePngAndSignalReady(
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
        excludedWindowCount: Int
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
        let parent = outURL.deletingLastPathComponent()
        try? FileManager.default.createDirectory(at: parent, withIntermediateDirectories: true)
        let tmpURL = outURL.appendingPathExtension("tmp-\(getpid())")
        guard let dest = CGImageDestinationCreateWithURL(
            tmpURL as CFURL,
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
            try? FileManager.default.removeItem(at: tmpURL)
            finishError(
                "CGImageDestinationFinalize failed",
                permissionDenied: false,
                shouldStopStream: true
            )
            return
        }
        if let fd = try? FileHandle(forWritingTo: tmpURL) {
            try? fd.synchronize()
            try? fd.close()
        }
        if rename(tmpURL.path, outURL.path) != 0 {
            try? FileManager.default.removeItem(at: tmpURL)
            finishError(
                "Failed to atomically move PNG to output path",
                permissionDenied: false,
                shouldStopStream: true
            )
            return
        }

        let iccMatchesDisplay = (frameIcc != nil && displayIcc != nil && frameIcc == displayIcc)
        var payload: [String: Any] = [
            "ok": true,
            "permission_denied": false,
            "mode": options.mode,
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
            "expected_window_ids": options.expectWindowIds.map { Int($0) },
            "helper_pid": Int(getpid()),
            "build_stamp": kBuildStamp,
        ]

        // Save image complete -> report IMAGE_READY immediately.
        emitStdoutLine("IMAGE_READY")

        if options.mode == "exit_without_stop" {
            payload["stop_called"] = false
            payload["stop_timed_out"] = false
            payload["stop_error"] = NSNull()
            payload["stop_ms"] = 0.0
            payload["exited_without_stop"] = true
            writeJsonAtomic(options.statusPath, payload: payload)
            fflush(stdout)
            fflush(stderr)
            _exit(0)
        }

        if options.mode == "hang_after_ready" {
            payload["stop_called"] = false
            payload["stop_timed_out"] = false
            payload["stop_error"] = NSNull()
            payload["stop_ms"] = 0.0
            payload["hanging_intentionally"] = true
            writeJsonAtomic(options.statusPath, payload: payload)
            fflush(stdout)
            fflush(stderr)
            DispatchQueue.main.async {
                self.timeoutWorkItem?.cancel()
                self.timeoutWorkItem = nil
                self.teardownStarted = true
            }
            // Deliberately hang until parent force-ends 5 s after IMAGE_READY.
            while true {
                sleep(60)
            }
        }

        DispatchQueue.main.async {
            guard !self.teardownStarted else { return }
            if self.streamStartCompleted {
                self.waitedForStartHandler = false
                self.beginTeardown(payload: payload, shouldStopStream: true)
            } else {
                self.waitedForStartHandler = true
                self.pendingSuccessPayload = payload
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
            "mode": options.mode,
            "error": message,
            "helper_pid": Int(getpid()),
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

        let stopStartNs = DispatchTime.now().uptimeNanoseconds
        let stopTimer = DispatchWorkItem { [weak self] in
            guard let self = self else { return }
            let elapsedNs = DispatchTime.now().uptimeNanoseconds - stopStartNs
            let stopMs = ((Double(elapsedNs) / 1_000_000.0) * 100.0).rounded() / 100.0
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
        payload["stop_called"] = stopCalled
        payload["stop_timed_out"] = stopTimedOut
        payload["stop_error"] = stopError ?? NSNull()
        payload["stop_ms"] = stopMs
        payload["waited_for_start_handler"] = self.waitedForStartHandler
        writeJsonAtomic(options.statusPath, payload: payload)

        anchorPanel?.orderOut(nil)
        DispatchQueue.main.async {
            NSApp.terminate(nil)
        }
    }

    private static func isPermissionDenied(_ error: NSError) -> Bool {
        if error.domain == SCStreamErrorDomain
            && error.code == SCStreamError.Code.userDeclined.rawValue {
            return true
        }
        let lower = error.localizedDescription.lowercased()
        return lower.contains("declined") || lower.contains("permission")
            || lower.contains("tcc") || lower.contains("not authorized")
    }
}

@main
struct CaptureHelperMain {
    static func main() {
        let opts = parseHelperOptions()
        let app = NSApplication.shared
        app.setActivationPolicy(.accessory)
        let delegate = CaptureHelperDelegate(options: opts)
        app.delegate = delegate
        withExtendedLifetime(delegate) {
            app.run()
        }
    }
}
