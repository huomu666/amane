from pathlib import Path
from unittest.mock import AsyncMock

import pytest

from amane.config import SubtitleConfig
from amane.db.models import MediaFile
from amane.db.repository import Repository
from amane.media.resource_store import ResourceStore
from amane.subtitles.service import SubtitleService


@pytest.mark.asyncio
async def test_download_rejects_stale_candidate_without_downloading() -> None:
    repo = AsyncMock()
    repo.get_metadata.return_value.number = "SSNI-497"
    client = AsyncMock()
    client.get_json.return_value = {"code": 0, "data": []}
    store = AsyncMock()
    service = SubtitleService(repo, store, client, AsyncMock(), SubtitleConfig())
    with pytest.raises(ValueError, match="失效"):
        await service.download(1, "xunlei", "missing")
    store.acquire.assert_not_awaited()


@pytest.mark.asyncio
async def test_pair_rejects_files_of_another_movie() -> None:
    repo = AsyncMock()
    repo.get_subtitle.return_value.metadata_id = 1
    repo.get_subtitle.return_value.deleted = False
    repo.list_media_files.return_value = [MediaFile(path="/tmp/test.mp4", library_id=1, metadata_id=2)]
    service = SubtitleService(repo, AsyncMock(), AsyncMock(), AsyncMock(), SubtitleConfig())
    with pytest.raises(ValueError, match="不属于"):
        await service.pair(1, 1, [5])
    repo.pair_subtitle_media.assert_not_awaited()


@pytest.mark.asyncio
@pytest.mark.parametrize("valid", [True, False])
async def test_download_without_media_file_validates_before_persisting(
    repo: Repository,
    resource_store: ResourceStore,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    valid: bool,
) -> None:
    metadata = await repo.upsert_metadata("SSNI-497")
    assert metadata.id is not None
    original = tmp_path / "subtitle.srt"
    original.write_bytes(b"1\n00:00:01,000 --> 00:00:02,000\nTest\n" if valid else b"<html>Error</html>")
    monkeypatch.setattr(resource_store, "acquire", AsyncMock(return_value=original))
    client = AsyncMock()
    client.get_json.return_value = {
        "code": 0,
        "data": [{"cid": "a", "name": "SSNI-497.srt", "ext": "srt", "url": "https://example.com/a.srt"}],
    }
    service = SubtitleService(repo, resource_store, client, AsyncMock(), SubtitleConfig())
    if not valid:
        with pytest.raises(ValueError, match="不是字幕"):
            await service.download(metadata.id, "xunlei", "a")
        assert await repo.list_subtitles(metadata.id) == []
        return
    saved = await service.download(metadata.id, "xunlei", "a")
    assert saved.id is not None
    assert (await service.read(metadata.id, saved.id)).read_bytes() == original.read_bytes()
    assert await repo.subtitle_media_ids(saved.id) == []
