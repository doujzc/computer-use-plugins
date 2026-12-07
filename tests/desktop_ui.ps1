param([int]$AppPid, [string]$Press, [string]$Field, [string]$Text)
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName UIAutomationClient
Add-Type -AssemblyName UIAutomationTypes
$condition = [Windows.Automation.PropertyCondition]::new(
    [Windows.Automation.AutomationElement]::ProcessIdProperty, $AppPid)
$windows = [Windows.Automation.AutomationElement]::RootElement.FindAll(
    [Windows.Automation.TreeScope]::Children, $condition)
foreach ($window in $windows) {
    $elements = $window.FindAll([Windows.Automation.TreeScope]::Subtree, [Windows.Automation.Condition]::TrueCondition)
    foreach ($element in $elements) {
        $name = $element.Current.Name
        if ($Press) {
            if ($Press -ceq 'input' -and $name -ceq $Field) {
                $value = $null
                if ($element.TryGetCurrentPattern([Windows.Automation.ValuePattern]::Pattern, [ref]$value) -and -not $value.Current.IsReadOnly) {
                    $value.SetValue($Text)
                } else {
                    $element.SetFocus()
                    if (-not $element.Current.HasKeyboardFocus) { throw 'The isolated composer did not receive keyboard focus' }
                    Add-Type -AssemblyName System.Windows.Forms
                    [Windows.Forms.SendKeys]::SendWait($Text)
                }
                exit 0
            }
            if ($element.Current.ControlType -eq [Windows.Automation.ControlType]::Button -and $name -ceq $Press) {
                $element.GetCurrentPattern([Windows.Automation.InvokePattern]::Pattern).Invoke()
                exit 0
            }
        } else {
            if ($name -and $name.Length -lt 250) { Write-Output $name }
            $value = $null
            if ($element.TryGetCurrentPattern([Windows.Automation.ValuePattern]::Pattern, [ref]$value)) {
                $text = $value.Current.Value
                if ($text -and $text.Length -lt 250) { Write-Output $text }
            }
        }
    }
}
if ($Press) { exit 1 }
