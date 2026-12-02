from __future__ import annotations

import asyncio
from pathlib import Path
from typing import TYPE_CHECKING

from pydantic import BaseModel

from ..db.models import Subtitle
from ..media.resource_store import derived_locator
from ..net.egress import EgressPolicy
from ..parsing import detect_cd
from .content import MAX_SUBTITLE_BYTES, normalize_subtitle
from .sources import SubtitleCandidate, SubtitleCatSource, XunleiSource

if TYPE_CHECKING:
    from ..config import SubtitleConfig
    from ..crawlers.http import HttpClient
    from ..db.repository import Repository
    from ..media.resource_store import ResourceStore
    from ..net.http import WebClient


class SavedSubtitle(BaseModel):
    id: int
    source: str
    name: str
    language: str | None
    format: str
    duration_seconds: float | None
    cd: int | None
    media_file_ids: list[int]
    available: bool


class SubtitleService:
    def __init__(
        self,
        repo: Repository,
        resource_store: ResourceStore,
        http_client: HttpClient,
        web_client: WebClient,
        config: SubtitleConfig,
    ):
        self._repo = repo
        self._store = resource_store
        self._http = http_client
        self._web = web_client
        self._config = config

    async def search(self, metadata_id: int, source: str) -> list[SubtitleCandidate]:
        if source not in self._config.sources:
            raise ValueError("字幕来源未启用")
        meta = await self._repo.get_metadata(metadata_id)
        if meta is None:
            raise ValueError("影片不存在")
        if source == "xunlei":
            return await XunleiSource(self._http).search(meta.number)
        if source == "subtitlecat":
            return await SubtitleCatSource(self._http).search(meta.number)
        raise ValueError("未知字幕来源")

    async def download(self, metadata_id: int, source: str, key: str, generation: int | None = None) -> Subtitle:
        candidates = await self.search(metadata_id, source)
        candidate = next((x for x in candidates if x.key == key), None)
        if candidate is None:
            raise ValueError("字幕候选已失效，请重新搜索")
        async with self._store.reference_guard:
            original = await self._store.acquire(
                candidate.url, self._web, egress=EgressPolicy(), max_bytes=MAX_SUBTITLE_BYTES
            )
            if original is None:
                raise ValueError("字幕下载失败")
            content = await asyncio.to_thread(original.read_bytes)
            normalized = await asyncio.to_thread(normalize_subtitle, content, candidate.format)

            async def produce(dest: Path) -> bool:
                await asyncio.to_thread(dest.write_bytes, normalized)
                return True

            args = f"v1:{candidate.format}"
            resource = await self._store.acquire_derived(
                candidate.url, "subtitle_utf8", args, produce, ext=f".{candidate.format}"
            )
            if resource is None:
                raise ValueError("字幕保存失败")
            value = await self._repo.save_subtitle(
                Subtitle(
                    metadata_id=metadata_id,
                    source=source,
                    key=key,
                    name=candidate.name,
                    language=candidate.language,
                    format=candidate.format,
                    duration_seconds=candidate.duration_seconds,
                    cd=candidate.cd,
                    original_locator=candidate.url,
                    normalized_locator=derived_locator(candidate.url, "subtitle_utf8", args),
                    generation=generation or 0,
                ),
                expected_generation=generation,
            )
            assert value.id is not None
            if not await self._repo.subtitle_media_ids(value.id):
                files = await self._repo.list_media_files(metadata_ids=[metadata_id], limit=None)
                if (
                    len(files) == 1
                    and files[0].id is not None
                    and detect_cd(Path(files[0].path).name) is None
                    and candidate.cd is None
                ):
                    await self._repo.pair_subtitle_media(value.id, [files[0].id])
            return value

    async def list_saved(self, metadata_id: int) -> list[SavedSubtitle]:
        results: list[SavedSubtitle] = []
        for value in await self._repo.list_subtitles(metadata_id):
            assert value.id is not None
            results.append(
                SavedSubtitle(
                    id=value.id,
                    source=value.source,
                    name=value.name,
                    language=value.language,
                    format=value.format,
                    duration_seconds=value.duration_seconds,
                    cd=value.cd,
                    media_file_ids=await self._repo.subtitle_media_ids(value.id),
                    available=await self._store.resolve(value.normalized_locator) is not None,
                )
            )
        return results

    async def require(self, metadata_id: int, subtitle_id: int) -> Subtitle:
        value = await self._repo.get_subtitle(subtitle_id)
        if value is None or value.deleted or value.metadata_id != metadata_id:
            raise ValueError("字幕不存在")
        return value

    async def read(self, metadata_id: int, subtitle_id: int) -> Path:
        value = await self.require(metadata_id, subtitle_id)
        path = await self._store.resolve(value.normalized_locator)
        if path is None:
            raise ValueError("字幕文件缺失，请重新下载")
        return path

    async def delete(self, metadata_id: int, subtitle_id: int) -> None:
        async with self._store.reference_guard:
            await self.require(metadata_id, subtitle_id)
            await self._repo.delete_subtitle(subtitle_id)

    async def pair(self, metadata_id: int, subtitle_id: int, media_file_ids: list[int]) -> None:
        await self.require(metadata_id, subtitle_id)
        files = await self._repo.list_media_files(ids=media_file_ids, limit=None)
        if len(files) != len(set(media_file_ids)) or any(x.metadata_id != metadata_id for x in files):
            raise ValueError("关联文件不属于当前影片")
        await self._repo.pair_subtitle_media(subtitle_id, media_file_ids)
