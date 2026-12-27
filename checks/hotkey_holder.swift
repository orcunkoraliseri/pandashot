import AppKit
import Carbon
import Foundation

// Holds a Carbon exclusive global hotkey until terminated (for conflict checks).
var gHotKeyRef: EventHotKeyRef?

func fourChar(_ s: String) -> OSType {
    var result: OSType = 0
    for b in s.utf8 {
        result = (result << 8) + OSType(b)
    }
    return result
}

let args = Array(CommandLine.arguments.dropFirst())
let readyFile = args.first ?? ""
let keyCode: UInt32 = args.count >= 2 ? (UInt32(args[1]) ?? 26) : 26 // '7' = 26
let mods: UInt32 = args.count >= 3 ? (UInt32(args[2]) ?? UInt32(cmdKey | shiftKey)) : UInt32(cmdKey | shiftKey)

signal(SIGTERM) { _ in
    if let hk = gHotKeyRef {
        UnregisterEventHotKey(hk)
    }
    exit(0)
}

var hotKeyID = EventHotKeyID(signature: fourChar("PSTL"), id: 1)
let status = RegisterEventHotKey(
    keyCode,
    mods,
    hotKeyID,
    GetApplicationEventTarget(),
    OptionBits(kEventHotKeyExclusive),
    &gHotKeyRef
)
if status != noErr {
    fputs("ERROR: RegisterEventHotKey failed with \(status)\n", stderr)
    exit(2)
}
if !readyFile.isEmpty {
    try? "READY\n".write(toFile: readyFile, atomically: true, encoding: .utf8)
}
RunLoop.main.run()
