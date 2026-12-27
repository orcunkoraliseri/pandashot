import AppKit
import CoreGraphics
import Foundation

final class NonActivatingPanel: NSPanel {
    override var canBecomeKey: Bool { false }
    override var canBecomeMain: Bool { false }
}

final class PanelAppDelegate: NSObject, NSApplicationDelegate {
    var panel: NonActivatingPanel?
    var countLabel: NSTextField?
    var clickCount = 0
    let autoCheckOut: String?

    init(autoCheckOut: String?) {
        self.autoCheckOut = autoCheckOut
    }

    func applicationDidFinishLaunching(_ notification: Notification) {
        let width: CGFloat = 250
        let height: CGFloat = 46
        let margin: CGFloat = 20
        let screenRect = NSScreen.main?.visibleFrame
            ?? NSRect(x: 0, y: 0, width: 1280, height: 720)
        let origin = NSPoint(
            x: screenRect.maxX - width - margin,
            y: screenRect.minY + margin
        )
        let frame = NSRect(origin: origin, size: NSSize(width: width, height: height))

        let panel = NonActivatingPanel(
            contentRect: frame,
            styleMask: [.borderless, .nonactivatingPanel],
            backing: .buffered,
            defer: false
        )
        panel.isFloatingPanel = true
        panel.hidesOnDeactivate = false
        panel.worksWhenModal = true
        panel.isOpaque = false
        panel.hasShadow = true
        panel.backgroundColor = .clear
        panel.level = NSWindow.Level(rawValue: Int(CGWindowLevelForKey(.statusWindow)))
        panel.collectionBehavior = [
            .canJoinAllSpaces,
            .fullScreenAuxiliary,
            .stationary,
            .ignoresCycle,
        ]

        let bg = NSView(frame: NSRect(origin: .zero, size: frame.size))
        bg.wantsLayer = true
        bg.layer?.backgroundColor = NSColor(
            srgbRed: 0.10,
            green: 0.12,
            blue: 0.16,
            alpha: 0.94
        ).cgColor
        bg.layer?.cornerRadius = 12
        bg.layer?.borderWidth = 1
        bg.layer?.borderColor = NSColor(
            srgbRed: 0.35,
            green: 0.72,
            blue: 0.98,
            alpha: 0.9
        ).cgColor

        let label = NSTextField(labelWithString: "PandaShot T00: 0")
        label.textColor = .white
        label.font = NSFont.systemFont(ofSize: 12, weight: .semibold)
        label.frame = NSRect(x: 12, y: 14, width: 112, height: 18)
        bg.addSubview(label)
        self.countLabel = label

        let clickBtn = NSButton(
            title: "+1",
            target: self,
            action: #selector(handleIncrement)
        )
        clickBtn.bezelStyle = .rounded
        clickBtn.frame = NSRect(x: 128, y: 9, width: 48, height: 28)
        bg.addSubview(clickBtn)

        let quitBtn = NSButton(
            title: "Quit",
            target: self,
            action: #selector(handleQuit)
        )
        quitBtn.bezelStyle = .rounded
        quitBtn.frame = NSRect(x: 180, y: 9, width: 58, height: 28)
        bg.addSubview(quitBtn)

        panel.contentView = bg
        panel.orderFrontRegardless()
        self.panel = panel

        if let outPath = autoCheckOut {
            DispatchQueue.main.asyncAfter(deadline: .now() + 2.0) { [weak self] in
                guard let self = self else { return }
                let winId = self.panel?.windowNumber ?? 0
                let level = self.panel?.level.rawValue ?? 0
                let payload: [String: Any] = [
                    "window_id": winId,
                    "panel_level": level,
                    "app_is_active": NSApp.isActive,
                    "bundle_id": Bundle.main.bundleIdentifier ?? "",
                ]
                if let data = try? JSONSerialization.data(
                    withJSONObject: payload,
                    options: [.prettyPrinted, .sortedKeys]
                ) {
                    let url = URL(fileURLWithPath: outPath)
                    try? FileManager.default.createDirectory(
                        at: url.deletingLastPathComponent(),
                        withIntermediateDirectories: true
                    )
                    try? data.write(to: url, options: .atomic)
                }
                NSApp.terminate(nil)
            }
        }
    }

    @objc private func handleIncrement() {
        clickCount += 1
        countLabel?.stringValue = "PandaShot T00: \(clickCount)"
    }

    @objc private func handleQuit() {
        NSApp.terminate(nil)
    }
}

var autoCheckOut: String?
let args = Array(CommandLine.arguments.dropFirst())
var idx = 0
while idx < args.count {
    if args[idx] == "--auto-check-out", idx + 1 < args.count {
        autoCheckOut = args[idx + 1]
        idx += 2
    } else {
        idx += 1
    }
}

let app = NSApplication.shared
app.setActivationPolicy(.accessory)
let delegate = PanelAppDelegate(autoCheckOut: autoCheckOut)
app.delegate = delegate
app.run()
