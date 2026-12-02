import pytest

from amane.db.models import Subtitle
from amane.db.repository import Repository


def _subtitle(metadata_id: int) -> Subtitle:
    return Subtitle(
        metadata_id=metadata_id,
        source="xunlei",
        key="a",
        name="SSNI-497",
        format="srt",
        original_locator="https://example.com/a.srt",
        normalized_locator="derived:a",
    )


@pytest.mark.asyncio
async def test_saved_subtitle_is_idempotent_and_deleted_selection_cannot_return(repo: Repository) -> None:
    metadata = await repo.upsert_metadata("SSNI-497")
    assert metadata.id is not None
    first = await repo.save_subtitle(_subtitle(metadata.id), expected_generation=0)
    second = await repo.save_subtitle(_subtitle(metadata.id), expected_generation=0)
    assert first.id == second.id
    assert first.id is not None
    await repo.delete_subtitle(first.id)
    assert await repo.list_subtitles(metadata.id) == []
    with pytest.raises(ValueError, match="失效"):
        await repo.save_subtitle(_subtitle(metadata.id), expected_generation=0)
    with pytest.raises(ValueError, match="已删除"):
        await repo.save_subtitle(_subtitle(metadata.id))
    generation = await repo.allow_subtitle_selection(metadata.id, "xunlei", "a")
    assert generation > 0
    restored = await repo.save_subtitle(_subtitle(metadata.id), expected_generation=generation)
    assert restored.id == first.id
    assert not restored.deleted


@pytest.mark.asyncio
async def test_cannot_save_subtitle_for_deleted_movie(repo: Repository) -> None:
    with pytest.raises(ValueError, match="影片已删除"):
        await repo.save_subtitle(_subtitle(9999999))
