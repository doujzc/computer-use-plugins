import ApplicationServices
import Foundation

// Inspect only the desktop process created by the test.
let app = AXUIElementCreateApplication(Int32(CommandLine.arguments[1])!)
let requested = CommandLine.arguments.dropFirst(2).first
func attribute(_ element: AXUIElement, _ name: String) -> AnyObject? {
    var value: CFTypeRef?
    return AXUIElementCopyAttributeValue(element, name as CFString, &value) == .success ? value : nil
}
var elements = (attribute(app, kAXWindowsAttribute) as? [AXUIElement]) ?? []
var items = Set<String>(), index = 0
while index < elements.count && index < 1600 {
    let element = elements[index]
    index += 1
    let role = attribute(element, kAXRoleAttribute) as? String ?? ""
    let values = [kAXDescriptionAttribute, kAXTitleAttribute, kAXValueAttribute]
        .compactMap { attribute(element, $0) as? String }
    if requested == "input", CommandLine.arguments.count == 5, role == "AXTextArea", values.contains(CommandLine.arguments[3]) {
        exit(AXUIElementSetAttributeValue(element, kAXValueAttribute as CFString, CommandLine.arguments[4] as CFString) == .success ? 0 : 2)
    }
    if let label = requested, role == "AXButton", values.contains(label) {
        exit(AXUIElementPerformAction(element, kAXPressAction as CFString) == .success ? 0 : 2)
    }
    for value in values where !value.isEmpty && value.count < 250 { items.insert(value) }
    elements += (attribute(element, kAXChildrenAttribute) as? [AXUIElement]) ?? []
}
if requested != nil { exit(1) }
for item in items.sorted() { print(item) }
