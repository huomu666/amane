from unittest.mock import AsyncMock

import pytest
from pydantic import ValidationError

from amane.config import SubtitleConfig
from amane.db.models import TaskType
from amane.db.repository import Repository
from amane.handlers import SubtitleHandler, SubtitlePayload
from amane.net.errors import FailureReason, SourceError
from amane.subtitles.sources import SubtitleCandidate


@pytest.mark.parametrize(
    "payload",
    [
        {"metadata_id": 1, "source": "xunlei"},
        {"metadata_id": 1, "key": "a"},
        {"metadata_id": 0},
        {"metadata_id": 1, "auto_metadata_id": 2},
    ],
)
def test_invalid_selection(payload: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        SubtitlePayload.model_validate(payload)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "count,language,cd,status",
    [
        (0, "zh-CN", None, "not_found"),
        (1, None, None, "not_found"),
        (1, "zh-CN", None, "saved"),
        (2, "zh-CN", None, "selection_required"),
        (1, "zh-CN", 1, "selection_required"),
    ],
)
async def test_automatic_selection(count: int, language: str | None, cd: int | None, status: str) -> None:
    service = AsyncMock()
    service.list.return_value = []
    service.search.return_value = [
        SubtitleCandidate(
            source="xunlei",
            key=str(i),
            name="SSIS-001",
            language=language,
            format="srt",
            cd=cd,
            url="https://example.com/sub.srt",
        )
        for i in range(count)
    ]
    service.download.return_value.id = 1
    result = await SubtitleHandler(service, SubtitleConfig(sources=["xunlei"])).handle(SubtitlePayload(metadata_id=1))
    assert result.result is not None and result.result.status == status
    assert service.download.await_count == (1 if status == "saved" else 0)


@pytest.mark.asyncio
async def test_source_failure_prevents_automatic_selection() -> None:
    service = AsyncMock()
    service.list.return_value = []
    service.search.side_effect = SourceError(FailureReason.NETWORK)
    result = await SubtitleHandler(service, SubtitleConfig(sources=["xunlei"])).handle(SubtitlePayload(metadata_id=1))
    assert not result.success
    assert result.result is not None and result.result.failed_sources == ["xunlei"]
    service.download.assert_not_awaited()


@pytest.mark.asyncio
async def test_automatic_tasks_merge_but_manual_selections_do_not(repo: Repository) -> None:

    automatic = SubtitlePayload(metadata_id=1, auto_metadata_id=1)
    first = await repo.create_task(TaskType.SUBTITLE, automatic)
    second = await repo.create_task(TaskType.SUBTITLE, automatic)
    assert first.id == second.id
    manual = SubtitlePayload(metadata_id=1, source="xunlei", key="a")
    third = await repo.create_task(TaskType.SUBTITLE, manual)
    fourth = await repo.create_task(TaskType.SUBTITLE, manual)
    assert third.id != fourth.id
