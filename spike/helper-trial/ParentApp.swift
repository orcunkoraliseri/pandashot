import AppKit
import CoreGraphics
import CoreMedia
import CoreVideo
import Foundation
import ImageIO
import ScreenCaptureKit
import UniformTypeIdentifiers

func nowLocalTimestamp() -> String {
    let fmt = DateFormatter()
    fmt.locale = Locale(identifier: "en_US_POSIX")
    fmt.dateFormat = "yyyy-MM-dd HH:mm:ss.SSS"
    return fmt.string(from: Date())
}

func nowEpochMs() -> Double {
    return (Date().timeIntervalSince1970 * 1000.0).rounded()
}

func writeJsonAtomic(_ path: URL, payload: [String: Any]) {
    guard let data = try? JSONSerialization.data(
        withJSONObject: payload,
        options: [.prettyPrinted, .sortedKeys]
    ) else { return }
    let tmp = path.appendingPathExtension("tmp-\(getpid())")
    try? data.write(to: tmp, options: [])
    _ = rename(tmp.path, path.path)
}

final class NonActivatingPanel: NSPanel {
    override var canBecomeKey: Bool { false }
    override var canBecomeMain: Bool { false }
}

final class ColoredPanelView: NSView {
    override func draw(_ dirtyRect: NSRect) {
        guard let ctx = NSGraphicsContext.current?.cgContext else { return }
        let displayCs = CGDisplayCopyColorSpace(CGMainDisplayID())
        let components: [CGFloat] = [235.0 / 255.0, 50.0 / 255.0, 245.0 / 255.0, 1.0]
        if let color = CGColor(colorSpace: displayCs, components: components) {
            ctx.setFillColor(color)
        } else {
            ctx.setFillColor(NSColor.magenta.cgColor)
        }
        ctx.fill(bounds)
    }
}

final class ParentSingleFrameOutput: NSObject, SCStreamOutput, SCStreamDelegate {
    private let lock = NSLock()
    private var finished = false
    private let onComplete: (Result<(Data, Int, Int, Data?, String), Error>) -> Void

    init(onComplete: @escaping (Result<(Data, Int, Int, Data?, String), Error>) -> Void) {
        self.onComplete = onComplete
    }

    private func completeOnce(_ result: Result<(Data, Int, Int, Data?, String), Error>) {
        lock.lock()
        if finished { lock.unlock(); return }
        finished = true
        lock.unlock()
        onComplete(result)
    }

    func stream(
        _ stream: SCStream,
        didOutputSampleBuffer sampleBuffer: CMSampleBuffer,
        of type: SCStreamOutputType
    ) {
        guard type == .screen, CMSampleBufferIsValid(sampleBuffer) else { return }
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
        guard let pb = CMSampleBufferGetImageBuffer(sampleBuffer) else { return }
        CVPixelBufferLockBaseAddress(pb, .readOnly)
        defer { CVPixelBufferUnlockBaseAddress(pb, .readOnly) }
        let w = CVPixelBufferGetWidth(pb)
        let h = CVPixelBufferGetHeight(pb)
        let srcBpr = CVPixelBufferGetBytesPerRow(pb)
        let dstBpr = w * 4
        guard let base = CVPixelBufferGetBaseAddress(pb) else {
            completeOnce(.failure(NSError(domain: "ParentDirect", code: 1)))
            return
        }
        var data = Data(count: dstBpr * h)
        data.withUnsafeMutableBytes { raw in
            guard let dst = raw.baseAddress else { return }
            for row in 0..<h {
                memcpy(dst.advanced(by: row * dstBpr), base.advanced(by: row * srcBpr), dstBpr)
            }
        }
        var icc: Data?
        var src = "none"
        if let attached = CVBufferCopyAttachment(pb, kCVImageBufferICCProfileKey, nil),
           CFGetTypeID(attached) == CFDataGetTypeID() {
            let d = (attached as! CFData) as Data
            if !d.isEmpty { icc = d; src = "kCVImageBufferICCProfileKey" }
        }
        if icc == nil,
           let csAtt = CVBufferCopyAttachment(pb, kCVImageBufferCGColorSpaceKey, nil),
           CFGetTypeID(csAtt) == CGColorSpace.typeID,
           let d = (csAtt as! CGColorSpace).copyICCData() as Data?, !d.isEmpty {
            icc = d
            src = "kCVImageBufferCGColorSpaceKey"
        }
        completeOnce(.success((data, w, h, icc, src)))
    }

    func stream(_ stream: SCStream, didStopWithError error: Error) {
        completeOnce(.failure(error))
    }
}

final class ParentAppDelegate: NSObject, NSApplicationDelegate {
    let controlDir: URL
    var panel: NonActivatingPanel?
    var panelVisible = false
    var pollTimer: DispatchSourceTimer?
    var handlingCommand = false

    // Direct-capture fallback diagnostic state (used only if helper lacks permission).
    var directStream: SCStream?
    var directOutput: ParentSingleFrameOutput?

    init(controlDir: URL) {
        self.controlDir = controlDir
    }

    private func mainScreen() -> NSScreen? {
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

    private func ensurePanel() -> NonActivatingPanel {
        if let existing = panel { return existing }
        let sf = mainScreen()?.frame ?? NSRect(x: 0, y: 0, width: 1280, height: 800)
        let w: CGFloat = 240
        let h: CGFloat = 140
        let frame = NSRect(
            x: (sf.origin.x + (sf.width - w) / 2.0).rounded(),
            y: (sf.origin.y + (sf.height - h) / 2.0).rounded(),
            width: w,
            height: h
        )
        let p = NonActivatingPanel(
            contentRect: frame,
            styleMask: [.borderless, .nonactivatingPanel],
            backing: .buffered,
            defer: false
        )
        p.isFloatingPanel = true
        p.hidesOnDeactivate = false
        p.isOpaque = true
        p.hasShadow = false
        p.level = NSWindow.Level(
            rawValue: Int(CGWindowLevelForKey(.mainMenuWindow)) + 150
        )
        p.collectionBehavior = [.canJoinAllSpaces, .fullScreenAuxiliary, .stationary, .ignoresCycle]
        p.contentView = ColoredPanelView(frame: NSRect(origin: .zero, size: frame.size))
        self.panel = p
        return p
    }

    func applicationDidFinishLaunching(_ notification: Notification) {
        try? FileManager.default.createDirectory(at: controlDir, withIntermediateDirectories: true)
        let p = ensurePanel()
        p.orderFrontRegardless()
        p.display()
        panelVisible = true

        writeJsonAtomic(controlDir.appendingPathComponent("parent_ready.json"), payload: [
            "pid": Int(getpid()),
            "bundle_id": Bundle.main.bundleIdentifier ?? "",
            "panel_window_id": p.windowNumber,
            "panel_visible": panelVisible,
            "build_stamp": kBuildStamp,
        ])

        let timer = DispatchSource.makeTimerSource(queue: .main)
        timer.schedule(deadline: .now() + 0.05, repeating: 0.05)
        timer.setEventHandler { [weak self] in
            self?.pollCommands()
        }
        timer.resume()
        self.pollTimer = timer
    }

    private func pollCommands() {
        guard !handlingCommand else { return }
        guard let entries = try? FileManager.default.contentsOfDirectory(
            at: controlDir,
            includingPropertiesForKeys: nil
        ) else { return }
        let cmdFiles = entries
            .filter { $0.lastPathComponent.hasPrefix("cmd_") && $0.pathExtension == "json" }
            .sorted { $0.lastPathComponent < $1.lastPathComponent }
        guard let cmdUrl = cmdFiles.first else { return }
        guard let data = try? Data(contentsOf: cmdUrl),
              let obj = (try? JSONSerialization.jsonObject(with: data)) as? [String: Any]
        else { return }
        try? FileManager.default.removeItem(at: cmdUrl)

        let name = cmdUrl.deletingPathExtension().lastPathComponent
        let suffix = String(name.dropFirst(4))
        let respUrl = controlDir.appendingPathComponent("resp_\(suffix).json")
        let action = (obj["action"] as? String) ?? ""

        handlingCommand = true
        switch action {
        case "hide_panel":
            if let p = panel { p.orderOut(nil) }
            panelVisible = false
            reply(respUrl, ["ok": true, "panel_visible": false, "panel_window_id": panel?.windowNumber ?? 0])
        case "show_panel":
            let p = ensurePanel()
            p.orderFrontRegardless()
            p.display()
            panelVisible = true
            reply(respUrl, ["ok": true, "panel_visible": true, "panel_window_id": p.windowNumber])
        case "capture":
            let outPng = (obj["out_png"] as? String) ?? ""
            let mode = (obj["mode"] as? String) ?? "normal"
            let expectPanel = (obj["expect_panel"] as? Bool) ?? panelVisible
            runHelperCapture(outPng: outPng, mode: mode, expectPanel: expectPanel, respUrl: respUrl)
        case "direct_capture":
            let outPng = (obj["out_png"] as? String) ?? ""
            runDirectCaptureProbe(outPng: outPng, respUrl: respUrl)
        case "quit":
            reply(respUrl, ["ok": true, "quitting": true])
            DispatchQueue.main.asyncAfter(deadline: .now() + 0.05) {
                NSApp.terminate(nil)
            }
        default:
            reply(respUrl, ["ok": false, "error": "Unknown action: \(action)"])
        }
    }

    private func reply(_ respUrl: URL, _ payload: [String: Any]) {
        writeJsonAtomic(respUrl, payload: payload)
        handlingCommand = false
    }

    private func runHelperCapture(
        outPng: String,
        mode: String,
        expectPanel: Bool,
        respUrl: URL
    ) {
        let helperUrl = Bundle.main.bundleURL
            .appendingPathComponent("Contents/MacOS/pandashot-helper-trial-worker")
        let statusUrl = controlDir.appendingPathComponent("helper_status_\(UUID().uuidString).json")
        let bundleId = Bundle.main.bundleIdentifier ?? "org.pandashot.t00-helper-trial"

        var args = [
            "--exclude-bundle-id", bundleId,
            "--out", outPng,
            "--status", statusUrl.path,
            "--mode", mode,
        ]
        if expectPanel, let p = panel, p.windowNumber > 0 {
            args.append(contentsOf: ["--expect-window-id", "\(p.windowNumber)"])
        }

        let proc = Process()
        proc.executableURL = helperUrl
        proc.arguments = args

        let stdoutPipe = Pipe()
        let stderrPipe = Pipe()
        proc.standardOutput = stdoutPipe
        proc.standardError = stderrPipe

        let stateLock = NSLock()
        var stdoutBuf = ""
        var stderrBuf = ""
        var gotImageReady = false
        var imageReadyLocal = ""
        var imageReadyEpochMs: Double = 0
        var forceEnded = false
        var forceReason = ""
        var exited = false
        var launchTimer: DispatchWorkItem?
        var readyTimer: DispatchWorkItem?

        let launchLocal = nowLocalTimestamp()
        let launchEpochMs = nowEpochMs()

        func terminateHelper(reason: String) {
            stateLock.lock()
            if exited || forceEnded { stateLock.unlock(); return }
            forceEnded = true
            forceReason = reason
            let pid = proc.processIdentifier
            stateLock.unlock()

            if proc.isRunning {
                kill(pid, SIGTERM)
                DispatchQueue.global().asyncAfter(deadline: .now() + 0.25) {
                    if proc.isRunning {
                        kill(pid, SIGKILL)
                    }
                }
            }
        }

        stdoutPipe.fileHandleForReading.readabilityHandler = { handle in
            let chunk = handle.availableData
            if chunk.isEmpty { return }
            guard let text = String(data: chunk, encoding: .utf8) else { return }
            var startReadyTimer = false
            stateLock.lock()
            stdoutBuf.append(text)
            if !gotImageReady && stdoutBuf.contains("IMAGE_READY") {
                gotImageReady = true
                imageReadyLocal = nowLocalTimestamp()
                imageReadyEpochMs = nowEpochMs()
                startReadyTimer = true
            }
            stateLock.unlock()

            if startReadyTimer {
                DispatchQueue.main.async {
                    launchTimer?.cancel()
                    launchTimer = nil
                    let item = DispatchWorkItem {
                        terminateHelper(reason: "5s_after_image_ready")
                    }
                    readyTimer = item
                    DispatchQueue.main.asyncAfter(deadline: .now() + 5.0, execute: item)
                }
            }
        }

        stderrPipe.fileHandleForReading.readabilityHandler = { handle in
            let chunk = handle.availableData
            if chunk.isEmpty { return }
            guard let text = String(data: chunk, encoding: .utf8) else { return }
            stateLock.lock()
            stderrBuf.append(text)
            stateLock.unlock()
        }

        let lt = DispatchWorkItem {
            terminateHelper(reason: "15s_after_launch")
        }
        launchTimer = lt
        DispatchQueue.main.asyncAfter(deadline: .now() + 15.0, execute: lt)

        proc.terminationHandler = { finishedProc in
            let exitLocal = nowLocalTimestamp()
            let exitEpochMs = nowEpochMs()
            let exitCode = finishedProc.terminationStatus
            let helperPid = finishedProc.processIdentifier

            DispatchQueue.main.async {
                launchTimer?.cancel()
                readyTimer?.cancel()
                launchTimer = nil
                readyTimer = nil

                stdoutPipe.fileHandleForReading.readabilityHandler = nil
                stderrPipe.fileHandleForReading.readabilityHandler = nil
                let remOut = stdoutPipe.fileHandleForReading.readDataToEndOfFile()
                let remErr = stderrPipe.fileHandleForReading.readDataToEndOfFile()
                try? stdoutPipe.fileHandleForReading.close()
                try? stderrPipe.fileHandleForReading.close()

                stateLock.lock()
                exited = true
                if let s = String(data: remOut, encoding: .utf8), !s.isEmpty {
                    stdoutBuf.append(s)
                    if !gotImageReady && stdoutBuf.contains("IMAGE_READY") {
                        gotImageReady = true
                        imageReadyLocal = exitLocal
                        imageReadyEpochMs = exitEpochMs
                    }
                }
                if let s = String(data: remErr, encoding: .utf8), !s.isEmpty {
                    stderrBuf.append(s)
                }
                let finalReady = gotImageReady
                let finalReadyLocal = imageReadyLocal
                let finalReadyMs = imageReadyEpochMs
                let finalForce = forceEnded
                let finalForceReason = forceReason
                let finalErr = stderrBuf
                stateLock.unlock()

                var result: [String: Any] = [
                    "parent_pid": Int(getpid()),
                    "parent_build_stamp": kBuildStamp,
                    "helper_pid": Int(helperPid),
                    "helper_exit_code": Int(exitCode),
                    "termination_reason": finishedProc.terminationReason == .exit ? "exit" : "signal",
                    "launch_local": launchLocal,
                    "launch_epoch_ms": launchEpochMs,
                    "image_ready": finalReady,
                    "image_ready_local": finalReadyLocal,
                    "image_ready_epoch_ms": finalReadyMs,
                    "helper_exit_local": exitLocal,
                    "helper_exit_epoch_ms": exitEpochMs,
                    "force_ended": finalForce,
                    "force_reason": finalForceReason,
                    "stderr": finalErr,
                    "mode": mode,
                ]

                if let stData = try? Data(contentsOf: statusUrl),
                   let stObj = (try? JSONSerialization.jsonObject(with: stData)) as? [String: Any] {
                    result["helper_status"] = stObj
                } else {
                    result["helper_status"] = NSNull()
                }
                try? FileManager.default.removeItem(at: statusUrl)

                let helperOk = ((result["helper_status"] as? [String: Any])?["ok"] as? Bool) ?? false
                result["ok"] = helperOk && finalReady
                self.reply(respUrl, result)
            }
        }

        do {
            try proc.run()
        } catch {
            launchTimer?.cancel()
            launchTimer = nil
            stdoutPipe.fileHandleForReading.readabilityHandler = nil
            stderrPipe.fileHandleForReading.readabilityHandler = nil
            reply(respUrl, [
                "ok": false,
                "error": "Failed to spawn helper: \(error.localizedDescription)",
            ])
        }
    }

    private func runDirectCaptureProbe(outPng: String, respUrl: URL) {
        SCShareableContent.getExcludingDesktopWindows(
            false,
            onScreenWindowsOnly: true
        ) { [weak self] content, err in
            DispatchQueue.main.async {
                guard let self = self else { return }
                if let err = err {
                    let ns = err as NSError
                    let denied = (ns.domain == SCStreamErrorDomain
                        && ns.code == SCStreamError.Code.userDeclined.rawValue)
                        || ns.localizedDescription.lowercased().contains("declined")
                    self.reply(respUrl, [
                        "ok": false,
                        "permission_denied": denied,
                        "error": "\(ns.domain) (\(ns.code)) \(ns.localizedDescription)",
                    ])
                    return
                }
                guard let content = content,
                      let display = content.displays.first(where: { $0.displayID == CGMainDisplayID() })
                        ?? content.displays.first else {
                    self.reply(respUrl, ["ok": false, "error": "No SCDisplay"])
                    return
                }
                let bid = Bundle.main.bundleIdentifier ?? ""
                let ownApps = content.applications.filter { $0.bundleIdentifier == bid }
                let filter = SCContentFilter(
                    display: display,
                    excludingApplications: ownApps,
                    exceptingWindows: []
                )
                let cfg = SCStreamConfiguration()
                if let m = CGDisplayCopyDisplayMode(display.displayID) {
                    cfg.width = m.pixelWidth
                    cfg.height = m.pixelHeight
                } else {
                    cfg.width = Int(display.width)
                    cfg.height = Int(display.height)
                }
                cfg.pixelFormat = kCVPixelFormatType_32BGRA
                cfg.showsCursor = false
                cfg.scalesToFit = false
                cfg.queueDepth = 3
                let dispIcc = CGDisplayCopyColorSpace(display.displayID).copyICCData() as Data?
                let out = ParentSingleFrameOutput { [weak self] res in
                    DispatchQueue.main.async {
                        guard let self = self else { return }
                        switch res {
                        case .failure(let e):
                            let ns = e as NSError
                            self.directStream = nil
                            self.directOutput = nil
                            self.reply(respUrl, ["ok": false, "error": ns.localizedDescription])
                        case .success(let (bgra, w, h, fIcc, fSrc)):
                            let chosen = (fIcc?.isEmpty == false ? fIcc : dispIcc)
                            var saved = false
                            if let icc = chosen,
                               let cs = CGColorSpace(iccData: icc as CFData),
                               let prov = CGDataProvider(data: bgra as CFData),
                               let img = CGImage(
                                   width: w, height: h, bitsPerComponent: 8, bitsPerPixel: 32,
                                   bytesPerRow: w * 4, space: cs,
                                   bitmapInfo: CGBitmapInfo(
                                       rawValue: CGBitmapInfo.byteOrder32Little.rawValue
                                           | CGImageAlphaInfo.noneSkipFirst.rawValue
                                   ),
                                   provider: prov, decode: nil, shouldInterpolate: false, intent: .defaultIntent
                               ),
                               let dst = CGImageDestinationCreateWithURL(
                                   URL(fileURLWithPath: outPng) as CFURL,
                                   UTType.png.identifier as CFString, 1, nil
                               ) {
                                CGImageDestinationAddImage(dst, img, nil)
                                saved = CGImageDestinationFinalize(dst)
                            }
                            let st = self.directStream
                            let done = {
                                self.directStream = nil
                                self.directOutput = nil
                                self.reply(respUrl, [
                                    "ok": saved,
                                    "permission_denied": false,
                                    "frame_icc_source": fSrc,
                                ])
                            }
                            if let s = st {
                                var replied = false
                                DispatchQueue.main.asyncAfter(deadline: .now() + 1.5) {
                                    if !replied { replied = true; done() }
                                }
                                s.stopCapture { _ in
                                    DispatchQueue.main.async {
                                        if !replied { replied = true; done() }
                                    }
                                }
                            } else {
                                done()
                            }
                        }
                    }
                }
                let s = SCStream(filter: filter, configuration: cfg, delegate: out)
                self.directStream = s
                self.directOutput = out
                do {
                    try s.addStreamOutput(
                        out,
                        type: .screen,
                        sampleHandlerQueue: DispatchQueue(label: "org.pandashot.helper-trial.direct")
                    )
                    s.startCapture { _ in }
                } catch {
                    self.directStream = nil
                    self.directOutput = nil
                    self.reply(respUrl, ["ok": false, "error": error.localizedDescription])
                }
            }
        }
    }
}

@main
struct ParentTrialMain {
    static func main() {
        var controlDirPath = ""
        let args = Array(CommandLine.arguments.dropFirst())
        var idx = 0
        while idx < args.count {
            if args[idx] == "--control-dir", idx + 1 < args.count {
                controlDirPath = args[idx + 1]
                idx += 2
            } else {
                idx += 1
            }
        }
        if controlDirPath.isEmpty {
            fputs("Usage: PandaShotHelperTrial --control-dir DIR\n", stderr)
            exit(1)
        }

        let app = NSApplication.shared
        app.setActivationPolicy(.accessory)
        let delegate = ParentAppDelegate(controlDir: URL(fileURLWithPath: controlDirPath))
        app.delegate = delegate
        withExtendedLifetime(delegate) {
            app.run()
        }
    }
}
