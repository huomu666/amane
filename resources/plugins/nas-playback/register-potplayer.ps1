param(
    [string]$PlayerPath,
    [string]$Uri,
    [switch]$ResolveOnly,
    [string[]]$SearchRoots
)
$ErrorActionPreference = 'Stop'
$protocolKey = 'HKCU:\Software\Classes\potplayer'
function Resolve-MediaPath {
    param([string]$Path, [string[]]$Roots)
    if ($Path -match '[\r\n\x00"]') { throw '媒体路径无效。' }
    if ($Path -match '^(?:[A-Za-z]:[\\/]|\\\\)') { return $Path }
    $normalized = $Path.Replace('\', '/')
    if (-not $normalized.StartsWith('/') -or $normalized -match '(?:^|/)\.\.?(/|$)') { throw '媒体路径无效。' }
    $parts = @($normalized.TrimStart('/').Split('/', 2))
    if ($parts.Count -ne 2 -or -not $parts[1]) { throw '媒体路径无效。' }
    $relative = $parts[1].Replace('/', '\')
    if ($Path -notmatch '^/[^/]+/(.+)$') { throw '媒体路径不是有效的绝对路径。' }
    $relative = $Matches[1]
    if (($relative -split '/') | Where-Object { $_ -in @('.', '..', '') -or $_ -match '[:\\]' }) { throw '媒体路径无效。' }
    $relative = $relative.Replace('/', '\')
    if (-not $Roots) {
        $seenShares = @{}
        $Roots = @(
            Get-SmbMapping -ErrorAction SilentlyContinue | Where-Object { $_.Status -eq 'OK' -and $_.LocalPath } | ForEach-Object {
                $share = $_.RemotePath.ToLowerInvariant()
                if (-not $seenShares.ContainsKey($share)) { $seenShares[$share] = $true; $_.LocalPath + '\' }
            }
        )
        $Roots += @(Get-CimInstance Win32_LogicalDisk -Filter 'DriveType = 3' | ForEach-Object { $_.DeviceID + '\' })
    }
    $candidates = @()
    foreach ($root in $Roots) {
        if (-not (Test-Path -LiteralPath $root -PathType Container)) { continue }
        $bases = @($root) + @(Get-ChildItem -LiteralPath $root -Directory -Force -ErrorAction SilentlyContinue | ForEach-Object FullName)
        foreach ($base in $bases) {
            $candidate = Join-Path $base $relative
            if (Test-Path -LiteralPath $candidate -PathType Leaf) { $candidates += $candidate }
        }
    }
    $candidates = @($candidates | Select-Object -Unique)
    if ($candidates.Count -eq 1) { return $candidates[0] }
    if ($candidates.Count -gt 1) { throw '找到多个同名文件，请在 Amane 中设置路径映射。' }
    throw '未找到文件，请连接 NAS 共享目录或在 Amane 中设置路径映射。'
}
if ($Uri) {
    try {
        if (-not $Uri.StartsWith('potplayer://', [StringComparison]::OrdinalIgnoreCase)) { throw '播放器协议无效。' }
        $mediaPath = [Uri]::UnescapeDataString($Uri.Substring(12).TrimEnd('/'))
        $mediaPath = Resolve-MediaPath -Path $mediaPath -Roots $SearchRoots
        if ($ResolveOnly) { Write-Output $mediaPath; exit }
        $configuredPlayer = (Get-ItemProperty -LiteralPath $protocolKey -Name PlayerPath).PlayerPath
        Start-Process -FilePath $configuredPlayer -ArgumentList ('"' + $mediaPath + '"')
    } catch {
        if ($ResolveOnly) { throw }
        $shell = New-Object -ComObject WScript.Shell
        $null = $shell.Popup($_.Exception.Message, 0, 'Amane', 48)
    }
    exit
}
if (-not $PlayerPath) { throw '请使用 -PlayerPath 指定 PotPlayer 可执行文件。' }
$resolvedPlayer = (Resolve-Path -LiteralPath $PlayerPath).Path
if (-not (Test-Path -LiteralPath $resolvedPlayer -PathType Leaf) -or [IO.Path]::GetExtension($resolvedPlayer) -ne '.exe') { throw '播放器必须是可执行文件。' }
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
