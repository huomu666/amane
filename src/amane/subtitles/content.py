import math
import re

MAX_SUBTITLE_BYTES = 5 * 1024 * 1024


def normalize_subtitle(data: bytes, format: str) -> bytes:
    if not data or len(data) > MAX_SUBTITLE_BYTES:
        raise ValueError("字幕为空或超过 5 MiB")
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        text = data.decode("utf-16")
    else:
        try:
            text = data.decode("utf-8-sig")
        except UnicodeDecodeError:
            text = data.decode("gb18030")
    if "\x00" in text or re.search(r"<(?:!doctype|html|script|body)\b", text, re.IGNORECASE):
        raise ValueError("下载内容不是字幕")
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    if format in {"srt", "vtt"}:
        pattern = r"(?m)^(\d{1,2}:\d{2}(?::\d{2})?[,.]\d{3})\s*-->\s*(\d{1,2}:\d{2}(?::\d{2})?[,.]\d{3})[^\n]*$"
        pairs = re.findall(pattern, text)
        if not pairs or len(pairs) != text.count("-->"):
            raise ValueError("字幕时间轴无效")
        for start, end in pairs:
            if _seconds(end) <= _seconds(start):
                raise ValueError("字幕结束时间必须晚于开始时间")
        if format == "vtt" and not text.lstrip().startswith("WEBVTT"):
            raise ValueError("缺少 WebVTT 文件头")
    elif format in {"ass", "ssa"}:
        if "[Events]" not in text or not re.search(r"(?m)^Format:.*Start.*End.*Text", text):
            raise ValueError("ASS 字幕缺少事件格式")
        lines = re.findall(r"(?m)^Dialogue:\s*([^\n]+)", text)
        if not lines:
            raise ValueError("ASS 字幕没有对白事件")
        for line in lines:
            parts = line.split(",", 3)
            if len(parts) < 4 or _seconds(parts[2]) <= _seconds(parts[1]):
                raise ValueError("ASS 字幕时间轴无效")
    else:
        raise ValueError("不支持此字幕格式")
    return text.encode("utf-8")


def _seconds(value: str) -> float:
    parts = value.strip().replace(",", ".").split(":")
    if len(parts) not in {2, 3}:
        raise ValueError("字幕时间轴无效")
    seconds = float(parts[-1])
    minutes = int(parts[-2])
    if not math.isfinite(seconds) or seconds < 0 or seconds >= 60 or minutes < 0 or minutes >= 60:
        raise ValueError("字幕时间轴超出范围")
    hours = int(parts[0]) if len(parts) == 3 else 0
    if hours < 0:
        raise ValueError("字幕时间轴无效")
    return hours * 3600 + minutes * 60 + seconds
