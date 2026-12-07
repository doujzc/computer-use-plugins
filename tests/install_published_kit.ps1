# Install a Windows package in a disposable directory with spaces in its name.
param(
    [Parameter(Mandatory)] [string]$Directory,
    [ValidateSet('release', 'candidate')] [string]$Package = 'release'
)
$ErrorActionPreference = 'Stop'
$version = '0.1.4'
$asset = "openjiuwen-desktop-windows-x64-$version.zip"
if ($Package -eq 'release') {
    $archive = Join-Path $Directory $asset
    Invoke-WebRequest "https://github.com/doujzc/computer-use-plugins/releases/download/desktop-plugins-v$version/$asset" -OutFile $archive
    if ((Get-FileHash $archive).Hash -ne '85d94635765b4bf28a206ac30d319fb2c3b3a37437673e92b58db45002c853fd') { throw 'Portable release digest mismatch' }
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
