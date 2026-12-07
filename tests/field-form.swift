import AppKit

let directory = URL(fileURLWithPath: CommandLine.arguments[1])
let title = CommandLine.arguments[2]
let role = CommandLine.arguments[3]
let isGuard = role == "guard"
let app = NSApplication.shared
app.setActivationPolicy(isGuard ? .regular : .accessory)
let previousPID = (try? String(contentsOf: directory.appendingPathComponent("previous-front"),
                               encoding: .utf8)).flatMap(Int32.init)
let previousFront = previousPID.flatMap { NSRunningApplication(processIdentifier: $0) }
var windows = [NSWindow]()
var fields = [String: NSTextField]()

func window(_ name: String, x: CGFloat) -> NSWindow {
    let win = NSWindow(contentRect: NSRect(x: x, y: 330, width: 270, height: 105),
                       styleMask: [.titled], backing: .buffered, defer: false)
    win.title = name
    windows.append(win)
    return win
}

func field(_ key: String, label: String, in win: NSWindow, y: CGFloat) {
    let box = NSTextField(frame: NSRect(x: 14, y: y, width: 240, height: 24))
    box.setAccessibilityLabel(label)
    box.stringValue = key == "target" ? "" : key
    win.contentView?.addSubview(box)
    fields[key] = box
}

let main = window(isGuard ? title + " foreground" : title, x: isGuard ? 460 : 80)
if isGuard {
    field("guard", label: "Target field", in: main, y: 55)
    DispatchQueue.main.async {
        app.activate(ignoringOtherApps: true)
        main.makeKeyAndOrderFront(nil)
        main.makeFirstResponder(fields["guard"])
    }
} else {
    let sibling = window(title + " sibling", x: 180)
    field("target", label: "Target field", in: main, y: 60)
    field("adjacent", label: "Adjacent field", in: main, y: 20)
    field("sibling", label: "Target field", in: sibling, y: 55)
    main.orderBack(nil)
    sibling.orderBack(nil)
}

var lastValues = [String: String]()
var lastFront: pid_t = -1
var changedFields = Set<String>()
var changedFronts = Set<pid_t>()
var visitedFronts = Set<pid_t>()
let ownPID = ProcessInfo.processInfo.processIdentifier
let expiry = ProcessInfo.processInfo.systemUptime + 150
let state = directory.appendingPathComponent(role + ".json")
func sample() {
    let front = NSWorkspace.shared.frontmostApplication?.processIdentifier ?? -1
    let values = fields.mapValues { $0.currentEditor()?.string ?? $0.stringValue }
    if values != lastValues && !lastValues.isEmpty {
        changedFronts.insert(front)
        for (key, value) in values where value != lastValues[key] { changedFields.insert(key) }
    }
    let previousCount = visitedFronts.count
    if FileManager.default.fileExists(atPath: directory.appendingPathComponent("armed").path) {
        visitedFronts.insert(front)
    }
    if front != lastFront || values != lastValues || previousCount != visitedFronts.count {
        let record: [String: Any] = ["pid": ownPID, "front": front, "fields": values,
                                     "changedFields": Array(changedFields), "atChange": Array(changedFronts),
                                     "observedFront": Array(visitedFronts)]
        if let data = try? JSONSerialization.data(withJSONObject: record) {
            try? data.write(to: state, options: .atomic)
        }
        lastFront = front
        lastValues = values
    }
    if FileManager.default.fileExists(atPath: directory.appendingPathComponent("stop").path)
        || ProcessInfo.processInfo.systemUptime >= expiry {
        if isGuard && front == ownPID { previousFront?.activate(options: []) }
        app.terminate(nil)
    }
}
let center = NotificationCenter.default
center.addObserver(forName: NSControl.textDidChangeNotification, object: nil, queue: .main) { _ in sample() }
NSWorkspace.shared.notificationCenter.addObserver(forName: NSWorkspace.didActivateApplicationNotification,
                                                   object: nil, queue: .main) { _ in sample() }
Timer.scheduledTimer(withTimeInterval: 0.04, repeats: true) { _ in sample() }
app.run()
