import ApplicationServices
import AppKit
import Foundation

// Inspect only the desktop process created by the test.
let app = AXUIElementCreateApplication(Int32(CommandLine.arguments[1])!)
let requested = CommandLine.arguments.dropFirst(2).first
func attribute(_ element: AXUIElement, _ name: String) -> AnyObject? {
    var value: CFTypeRef?
    return AXUIElementCopyAttributeValue(element, name as CFString, &value) == .success ? value : nil
}
var elements = (attribute(app, kAXWindowsAttribute) as? [AXUIElement]) ?? []
var items = Set<String>(), emptyEditors = [AXUIElement](), index = 0
while index < elements.count && index < 1600 {
    let element = elements[index]
    index += 1
    let role = attribute(element, kAXRoleAttribute) as? String ?? ""
    let values = [kAXDescriptionAttribute, kAXTitleAttribute, kAXValueAttribute]
        .compactMap { attribute(element, $0) as? String }
    if requested == "input-empty", ["AXTextArea", "AXTextField"].contains(role) {
        let value = attribute(element, kAXValueAttribute) as? String ?? ""
        let enabled = attribute(element, kAXEnabledAttribute) as? Bool
        let whitespace = CharacterSet.whitespacesAndNewlines.union(CharacterSet(charactersIn: "\u{200b}\u{feff}"))
        if enabled != false, value.trimmingCharacters(in: whitespace).isEmpty {
            emptyEditors.append(element)
        }
    }
    if requested == "input", CommandLine.arguments.count == 5, role == "AXTextArea", values.contains(CommandLine.arguments[3]) {
        exit(AXUIElementSetAttributeValue(element, kAXValueAttribute as CFString, CommandLine.arguments[4] as CFString) == .success ? 0 : 2)
    }
    if let label = requested, role == "AXButton", values.contains(label) {
        exit(AXUIElementPerformAction(element, kAXPressAction as CFString) == .success ? 0 : 2)
    }
    for value in values where !value.isEmpty && value.count < 250 { items.insert(value) }
    elements += (attribute(element, kAXChildrenAttribute) as? [AXUIElement]) ?? []
}
if requested == "input-empty", CommandLine.arguments.count == 4 {
    let focused = emptyEditors.filter { (attribute($0, kAXFocusedAttribute) as? Bool) == true }
    let candidates = focused.count == 1 ? focused : emptyEditors
    if candidates.count == 1 {
        let editor = candidates[0]
        _ = AXUIElementSetAttributeValue(editor, kAXFocusedAttribute as CFString, kCFBooleanTrue)
        if let actual = attribute(app, kAXFocusedUIElementAttribute), CFEqual(actual, editor) {
            let board = NSPasteboard.general
            board.clearContents()
            guard board.setString(CommandLine.arguments[3], forType: .string),
                  let down = CGEvent(keyboardEventSource: nil, virtualKey: 9, keyDown: true),
                  let up = CGEvent(keyboardEventSource: nil, virtualKey: 9, keyDown: false)
            else { exit(2) }
            down.flags = .maskCommand
            up.flags = .maskCommand
            let pid = Int32(CommandLine.arguments[1])!
            down.postToPid(pid)
            up.postToPid(pid)
            print("Pasted the test task into the focused native editor.")
            exit(0)
        }
    }
    print("Could not focus a unique empty editor (matched \(candidates.count)).")
    exit(1)
}
if requested != nil { exit(1) }
for item in items.sorted() { print(item) }
