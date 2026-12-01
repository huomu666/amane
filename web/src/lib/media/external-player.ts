/** 路径映射只替换完整目录前缀, 避免把相似名称的其它目录交给本机播放器. */
export function clientPlaybackPath(
  path: string,
  serverPrefix: string,
  clientPrefix: string,
): string | null {
  if (/[\r\n\0]/u.test(path + serverPrefix + clientPrefix)) return null;
  const normalized = path.replaceAll("\\", "/");
  const prefix = serverPrefix.replaceAll("\\", "/").replace(/\/+$/u, "");
  if (!prefix) return /^(?:[A-Za-z]:[\\/]|\\\\)/u.test(path) ? path : null;
  if (!clientPrefix || (normalized !== prefix && !normalized.startsWith(`${prefix}/`))) return null;
  const separator = clientPrefix.includes("\\") ? "\\" : "/";
  return (
    clientPrefix.replace(/[\\/]+$/u, "") +
    normalized.slice(prefix.length).replaceAll("/", separator)
  );
}

export function downloadPlaylist(path: string, number: string): void {
  const blob = new Blob([`#EXTM3U\n${path}\n`], { type: "audio/x-mpegurl;charset=utf-8" });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = `${number.replace(/[^\w.-]/gu, "_")}.m3u8`;
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
