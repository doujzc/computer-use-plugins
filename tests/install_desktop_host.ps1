param(
    [Parameter(Mandatory)] [ValidateSet('workswarm', 'workbuddy')] [string] $Name,
    [Parameter(Mandatory)] [string] $Destination
)
$ErrorActionPreference = 'Stop'
New-Item -ItemType Directory -Force -Path $Destination | Out-Null
if ($Name -eq 'workswarm') {
    $base = 'https://github.com/openJiuwen-ai/jiuwenswarm/releases/download/v0.2.10/WorkSwarm-0.2.10'
    if ($IsWindows) {
        $url = "$base-windows.exe"
        $digest = '92ff7845f9f0c2ec9da900ddf8521f48c524f41e8046f6d5a7adf852d423cb52'
    } else {
        $url = "$base-macos.dmg"
        $digest = '040a38d5e50fe7b2350a96eb7bbd1e0614695ec68bd81b4985e53a7396794d87'
    }
} else {
    $base = 'https://download.codebuddy.cn/workbuddy/saas'
    if ($IsWindows) {
        $url = "$base/win32-x64-user/WorkBuddy-win32-x64-user-5.12.3.45538627-ecf7b820.exe"
        $digest = '490454c9449a89bc65c183e782145d745a498bea862f5fd9c704a5d6795de160'
    } else {
        $url = "$base/darwin-arm64/WorkBuddy-darwin-arm64-5.12.3.45538627-ecf7b820.zip"
        $digest = 'e6a003b3f6634e7ad391b9dd5c0738d0a38296c7b9abd490d52d99c6936e6712'
    }
}
$archive = Join-Path $env:RUNNER_TEMP ([IO.Path]::GetFileName($url))
Write-Host "Downloading $([IO.Path]::GetFileName($url))"
Invoke-WebRequest -Uri $url -OutFile $archive -TimeoutSec 240
if ((Get-FileHash $archive).Hash -ne $digest) { throw "$Name release digest mismatch" }
Write-Host "Verified the $Name release"
if ($IsWindows) {
    $arguments = if ($Name -eq 'workbuddy') {
        "/S /D=$Destination"
    } else {
        "/VERYSILENT /SUPPRESSMSGBOXES /NORESTART /SP- /MERGETASKS=!desktopicon /DIR=`"$Destination`""
    }
    $p = Start-Process -FilePath $archive -ArgumentList $arguments -PassThru
    # An installer can start its desktop app before returning.
    if (-not $p.WaitForExit(240000)) { throw "$Name installer is still running after four minutes" }
    if ($p.ExitCode -ne 0) { throw "$Name installer exit $($p.ExitCode)" }
    $binaryName = if ($Name -eq 'workswarm') { 'workswarm.exe' } else { 'codebuddy-lite-wb.mjs' }
} elseif ($Name -eq 'workswarm') {
    hdiutil attach -quiet -nobrowse -readonly -mountpoint $Destination $archive
    if ($LASTEXITCODE -ne 0) { throw 'Could not mount WorkSwarm' }
    $binaryName = 'workswarm'
} else {
    /usr/bin/ditto -x -k $archive $Destination
    if ($LASTEXITCODE -ne 0) { throw 'Could not unpack WorkBuddy' }
    $binaryName = 'codebuddy-lite-wb.mjs'
}
$binaries = @(Get-ChildItem -Path $Destination -Recurse -File -Filter $binaryName |
    Where-Object { $Name -eq 'workbuddy' -or $_.Directory.Name -eq 'backend' })
if ($IsWindows -and $Name -eq 'workbuddy' -and $binaries.Count -eq 0) {
    $roots = @($Destination)
    $entries = Get-ItemProperty 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\*',
        'HKLM:\Software\Microsoft\Windows\CurrentVersion\Uninstall\*' -ErrorAction SilentlyContinue |
        Where-Object { $_.DisplayName -match 'WorkBuddy' }
    foreach ($entry in $entries) {
        if ($entry.InstallLocation -and (Test-Path -LiteralPath $entry.InstallLocation)) {
            $roots += $entry.InstallLocation
        }
    }
    $files = @(Get-ChildItem -LiteralPath ($roots | Select-Object -Unique) -Recurse -File)
    $binaries = @($files | Where-Object Name -eq $binaryName)
    if ($binaries.Count -eq 0) {
        $candidates = @($files | Where-Object { $_.Name -match '^(codebuddy|workbuddy).*(\.exe|\.mjs|\.cjs|\.js)$|\.asar$' })
        foreach ($item in ($candidates | Select-Object -First 45)) { Write-Host $item.FullName }
        foreach ($asar in ($candidates | Where-Object Extension -eq '.asar')) {
            $entries = @(& npx --yes '@electron/asar@4.0.1' list $asar.FullName |
                Where-Object { $_ -match '[/\\]codebuddy-lite-wb\.mjs$' })
            if ($LASTEXITCODE -ne 0) { throw "Could not inspect $($asar.FullName)" }
            if ($entries.Count -ne 1) { continue }
            $expanded = Join-Path $env:RUNNER_TEMP 'workbuddy-archive'
            & npx --yes '@electron/asar@4.0.1' extract $asar.FullName $expanded
            if ($LASTEXITCODE -ne 0) { throw "Could not extract $($asar.FullName)" }
            $binaries = @(Get-Item (Join-Path $expanded ($entries[0].TrimStart('\','/'))))
            break
        }
    }
}
if ($binaries.Count -ne 1) { throw "Expected one bundled $binaryName, found $($binaries.Count)" }
Write-Host "Using $($binaries[0].FullName)"
$binaries[0].FullName
