# Install a Windows package in a disposable directory with spaces in its name.
param(
    [Parameter(Mandatory)] [string]$Directory,
    [ValidateSet('release', 'candidate')] [string]$Package = 'release',
    [ValidateSet('0.1.4', '0.1.5')] [string]$ReleaseVersion = '0.1.5'
)
$ErrorActionPreference = 'Stop'
if ($Package -eq 'release') {
    $hashes = @{
        '0.1.4' = '85d94635765b4bf28a206ac30d319fb2c3b3a37437673e92b58db45002c853fd'
        '0.1.5' = 'b3fde70548bb115e6c6e02c0918c5d38977598e44ffaaf2edb409bc6512b68cc'
    }
    $asset = "openjiuwen-desktop-windows-x64-$ReleaseVersion.zip"
    $archive = Join-Path $Directory $asset
    Invoke-WebRequest "https://github.com/doujzc/computer-use-plugins/releases/download/desktop-plugins-v$ReleaseVersion/$asset" -OutFile $archive
    if ((Get-FileHash $archive).Hash -ne $hashes[$ReleaseVersion]) { throw 'Portable release digest mismatch' }
} else {
    $dist = New-Item -ItemType Directory -Path (Join-Path $Directory 'candidate')
    python "$PSScriptRoot/../packaging/build.py" $dist.FullName --asset-cache "$Directory/assets" | Out-Host
    if ($LASTEXITCODE) { throw 'Candidate build failed' }
    $archive = (Get-ChildItem $dist -Filter 'openjiuwen-desktop-windows-x64-*.zip').FullName
}
$unpacked = Join-Path $Directory ([IO.Path]::GetFileNameWithoutExtension($archive))
Expand-Archive $archive $unpacked -Force
$install = Join-Path $Directory 'installed kit'
& "$unpacked/uv.exe" run --no-config --no-project --script "$unpacked/install.py" --prefix $install | Out-Host
if ($LASTEXITCODE) { throw 'Portable installation failed' }
$manifest = Get-Content -Raw (Join-Path $unpacked 'marketplace/plugins/openjiuwen-computer-use/.codex-plugin/plugin.json') | ConvertFrom-Json
(Get-Item (Join-Path $install $manifest.version)).FullName
