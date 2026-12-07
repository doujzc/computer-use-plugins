param([Parameter(Mandatory)] [string]$Bundle)
$ErrorActionPreference = 'Stop'
$package = Get-AppxPackage | Where-Object { $_.Name -match 'Claude' } | Select-Object -First 1
if (-not $package) { throw 'Claude Desktop is missing from this disposable Windows user' }
$manifest = Get-AppxPackageManifest $package.PackageFullName
$app = $manifest.Package.Applications.Application | Select-Object -First 1
$exe = Join-Path $package.InstallLocation $app.Executable
Write-Host "Claude Desktop $($package.Version) registered as $($package.PackageFamilyName)!$($app.Id)"
$types = @($manifest.SelectNodes("//*[local-name()='FileType']") | ForEach-Object { $_.InnerText })
Write-Host "Installed file associations: $($types -join ', ')"
if ($types -contains '.mcpb') {
    Start-Process -FilePath $Bundle
} else {
    Start-Process explorer.exe -ArgumentList "shell:AppsFolder\$($package.PackageFamilyName)!$($app.Id)"
}
$until = (Get-Date).AddSeconds(80)
$all = @()
do {
    Start-Sleep -Milliseconds 800
    $processes = Get-Process -Name 'Claude' -ErrorAction SilentlyContinue | Where-Object {
        $_.Path -eq $exe -and $_.MainWindowHandle -ne 0
    }
    foreach ($client in $processes) {
        $all = @(& powershell.exe -NoProfile -File "$PSScriptRoot/desktop_ui.ps1" $client.Id)
        $signin = $all | Where-Object { $_ -match 'log in|sign in|continue with|email address' }
        if ($signin) {
            Write-Host "LOGIN_REQUIRED: $($signin | Select-Object -Unique -First 4)"
            return
        }
        if ($all -contains 'openJiuwen Computer Use') {
            Write-Host 'PACKAGE_RECOGNIZED: the actual Claude Desktop window names openJiuwen Computer Use'
            return
        }
    }
} while ((Get-Date) -lt $until)
throw "Claude Desktop state not confirmed. Visible controls: $($all | Select-Object -First 35)"
