param([string]$StateDir, [string]$WindowTitle)
$ErrorActionPreference = "Stop"
Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing
$state = @{ target = 0; adjacent = 0; sibling = 0 }
function Save-State {
    $tmp = Join-Path $StateDir "next.json"
    $file = Join-Path $StateDir "state.json"
    [IO.File]::WriteAllText($tmp, ($state | ConvertTo-Json -Compress))
    if ([IO.File]::Exists($file)) { [IO.File]::Replace($tmp, $file, (Join-Path $StateDir "previous.json")) }
    else { [IO.File]::Move($tmp, $file) }
}
function New-Form($title, $left) {
    $form = New-Object Windows.Forms.Form
    $form.Text = $title
    $form.StartPosition = 'Manual'
    $form.Location = New-Object Drawing.Point($left, 90)
    $form.ClientSize = New-Object Drawing.Size(340, 140)
    return $form
}
function Add-ProbeButton($form, $label, $left, $key) {
    $button = New-Object Windows.Forms.Button
    $button.Text = $label
    $button.AccessibleName = $label
    $button.Location = New-Object Drawing.Point($left, 45)
    $button.Size = New-Object Drawing.Size(145, 40)
    $button.Tag = $key
    $button.Add_Click({ param($sender, $eventArgs); $state[$sender.Tag]++; Save-State })
    $form.Controls.Add($button)
}
$target = New-Form $WindowTitle 30
$control = New-Form "$WindowTitle control" 405
Add-ProbeButton $target "Target button" 15 "target"
Add-ProbeButton $target "Adjacent button" 170 "adjacent"
Add-ProbeButton $control "Target button" 15 "sibling"
$target.Add_Shown({ $control.Show(); Save-State })
$timer = New-Object Windows.Forms.Timer
$timer.Interval = 120
$timer.Add_Tick({ if (Test-Path (Join-Path $StateDir "stop")) { $timer.Stop(); $control.Close(); $target.Close() } })
$timer.Start()
[Windows.Forms.Application]::Run($target)
