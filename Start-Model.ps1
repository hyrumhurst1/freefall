# Launch a preinstalled local llama.cpp server for Freefall.
# Example: .\Start-Model.ps1 -ModelDir 'D:\Models\NorthCUA' -Server 'D:\llama\llama-server.exe'
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [ValidateNotNullOrEmpty()]
    [string] $ModelDir,

    [ValidateNotNullOrEmpty()]
    [string] $Server = 'llama-server.exe',

    [ValidateRange(1024, 65535)]
    [int] $Port = 8080,

    [switch] $Preview
)

$ErrorActionPreference = 'Stop'
$weights = Join-Path $ModelDir 'NorthCUA-Nano.Q6_K.gguf'
$vision = Join-Path $ModelDir 'NorthCUA-Nano.mmproj-f16.gguf'
$arguments = @(
    '-m', $weights, '--mmproj', $vision,
    '--alias', 'northcua-nano', '--host', '127.0.0.1', '--port', "$Port",
    '-c', '8192', '-ngl', '99', '-np', '1'
)

if ($Preview) {
    # This preview prints arguments even on machines without the model.
    [PSCustomObject]@{Server = $Server; Arguments = $arguments} | ConvertTo-Json
    return
}

if ($Server -eq 'llama-server.exe') {
    $Server = (Get-Command -Name 'llama-server.exe' -CommandType Application -ErrorAction SilentlyContinue |
        Select-Object -First 1).Source
    if (!$Server) {
        throw 'Pass -Server with the full path to your installed llama-server.exe.'
    }
}
$binary = Get-Item -LiteralPath $Server -ErrorAction Stop
if ($binary -isnot [System.IO.FileInfo] -or $binary.Name -ne 'llama-server.exe') {
    throw 'Choose a local llama-server.exe file.'
}
foreach ($file in @($weights, $vision)) {
    if (!(Test-Path -LiteralPath $file -PathType Leaf) -or (Get-Item -LiteralPath $file).Length -eq 0) {
        throw "Missing or empty model file at $file"
    }
}

Write-Host "Freefall model endpoint is http://127.0.0.1:$Port/v1. Stop with Ctrl+C."
if ($Port -ne 8080) {
    Write-Host "In your app shell, set FREEFALL_LOCAL_URL to http://127.0.0.1:$Port/v1 before launching."
}
& $binary.FullName @arguments
if ($LASTEXITCODE -ne 0) {
    throw "llama-server exited with code $LASTEXITCODE."
}
