# Builds the app, its installer, a portable zip and their checksums into dist\.
param([string]$Iscc = "iscc")
$ErrorActionPreference = "Stop"
Set-Location (Split-Path $PSScriptRoot)

$match = Select-String -Path src\apod_wallpaper\__init__.py -Pattern '__version__ = "(.+?)"'
$version = $match.Matches[0].Groups[1].Value

python -m PyInstaller packaging\apod-wallpaper.spec --noconfirm --clean --log-level WARN
if ($LASTEXITCODE) { throw "PyInstaller failed" }

& $Iscc /Q "/DAppVersion=$version" packaging\installer.iss
if ($LASTEXITCODE) { throw "Inno Setup failed" }

$setup = "dist\APOD-Wallpaper-Setup-$version.exe"
$portable = "dist\APOD-Wallpaper-Portable-$version.zip"
Compress-Archive -Path "dist\APOD Wallpaper" -DestinationPath $portable -Force

$sums = Get-FileHash $setup, $portable -Algorithm SHA256 |
    ForEach-Object { "$($_.Hash.ToLower())  $(Split-Path $_.Path -Leaf)" }
$sums | Out-File dist\SHA256SUMS.txt -Encoding ascii
$sums
