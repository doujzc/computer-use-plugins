param([string]$StateDir, [string]$WindowTitle, [ValidateSet('form', 'guard')] [string]$Role)
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing
Add-Type @'
using System;
using System.Runtime.InteropServices;
public static class FieldDesktop {
    [DllImport("user32.dll")] public static extern IntPtr GetForegroundWindow();
    [DllImport("user32.dll")] public static extern uint GetWindowThreadProcessId(IntPtr window, out uint processId);
}
'@
$fields = @{}
$seen = @{}
$atChange = @{}
$changedFields = @{}
$previous = @{ data = '' }
$stateFile = Join-Path $StateDir "$Role.json"
$expiry = [DateTime]::UtcNow.AddSeconds(150)
function Get-FrontProcessId {
    [uint32]$front = 0
    [void][FieldDesktop]::GetWindowThreadProcessId([FieldDesktop]::GetForegroundWindow(), [ref]$front)
    return $front
}
function Save-State {
    $front = Get-FrontProcessId
    $values = [ordered]@{}
    foreach ($key in $fields.Keys | Sort-Object) { $values[$key] = $fields[$key].Text }
    if (Test-Path (Join-Path $StateDir 'armed')) { $seen[$front] = $true }
    $data = @{
        pid = $PID; front = $front; fields = $values; changedFields = @($changedFields.Keys)
        atChange = @($atChange.Keys); observedFront = @($seen.Keys)
    } | ConvertTo-Json -Compress
    if ($data -ne $previous.data) {
        $temp = "$stateFile.new"
        [IO.File]::WriteAllText($temp, $data)
        if ([IO.File]::Exists($stateFile)) { [IO.File]::Replace($temp, $stateFile, "$stateFile.old") }
        else { [IO.File]::Move($temp, $stateFile) }
        $previous.data = $data
    }
}
function New-Form($title, $x) {
    $form = New-Object Windows.Forms.Form
    $form.Text = $title
    $form.StartPosition = 'Manual'
    $form.Location = New-Object Drawing.Point($x, 140)
    $form.ClientSize = New-Object Drawing.Size(285, 115)
    return $form
}
function Add-Field($key, $label, $form, $y) {
    $box = New-Object Windows.Forms.TextBox
    $box.AccessibleName = $label
    $box.Tag = $key
    $box.Location = New-Object Drawing.Point(15, $y)
    $box.Width = 250
    if ($key -ne 'target') { $box.Text = $key }
    $fields[$key] = $box
    $form.Controls.Add($box)
    # Keep the receiver and foreground at the event. The timer writes the snapshot
    # after the synchronous WM_CHAR handler returns.
    $box.Add_TextChanged({
        param($sender, $eventArgs)
        $atChange[(Get-FrontProcessId)] = $true
        $changedFields[$sender.Tag] = $true
    })
}
if ($Role -eq 'guard') {
    $main = New-Form "$WindowTitle foreground" 530
    Add-Field 'guard' 'Target field' $main 25
    $main.Add_Shown({ $main.Activate(); [void]$fields['guard'].Focus(); Save-State })
} else {
    $main = New-Form $WindowTitle 35
    $sibling = New-Form "$WindowTitle sibling" 190
    Add-Field 'target' 'Target field' $main 15
    Add-Field 'adjacent' 'Adjacent field' $main 65
    Add-Field 'sibling' 'Target field' $sibling 25
    $main.Add_Shown({ $sibling.Show(); Save-State })
}
$timer = New-Object Windows.Forms.Timer
$timer.Interval = 40
$timer.Add_Tick({
    Save-State
    if ((Test-Path (Join-Path $StateDir 'stop')) -or [DateTime]::UtcNow -ge $expiry) {
        $timer.Stop()
        if ($Role -eq 'form') { $sibling.Close() }
        $main.Close()
    }
})
$timer.Start()
[Windows.Forms.Application]::Run($main)
