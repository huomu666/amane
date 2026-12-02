from __future__ import annotations

from typing import TYPE_CHECKING
from urllib.parse import urlencode, urljoin, urlsplit

from parsel import Selector
from pydantic import BaseModel, Field, ValidationError

from ..crawlers.parsing import is_same_number
from ..net.errors import FailureReason, SourceError
from ..parsing import detect_cd, extract_number

if TYPE_CHECKING:
    from ..crawlers.http import HttpClient


class SubtitleCandidate(BaseModel):
    source: str
    key: str
    name: str
    language: str | None = None
    format: str
    duration_seconds: float | None = None
    cd: int | None = None
    url: str


class XunleiItem(BaseModel):
    name: str
    url: str
    ext: str
    cid: str = ""
    duration: int = 0
    languages: list[str] = Field(default_factory=list)


class XunleiResponse(BaseModel):
    code: int
    data: list[XunleiItem] = Field(default_factory=list)


def _matches(number: str, name: str) -> bool:
    found = extract_number(name)
    return found is not None and is_same_number(number, found)


class XunleiSource:
    def __init__(self, client: HttpClient):
        self._client = client

    async def search(self, number: str) -> list[SubtitleCandidate]:
        query = urlencode({"gcid": "", "cid": "", "name": number})
        try:
            response = XunleiResponse.model_validate(
                await self._client.get_json(f"https://api-shoulei-ssl.xunlei.com/oracle/subtitle?{query}")
            )
        except ValidationError as error:
            raise SourceError(FailureReason.PARSE_ERROR, detail="字幕来源响应格式无效") from error
        if response.code != 0:
            raise SourceError(FailureReason.API_ERROR, detail="字幕来源返回错误")
        results: list[SubtitleCandidate] = []
        seen: set[str] = set()
        for item in response.data:
            ext = item.ext.lower()
            key = item.cid or item.url
            if key in seen or ext not in {"srt", "ass", "ssa", "vtt"} or not _matches(number, item.name):
                continue
            if urlsplit(item.url).scheme not in {"http", "https"}:
                continue
            seen.add(key)
            languages = set(item.languages)
            language = "zh-CN" if "简体" in languages else "zh-TW" if "繁体" in languages else None
            results.append(
                SubtitleCandidate(
                    source="xunlei",
                    key=key,
                    name=item.name,
                    language=language,
                    format=ext,
                    duration_seconds=item.duration / 1000 if item.duration > 0 else None,
                    cd=detect_cd(item.name),
                    url=item.url,
                )
            )
        return results


class SubtitleCatSource:
    def __init__(self, client: HttpClient, base_url: str = "https://www.subtitlecat.com/"):
        self._client = client
        self._base_url = base_url

    async def search(self, number: str) -> list[SubtitleCandidate]:
        query = urlencode({"search": number, "show": "1000"})
        html = await self._client.get_html(urljoin(self._base_url, f"index.php?{query}"))
        rows = Selector(text=html).css('tbody a[href^="subs/"]')
        results: list[SubtitleCandidate] = []
        for row in rows:
            name = row.xpath("string(.)").get(default="").strip()
            href = row.attrib.get("href", "")
            if not href.endswith(".html") or not _matches(number, name):
                continue
            detail_url = urljoin(self._base_url, href)
            detail = await self._client.get_html(detail_url)
            page = Selector(text=detail)
            canonical = page.css("h2").xpath("string(.)").get(default="")
            if not _matches(number, canonical):
                continue
            for link in page.css('a[id^="download_"][href]'):
                language = link.attrib["id"].removeprefix("download_")
                download = urljoin(self._base_url, link.attrib["href"])
                parsed = urlsplit(download)
                base = urlsplit(self._base_url)
                if parsed.netloc != base.netloc or not parsed.path.lower().endswith(".srt"):
                    continue
                results.append(
                    SubtitleCandidate(
                        source="subtitlecat",
                        key=f"{href}#{language}",
                        name=name,
                        language=language,
                        format="srt",
                        cd=detect_cd(name),
                        url=download,
                    )
                )
        return results
