# Install the exact public Windows package in a disposable directory with spaces in its name.
param([Parameter(Mandatory)] [string]$Directory)
$ErrorActionPreference = 'Stop'
$version = '0.1.3'
$asset = "openjiuwen-desktop-windows-x64-$version.zip"
$archive = Join-Path $Directory $asset
Invoke-WebRequest "https://github.com/doujzc/computer-use-plugins/releases/download/desktop-plugins-v$version/$asset" -OutFile $archive
if ((Get-FileHash $archive).Hash -ne '2b46ca45dba07f9db0e5b7f75a57b1b52c090e2360b070ec82059de50bdc4d3f') { throw 'Portable release digest mismatch' }
$unpacked = Join-Path $Directory 'unpacked'
Expand-Archive $archive $unpacked
$install = Join-Path $Directory 'installed kit'
& "$unpacked/uv.exe" run --no-config --no-project --script "$unpacked/install.py" --prefix $install | Out-Host
if ($LASTEXITCODE) { throw 'Portable installation failed' }
(Resolve-Path "$install/$version").Path
