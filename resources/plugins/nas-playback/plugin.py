"""已入库文件播放源."""

import asyncio
import mimetypes
from pathlib import Path
from typing import override

from pydantic import BaseModel, ConfigDict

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
)


class Settings(BaseModel):
    model_config = ConfigDict(extra="ignore")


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
    @override
    async def probe(self, query: PlaybackQuery) -> tuple[PlaybackOffer, ...]:
        if not query.files:
            raise SourceError(FailureReason.NO_USABLE_METADATA, detail="没有已入库文件")
        return tuple([await asyncio.to_thread(file_offer, Path(file.path), f"file-{file.id}") for file in query.files])

    @override
    async def resolve(self, query: PlaybackQuery) -> FilePlaybackTarget:
        for file in query.files:
            if query.selected_key in (None, f"file-{file.id}"):
                return FilePlaybackTarget(
                    path=Path(file.path), content_type=mimetypes.guess_type(file.path)[0] or "video/mp4"
                )
        raise SourceError(FailureReason.NO_USABLE_METADATA, detail="未知或已失效的播放流")


class Plugin(PlaybackPlugin):
    config_model = Settings

    @classmethod
    @override
    def descriptor(cls) -> SourceDescriptor:
        return SourceDescriptor(
            id="randomplay.local",
            name="本地文件",
            version="0.2.0",
            capabilities=frozenset({SourceCapability.PLAYBACK}),
        )

    @override
    def build_playback(self, context: PluginContext, config: BaseModel) -> PlaybackProvider:
        return Provider()
