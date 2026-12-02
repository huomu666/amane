import asyncio
from typing import TYPE_CHECKING

from ..net.errors import SourceError
from ..subtitles.sources import SubtitleCandidate
from .models import SubtitlePayload, SubtitleResult
from .protocol import TaskHandler, TaskResult

if TYPE_CHECKING:
    from ..config import SubtitleConfig
    from ..subtitles.service import SubtitleService


class SubtitleHandler(TaskHandler[SubtitlePayload, SubtitleResult]):
    def __init__(self, service: SubtitleService, config: SubtitleConfig) -> None:
        super().__init__(SubtitlePayload, SubtitleResult)
        self._service = service
        self._config = config

    async def _search(self, metadata_id: int, source: str) -> tuple[list[SubtitleCandidate], str | None]:
        try:
            return await self._service.search(metadata_id, source), None
        except SourceError:
            return [], source

    async def handle(self, payload: SubtitlePayload) -> TaskResult[SubtitleResult]:
        source, key = payload.source, payload.key
        if source is None or key is None:
            saved = await self._service.list_saved(payload.metadata_id)
            if any(item.available and item.language in self._config.languages for item in saved):
                return TaskResult(success=True, result=SubtitleResult(status="already_saved"))
            outcomes = await asyncio.gather(
                *(self._search(payload.metadata_id, source) for source in dict.fromkeys(self._config.sources))
            )
            failed = [error for _, error in outcomes if error is not None]
            if failed:
                return TaskResult(
                    success=False,
                    error="字幕来源不可用",
                    result=SubtitleResult(status="source_failed", failed_sources=failed),
                )
            candidates = {(item.source, item.key): item for rows, _ in outcomes for item in rows}
            preferred: list[SubtitleCandidate] = []
            for language in self._config.languages:
                preferred = [item for item in candidates.values() if item.language == language]
                if preferred:
                    break
            if not preferred:
                return TaskResult(success=True, result=SubtitleResult(status="not_found"))
            if len(preferred) != 1 or preferred[0].cd is not None:
                return TaskResult(success=True, result=SubtitleResult(status="selection_required"))
            source, key = preferred[0].source, preferred[0].key
        await self.report_progress(0, 1, "download")
        subtitle = await self._service.download(payload.metadata_id, source, key, generation=payload.generation)
        await self.report_progress(1, 1, "done")
        return TaskResult(success=True, result=SubtitleResult(status="saved", subtitle_id=subtitle.id))
