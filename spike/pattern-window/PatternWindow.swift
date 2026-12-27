import AppKit
import CoreGraphics
import Foundation

final class PatternView: NSView {
    override var isOpaque: Bool { true }
    override var isFlipped: Bool { true }

    override func draw(_ dirtyRect: NSRect) {
        let w = Int(bounds.width)
        let h = Int(bounds.height)
        guard let ctx = NSGraphicsContext.current?.cgContext else { return }

        // Background neutral gray.
        ctx.setFillColor(red: 0.14, green: 0.16, blue: 0.20, alpha: 1.0)
        ctx.fill(bounds)

        // Smooth RGB horizontal gradients (in logical points covering entire display).
        let gradTop: CGFloat = 180
        let gradHeight: CGFloat = 90
        let leftX: CGFloat = 60
        let gradWidth: CGFloat = max(100, bounds.width - 120)
        let steps = 256
        for i in 0..<steps {
            let t = CGFloat(i) / CGFloat(steps - 1)
            let x = leftX + gradWidth * CGFloat(i) / CGFloat(steps)
            let sw = gradWidth / CGFloat(steps) + 0.5
            ctx.setFillColor(red: t, green: 0.20, blue: 1.0 - t, alpha: 1.0)
            ctx.fill(CGRect(x: x, y: gradTop, width: sw, height: gradHeight))

            ctx.setFillColor(red: 0.10, green: t, blue: 0.30 + 0.70 * t, alpha: 1.0)
            ctx.fill(CGRect(x: x, y: gradTop + gradHeight + 12, width: sw, height: gradHeight))
        }

        // Solid marker rectangles away from the notch (top-left coordinates in points).
        // Drawn in the screen's own colour space so framebuffer bytes match expected values.
        ctx.saveGState()
        let displayId: CGDirectDisplayID
        if let num = window?.screen?.deviceDescription[
            NSDeviceDescriptionKey("NSScreenNumber")
        ] as? NSNumber {
            displayId = CGDirectDisplayID(num.uint32Value)
        } else {
            displayId = CGMainDisplayID()
        }
        let screenCS = window?.screen?.colorSpace?.cgColorSpace
            ?? CGDisplayCopyColorSpace(displayId)

        // Marker A: (50, 70) size 40x40 pt -> (100, 140) size 80x80 px at 2x Retina.
        if let markerAColor = CGColor(
            colorSpace: screenCS,
            components: [18.0 / 255.0, 173.0 / 255.0, 229.0 / 255.0, 1.0]
        ) {
            ctx.setFillColor(markerAColor)
            ctx.fill(CGRect(x: 50, y: 70, width: 40, height: 40))
        }

        // Marker B: (100, 70) size 40x40 pt -> (200, 140) size 80x80 px at 2x Retina.
        if let markerBColor = CGColor(
            colorSpace: screenCS,
            components: [229.0 / 255.0, 77.0 / 255.0, 18.0 / 255.0, 1.0]
        ) {
            ctx.setFillColor(markerBColor)
            ctx.fill(CGRect(x: 100, y: 70, width: 40, height: 40))
        }
        ctx.restoreGState()

        // Dark and light reference patches near the bottom.
        let patchY = bounds.height - 170
        let patchColors: [(CGFloat, CGFloat, CGFloat)] = [
            (0.0, 0.0, 0.0),
            (0.25, 0.25, 0.25),
            (0.50, 0.50, 0.50),
            (0.75, 0.75, 0.75),
            (1.0, 1.0, 1.0),
            (1.0, 0.0, 0.0),
            (0.0, 1.0, 0.0),
            (0.0, 0.0, 1.0),
        ]
        for (idx, c) in patchColors.enumerated() {
            ctx.setFillColor(red: c.0, green: c.1, blue: c.2, alpha: 1.0)
            ctx.fill(CGRect(x: 60 + CGFloat(idx * 110), y: patchY, width: 96, height: 96))
        }

        // Center checkerboard (which the trial app's magenta window will cover).
        let cbSize = 16
        let cbW = 360
        let cbH = 260
        let cbX = (w - cbW) / 2
        let cbY = (h - cbH) / 2
        for yy in stride(from: cbY, to: cbY + cbH, by: cbSize) {
            for xx in stride(from: cbX, to: cbX + cbW, by: cbSize) {
                let even = (((xx - cbX) / cbSize) + ((yy - cbY) / cbSize)) % 2 == 0
                if even {
                    ctx.setFillColor(red: 0.92, green: 0.92, blue: 0.92, alpha: 1.0)
                } else {
                    ctx.setFillColor(red: 0.08, green: 0.08, blue: 0.08, alpha: 1.0)
                }
                ctx.fill(CGRect(x: xx, y: yy, width: cbSize, height: cbSize))
            }
        }

        // 1-pixel vertical and horizontal stripes (in device pixels via backing scale).
        let scale = window?.backingScaleFactor ?? 2.0
        let px = 1.0 / scale
        let stripeX: CGFloat = 60
        let stripeY: CGFloat = 410
        let stripeW: CGFloat = 240
        let stripeH: CGFloat = 180
        var offset: CGFloat = 0
        var flip = false
        while offset < stripeW {
            ctx.setFillColor(
                red: flip ? 0.95 : 0.05,
                green: flip ? 0.95 : 0.05,
                blue: flip ? 0.95 : 0.05,
                alpha: 1.0
            )
            ctx.fill(CGRect(x: stripeX + offset, y: stripeY, width: px, height: stripeH))
            offset += px
            flip.toggle()
        }

        let hStripeX: CGFloat = bounds.width - 300
        offset = 0
        flip = false
        while offset < stripeH {
            ctx.setFillColor(
                red: flip ? 0.95 : 0.05,
                green: flip ? 0.95 : 0.05,
                blue: flip ? 0.95 : 0.05,
                alpha: 1.0
            )
            ctx.fill(CGRect(x: hStripeX, y: stripeY + offset, width: stripeW, height: px))
            offset += px
            flip.toggle()
        }
    }
}

final class AppDelegate: NSObject, NSApplicationDelegate {
    var window: NSWindow?
    let readyFile: String?
    var sigtermSource: DispatchSourceSignal?

    init(readyFile: String?) {
        self.readyFile = readyFile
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

    private func isWindowOnScreen(_ windowId: Int) -> Bool {
        guard windowId > 0 else { return false }
        let opts: CGWindowListOption = [.optionOnScreenOnly]
        let info = CGWindowListCopyWindowInfo(opts, kCGNullWindowID) as? [[String: Any]] ?? []
        return info.contains {
            (($0[kCGWindowNumber as String] as? NSNumber)?.intValue ?? -1) == windowId
        }
    }

    private func waitUntilOnScreenThenSettle(frame: NSRect, deadline: Date) {
        let winId = self.window?.windowNumber ?? 0
        if isWindowOnScreen(winId) {
            DispatchQueue.main.asyncAfter(deadline: .now() + 2.0) { [weak self] in
                guard let self = self else { return }
                let currentWinId = self.window?.windowNumber ?? 0
                guard self.isWindowOnScreen(currentWinId) else {
                    fputs("ERROR: PatternWindow left on-screen window list while settling.\n", stderr)
                    exit(1)
                }
                guard let readyFile = self.readyFile else { return }
                let scale = self.window?.backingScaleFactor ?? 1.0
                let payload: [String: Any] = [
                    "window_id": currentWinId,
                    "frame_width": frame.width,
                    "frame_height": frame.height,
                    "scale": scale,
                ]
                if let data = try? JSONSerialization.data(withJSONObject: payload, options: []) {
                    try? data.write(to: URL(fileURLWithPath: readyFile), options: .atomic)
                }
            }
            return
        }
        if Date() < deadline {
            DispatchQueue.main.asyncAfter(deadline: .now() + 0.05) { [weak self] in
                self?.waitUntilOnScreenThenSettle(frame: frame, deadline: deadline)
            }
            return
        }
        fputs("ERROR: PatternWindow did not appear in on-screen window list before timeout.\n", stderr)
        exit(1)
    }

    func applicationDidFinishLaunching(_ notification: Notification) {
        signal(SIGTERM, SIG_IGN)
        let source = DispatchSource.makeSignalSource(signal: SIGTERM, queue: .main)
        source.setEventHandler {
            NSApp.terminate(nil)
        }
        source.resume()
        self.sigtermSource = source

        guard let screen = mainScreen() else {
            fputs("ERROR: No main screen found.\n", stderr)
            exit(1)
        }

        let frame = screen.frame
        let win = NSWindow(
            contentRect: frame,
            styleMask: [.borderless],
            backing: .buffered,
            defer: false
        )
        win.isOpaque = true
        win.hasShadow = false
        win.backgroundColor = .black
        win.level = NSWindow.Level(rawValue: Int(CGWindowLevelForKey(.mainMenuWindow)) + 50)
        win.collectionBehavior = [.canJoinAllSpaces, .fullScreenAuxiliary, .stationary]
        win.contentView = PatternView(frame: NSRect(origin: .zero, size: frame.size))
        win.setFrame(frame, display: true)
        win.orderFrontRegardless()
        win.display()
        self.window = win

        waitUntilOnScreenThenSettle(frame: frame, deadline: Date().addingTimeInterval(5.0))
    }
}

var readyFile: String?
var args = Array(CommandLine.arguments.dropFirst())
var idx = 0
while idx < args.count {
    if args[idx] == "--ready-file", idx + 1 < args.count {
        readyFile = args[idx + 1]
        idx += 2
    } else {
        idx += 1
    }
}

let app = NSApplication.shared
app.setActivationPolicy(.accessory)
let delegate = AppDelegate(readyFile: readyFile)
app.delegate = delegate
app.run()
