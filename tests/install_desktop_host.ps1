param(
    [Parameter(Mandatory)] [ValidateSet('workswarm', 'workbuddy')] [string] $Name,
    [Parameter(Mandatory)] [string] $Destination
)
$ErrorActionPreference = 'Stop'
New-Item -ItemType Directory -Force -Path $Destination | Out-Null
if ($Name -eq 'workswarm') {
    $base = 'https://github.com/openJiuwen-ai/jiuwenswarm/releases/download/v0.2.8/WorkSwarm-0.2.8'
    if ($IsWindows) {
        $url = "$base-windows.exe"
        $digest = '35a4fe1becfab128c92d35359171fe6ccd9d6712aa3c92ef0e66580e5adb1c6d'
    } else {
        $url = "$base-macos.dmg"
        $digest = '26d3f6c2893d5c14efd2f4ab123ebf1d87a0ee7b7096ff27be7955b7b7c59a08'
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
Invoke-WebRequest -Uri $url -OutFile $archive
if ((Get-FileHash $archive).Hash -ne $digest) { throw "$Name release digest mismatch" }
if ($IsWindows) {
    if ($Name -eq 'workswarm') {
        & 7z x -y "-o$Destination" $archive | Out-Host
        if ($LASTEXITCODE -ne 0) { throw 'Could not unpack the WorkSwarm installer' }
        $inner = Get-ChildItem -Path $Destination -Recurse -Filter 'app-64.7z' | Select-Object -First 1
        if ($inner) {
            & 7z x -y "-o$Destination" $inner.FullName | Out-Host
            if ($LASTEXITCODE -ne 0) { throw 'Could not unpack the WorkSwarm desktop app' }
        }
        $binaryName = 'workswarm.exe'
    } else {
        $p = Start-Process -FilePath $archive -ArgumentList "/VERYSILENT /SUPPRESSMSGBOXES /NORESTART /SP- /MERGETASKS=!runcode,!desktopicon /DIR=`"$Destination`"" -Wait -PassThru
        if ($p.ExitCode -ne 0) { throw "WorkBuddy installer exit $($p.ExitCode)" }
        $binaryName = 'codebuddy-lite-wb.mjs'
    }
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
    Where-Object { $_.FullName -match '[/\\](backend|cli[/\\]dist)[/\\]' })
if ($binaries.Count -ne 1) { throw "Expected one bundled $binaryName, found $($binaries.Count)" }
$binaries[0].FullName
