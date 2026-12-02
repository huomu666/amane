from typing import Literal

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from ...db.models import TaskType
from ...handlers.models import SubtitlePayload
from ...net.errors import SourceError
from ...subtitles.service import SavedSubtitle, SubtitleService
from ...subtitles.sources import SubtitleCandidate
from ...utils.model import to_resp
from ..deps import RepoDep, RuntimeDep
from ..models import TaskResponse

router = APIRouter(prefix="/metadata/{metadata_id}/subtitles", tags=["subtitles"])


def _service(runtime: RuntimeDep) -> SubtitleService:
    return SubtitleService(
        runtime.repo, runtime.resource_store, runtime.http_client, runtime.web_client, runtime.config.hot.subtitles
    )


class SubtitleDownloadRequest(BaseModel):
    source: Literal["xunlei", "subtitlecat"]
    key: str = Field(min_length=1, max_length=4096)


class SubtitlePairRequest(BaseModel):
    media_file_ids: list[int] = Field(max_length=1000)


@router.get("")
async def list_subtitles(metadata_id: int, runtime: RuntimeDep) -> list[SavedSubtitle]:
    return await _service(runtime).list_saved(metadata_id)


@router.get("/search")
async def search_subtitles(
    metadata_id: int, source: Literal["xunlei", "subtitlecat"], runtime: RuntimeDep
) -> list[SubtitleCandidate]:
    try:
        return await _service(runtime).search(metadata_id, source)
    except ValueError as error:
        raise HTTPException(422, str(error)) from error
    except SourceError as error:
        raise HTTPException(502, "字幕来源暂时不可用") from error


@router.post("/tasks")
async def create_subtitle_task(
    metadata_id: int, request: SubtitleDownloadRequest, runtime: RuntimeDep, repo: RepoDep
) -> TaskResponse:
    if await repo.get_metadata(metadata_id) is None:
        raise HTTPException(404, "影片不存在")
    if request.source not in runtime.config.hot.subtitles.sources:
        raise HTTPException(422, "字幕来源未启用")
    async with runtime.resource_store.reference_guard:
        generation = await repo.allow_subtitle_selection(metadata_id, request.source, request.key)
    task = await repo.create_task(
        TaskType.SUBTITLE,
        payload=SubtitlePayload(
            metadata_id=metadata_id, source=request.source, key=request.key, generation=generation
        ).model_dump(mode="json"),
    )
    return to_resp(TaskResponse, task)


@router.get("/{subtitle_id}/file")
async def download_subtitle_file(metadata_id: int, subtitle_id: int, runtime: RuntimeDep) -> FileResponse:
    service = _service(runtime)
    try:
        subtitle = await service.require(metadata_id, subtitle_id)
        path = await service.read(metadata_id, subtitle_id)
    except ValueError as error:
        raise HTTPException(404, str(error)) from error
    return FileResponse(
        path,
        filename=f"subtitle-{subtitle.id}.{subtitle.language or 'und'}.{subtitle.format}",
        media_type="application/octet-stream",
    )


@router.delete("/{subtitle_id}", status_code=204)
async def delete_subtitle(metadata_id: int, subtitle_id: int, runtime: RuntimeDep) -> None:
    try:
        await _service(runtime).delete(metadata_id, subtitle_id)
    except ValueError as error:
        raise HTTPException(404, str(error)) from error


@router.put("/{subtitle_id}/media", status_code=204)
async def pair_subtitle_media(
    metadata_id: int, subtitle_id: int, request: SubtitlePairRequest, runtime: RuntimeDep
) -> None:
    try:
        await _service(runtime).pair(metadata_id, subtitle_id, request.media_file_ids)
    except ValueError as error:
        raise HTTPException(422, str(error)) from error
