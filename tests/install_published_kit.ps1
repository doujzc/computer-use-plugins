# Install a Windows package in a disposable directory with spaces in its name.
param(
    [Parameter(Mandatory)] [string]$Directory,
    [ValidateSet('release', 'candidate')] [string]$Package = 'release'
)
$ErrorActionPreference = 'Stop'
$version = '0.1.5'
$asset = "openjiuwen-desktop-windows-x64-$version.zip"
if ($Package -eq 'release') {
    $archive = Join-Path $Directory $asset
    Invoke-WebRequest "https://github.com/doujzc/computer-use-plugins/releases/download/desktop-plugins-v$version/$asset" -OutFile $archive
    if ((Get-FileHash $archive).Hash -ne 'b3fde70548bb115e6c6e02c0918c5d38977598e44ffaaf2edb409bc6512b68cc') { throw 'Portable release digest mismatch' }
} else {
    $dist = New-Item -ItemType Directory -Path (Join-Path $Directory 'candidate')
    python "$PSScriptRoot/../packaging/build.py" $dist.FullName --asset-cache "$Directory/assets" | Out-Host
    if ($LASTEXITCODE) { throw 'Candidate build failed' }
    $archive = (Get-ChildItem $dist -Filter 'openjiuwen-desktop-windows-x64-*.zip').FullName
}
$unpacked = Join-Path $Directory 'unpacked'
Expand-Archive $archive $unpacked
$install = Join-Path $Directory 'installed kit'
& "$unpacked/uv.exe" run --no-config --no-project --script "$unpacked/install.py" --prefix $install | Out-Host
if ($LASTEXITCODE) { throw 'Portable installation failed' }
(Get-ChildItem $install -Directory).FullName
