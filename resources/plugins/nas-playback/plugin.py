"""已入库文件与 Jellyfin 直通播放源."""

import asyncio
import mimetypes
import re
from pathlib import Path
from typing import override
from urllib.parse import urlencode
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, SecretStr, ValidationError

from amane.plugin import (
    FailureReason,
    FilePlaybackTarget,
    PlaybackOffer,
    PlaybackPlugin,
    PlaybackProvider,
    PlaybackQuery,
    PluginContext,
    SourceCapability,
    SourceDescriptor,
    SourceError,
    UpstreamPlaybackTarget,
)


class Settings(BaseModel):
    model_config = ConfigDict(extra="forbid")

    jellyfin_url: HttpUrl | None = Field(default=None, description="Jellyfin 服务地址")
    api_key: SecretStr = Field(default=SecretStr(""), description="Jellyfin API 密钥")


class Movie(BaseModel):
    id: UUID = Field(alias="Id")
    name: str = Field(alias="Name")
    path: str = Field(default="", alias="Path")


class Movies(BaseModel):
    items: list[Movie] = Field(default_factory=list, alias="Items")
    total: int = Field(default=0, alias="TotalRecordCount")


def file_offer(path: Path, key: str) -> PlaybackOffer:
    reason = None
    try:
        if not path.is_file():
            reason = "文件不可访问"
        elif path.stat().st_size == 0:
            reason = "文件为空"
    except OSError:
        reason = "文件不可访问"
    return PlaybackOffer(
        key=key, name=path.name, content_type=mimetypes.guess_type(path.name)[0] or "video/mp4", unavailable=reason
    )


class Provider(PlaybackProvider):
    def __init__(self, context: PluginContext, settings: Settings) -> None:
        self.context = context
        self.settings = settings

    def auth_headers(self) -> dict[str, str]:
        token = self.settings.api_key.get_secret_value()
        return {
            "Authorization": f'MediaBrowser Token="{token}", Client="Amane", Device="Amane", DeviceId="amane-playback", Version="1.0"'
        }

    async def movies(self, query: PlaybackQuery) -> list[Movie]:
        if not query.number.strip():
            raise SourceError(FailureReason.NO_USABLE_METADATA, detail="影片番号为空")
        if self.settings.jellyfin_url is None or not self.settings.api_key.get_secret_value():
            return []
        base = str(self.settings.jellyfin_url).rstrip("/")
        pattern = re.compile(
            r"(?<![A-Z0-9])"
            + r"[-_ ]?".join(re.escape(part) for part in re.split(r"[-_ ]+", query.number))
            + r"(?![A-Z0-9])",
            re.IGNORECASE,
        )
        result: list[Movie] = []
        offset = 0
        while True:
            params = urlencode(
                {
                    "SearchTerm": query.number,
                    "Recursive": "true",
                    "IncludeItemTypes": "Movie,Video",
                    "Fields": "Path",
                    "StartIndex": offset,
                    "Limit": 100,
                }
            )
            try:
                raw = await self.context.http_client.get_json(
                    f"{base}/Items?{params}",
                    headers=self.auth_headers(),
                )
                page = Movies.model_validate(raw)
            except SourceError as exc:
                raise SourceError(FailureReason.NETWORK, detail="Jellyfin 请求失败，请检查服务地址与密钥") from exc
            except ValidationError as exc:
                raise SourceError(FailureReason.NO_USABLE_METADATA, detail="Jellyfin 响应格式无效") from exc
            result.extend(
                movie for movie in page.items if pattern.search(movie.name) or pattern.search(Path(movie.path).name)
            )
            offset += len(page.items)
            if not page.items or offset >= page.total:
                return result

    @override
    async def probe(self, query: PlaybackQuery) -> tuple[PlaybackOffer, ...]:
        offers = [await asyncio.to_thread(file_offer, Path(file.path), f"file-{file.id}") for file in query.files]
        offers.extend(
            PlaybackOffer(key=f"jf-{movie.id.hex}", name=movie.name, content_type="video/mp4")
            for movie in await self.movies(query)
        )
        if not offers:
            raise SourceError(FailureReason.NO_USABLE_METADATA, detail="没有已入库文件或匹配的 Jellyfin 影片")
        return tuple(offers)

    @override
    async def resolve(self, query: PlaybackQuery) -> FilePlaybackTarget | UpstreamPlaybackTarget:
        for file in query.files:
            if query.selected_key in (None, f"file-{file.id}"):
                return FilePlaybackTarget(
                    path=Path(file.path), content_type=mimetypes.guess_type(file.path)[0] or "video/mp4"
                )
        for movie in await self.movies(query):
            if query.selected_key in (None, f"jf-{movie.id.hex}"):
                base = str(self.settings.jellyfin_url).rstrip("/")
                return UpstreamPlaybackTarget(
                    url=f"{base}/Videos/{movie.id.hex}/stream?Static=true",
                    headers=self.auth_headers(),
                    content_type="video/mp4",
                )
        raise SourceError(FailureReason.NO_USABLE_METADATA, detail="未知或已失效的播放流")


class Plugin(PlaybackPlugin):
    config_model = Settings

    @classmethod
    @override
    def descriptor(cls) -> SourceDescriptor:
        return SourceDescriptor(
            id="randomplay.local",
            name="本地文件与 Jellyfin",
            version="0.1.0",
            capabilities=frozenset({SourceCapability.PLAYBACK}),
        )

    @override
    def build_playback(self, context: PluginContext, config: BaseModel) -> PlaybackProvider:
        if not isinstance(config, Settings):
            raise TypeError("播放源配置类型无效")
        return Provider(context, config)
