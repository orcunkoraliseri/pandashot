import AppKit
import CoreGraphics
import Foundation

// Full-screen still pattern window placed BELOW statusWindow (layer 25) so
// floating Shot Button, Toolbar, and Preview panels genuinely render on top.
final class PatternView: NSView {
    override var isOpaque: Bool { true }
    override var isFlipped: Bool { true }

    override func draw(_ dirtyRect: NSRect) {
        let w = Int(bounds.width)
        let h = Int(bounds.height)
        guard let ctx = NSGraphicsContext.current?.cgContext else { return }

        ctx.setFillColor(red: 0.14, green: 0.16, blue: 0.20, alpha: 1.0)
        ctx.fill(bounds)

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

        // Smooth RGB gradients.
        let gradTop: CGFloat = 180
        let gradHeight: CGFloat = 90
        let leftX: CGFloat = 60
        let gradWidth: CGFloat = max(100, bounds.width - 120)
        for i in 0..<256 {
            let t = CGFloat(i) / 255.0
            let x = leftX + gradWidth * CGFloat(i) / 256.0
            let sw = gradWidth / 256.0 + 0.5
            ctx.setFillColor(red: t, green: 0.20, blue: 1.0 - t, alpha: 1.0)
            ctx.fill(CGRect(x: x, y: gradTop, width: sw, height: gradHeight))
            ctx.setFillColor(red: 0.10, green: t, blue: 0.30 + 0.70 * t, alpha: 1.0)
            ctx.fill(CGRect(x: x, y: gradTop + gradHeight + 12, width: sw, height: gradHeight))
        }

        // Solid markers A and B drawn in screen's own CGColorSpace.
        if let cA = CGColor(
            colorSpace: screenCS,
            components: [18.0 / 255.0, 173.0 / 255.0, 229.0 / 255.0, 1.0]
        ) {
            ctx.setFillColor(cA)
            ctx.fill(CGRect(x: 50, y: 70, width: 40, height: 40))
        }
        if let cB = CGColor(
            colorSpace: screenCS,
            components: [229.0 / 255.0, 77.0 / 255.0, 18.0 / 255.0, 1.0]
        ) {
            ctx.setFillColor(cB)
            ctx.fill(CGRect(x: 100, y: 70, width: 40, height: 40))
        }

        // Checkerboard in lower-right area where Shot Button / Toolbar / Preview sit.
        let cbSize = 16
        for yy in stride(from: h / 2, to: h - 20, by: cbSize) {
            for xx in stride(from: w / 2, to: w - 20, by: cbSize) {
                let even = ((xx / cbSize) + (yy / cbSize)) % 2 == 0
                ctx.setFillColor(gray: even ? 0.90 : 0.12, alpha: 1.0)
                ctx.fill(CGRect(x: xx, y: yy, width: cbSize, height: cbSize))
            }
        }
    }
}

final class AppDelegate: NSObject, NSApplicationDelegate {
    var window: NSWindow?
    var menuBarCover: NSWindow?
    var sigtermSource: DispatchSourceSignal?
    let readyFile: String

    init(readyFile: String) {
        self.readyFile = readyFile
    }

    func applicationDidFinishLaunching(_ notification: Notification) {
        signal(SIGTERM, SIG_IGN)
        let src = DispatchSource.makeSignalSource(signal: SIGTERM, queue: .main)
        src.setEventHandler { NSApp.terminate(nil) }
        src.resume()
        self.sigtermSource = src

        guard let screen = NSScreen.main ?? NSScreen.screens.first else { exit(1) }
        let frame = screen.frame
        let win = NSWindow(
            contentRect: frame,
            styleMask: [.borderless],
            backing: .buffered,
            defer: false
        )
        win.isOpaque = true
        win.hasShadow = false
        // Level 24 stays strictly below floating Shot Button, Toolbar, and Preview (25).
        win.level = NSWindow.Level(rawValue: Int(CGWindowLevelForKey(.statusWindow)) - 1)
        win.collectionBehavior = [.canJoinAllSpaces, .fullScreenAuxiliary, .stationary]
        win.contentView = PatternView(frame: NSRect(origin: .zero, size: frame.size))
        win.orderFrontRegardless()
        win.display()
        self.window = win

        // Cover only the top menu bar strip (44 pt) above layer 25 so animated third-party
        // menu bar items (e.g. Google Drive) and the clock never cause false pixel diffs,
        // while keeping the entire area below completely uncovered for layer-25 panels.
        let stripH: CGFloat = 44.0
        let stripFrame = NSRect(
            x: frame.origin.x,
            y: frame.origin.y + frame.height - stripH,
            width: frame.width,
            height: stripH
        )
        let strip = NSWindow(
            contentRect: stripFrame,
            styleMask: [.borderless],
            backing: .buffered,
            defer: false
        )
        strip.isOpaque = true
        strip.hasShadow = false
        strip.backgroundColor = NSColor(srgbRed: 0.14, green: 0.16, blue: 0.20, alpha: 1.0)
        strip.level = NSWindow.Level(rawValue: Int(CGWindowLevelForKey(.mainMenuWindow)) + 50)
        strip.collectionBehavior = [.canJoinAllSpaces, .fullScreenAuxiliary, .stationary]
        strip.orderFrontRegardless()
        strip.display()
        self.menuBarCover = strip

        DispatchQueue.main.asyncAfter(deadline: .now() + 2.0) { [weak self] in
            guard let self = self, let win = self.window else { return }
            let payload: [String: Any] = [
                "window_id": win.windowNumber,
                "frame_width": frame.width,
                "frame_height": frame.height,
                "scale": win.backingScaleFactor,
            ]
            if let data = try? JSONSerialization.data(withJSONObject: payload) {
                try? data.write(to: URL(fileURLWithPath: self.readyFile), options: .atomic)
            }
        }
    }
}

@main
struct PatternLowMain {
    static func main() {
        var readyFile = ""
        let args = Array(CommandLine.arguments.dropFirst())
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
        let del = AppDelegate(readyFile: readyFile)
        app.delegate = del
        withExtendedLifetime(del) { app.run() }
    }
}
