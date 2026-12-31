$ErrorActionPreference = 'Stop'
$compiler = Join-Path $env:WINDIR 'Microsoft.NET\Framework64\v4.0.30319\csc.exe'
$source = Join-Path $PSScriptRoot 'Launcher.cs'
$exe = Join-Path $PSScriptRoot 'OCR-Skrypt.exe'
& $compiler /nologo /target:exe /platform:x64 /optimize+ /codepage:65001 /warnaserror "/out:$exe" $source
if ($LASTEXITCODE -ne 0) { throw 'Compilation failed' }
$result = & $exe --version
$version = (Get-Content -LiteralPath (Join-Path $PSScriptRoot VERSION) -Raw).Trim()
if ($LASTEXITCODE -ne 0 -or $result -ne "OCR-Skrypt v$version") { throw "Invalid version $result" }
Write-Output $result
Get-FileHash -LiteralPath $exe -Algorithm SHA256
