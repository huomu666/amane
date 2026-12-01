param(
    [string]$PlayerPath,
    [string]$Uri
)
$ErrorActionPreference = 'Stop'
$protocolKey = 'HKCU:\Software\Classes\potplayer'
if ($Uri) {
    if (-not $Uri.StartsWith('potplayer://', [StringComparison]::OrdinalIgnoreCase)) { throw '播放器协议无效' }
    $mediaPath = [Uri]::UnescapeDataString($Uri.Substring(12).TrimEnd('/'))
    if ($mediaPath -match '[\r\n\x00"]' -or $mediaPath -notmatch '^(?:[A-Za-z]:[\\/]|\\\\)') { throw '媒体路径必须是本机绝对路径或共享路径' }
    $configuredPlayer = (Get-ItemProperty -LiteralPath $protocolKey -Name PlayerPath).PlayerPath
    Start-Process -FilePath $configuredPlayer -ArgumentList ('"' + $mediaPath + '"') -WindowStyle Hidden
    exit
}
if (-not $PlayerPath) { throw '请使用 -PlayerPath 指定 PotPlayer 可执行文件' }
$resolvedPlayer = (Resolve-Path -LiteralPath $PlayerPath).Path
if (-not (Test-Path -LiteralPath $resolvedPlayer -PathType Leaf) -or [IO.Path]::GetExtension($resolvedPlayer) -ne '.exe') { throw '播放器必须是可执行文件' }
$handlerDir = Join-Path $env:LOCALAPPDATA 'Amane\external-player'
New-Item -ItemType Directory -Force -Path $handlerDir | Out-Null
$handlerPath = Join-Path $handlerDir 'potplayer.ps1'
if ($PSCommandPath -ne $handlerPath) { Copy-Item -LiteralPath $PSCommandPath -Destination $handlerPath -Force }
New-Item -Path $protocolKey -Force | Out-Null
Set-Item -LiteralPath $protocolKey -Value 'URL:Amane PotPlayer'
New-ItemProperty -LiteralPath $protocolKey -Name 'URL Protocol' -Value '' -PropertyType String -Force | Out-Null
New-ItemProperty -LiteralPath $protocolKey -Name PlayerPath -Value $resolvedPlayer -PropertyType String -Force | Out-Null
$commandKey = Join-Path $protocolKey 'shell\open\command'
New-Item -Path $commandKey -Force | Out-Null
$command = 'powershell.exe -NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File "' + $handlerPath + '" -Uri "%1"'
Set-Item -LiteralPath $commandKey -Value $command
Write-Output '已为当前 Windows 用户注册 PotPlayer 协议'
