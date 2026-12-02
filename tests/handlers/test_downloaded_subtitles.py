from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from amane.config import HotSettings
from amane.db.models import Library, MediaFile, Metadata, Subtitle
from amane.enums import MoveMode
from amane.handlers.file import apply_file_operations, commit_organized_media_file, execute_file_operations
from amane.media import ResourceStore
from amane.organize import PlaceOutcome, resolve_paths
from amane.organize.subtitles import DownloadedSubtitleFile
from amane.parsing import parse_file_info

if TYPE_CHECKING:
    from amane.db.repository import Repository


@pytest.mark.asyncio
async def test_downloaded_subtitle_copy_and_conflicts(resource_store: ResourceStore, tmp_path: Path) -> None:
    cache = tmp_path / "cache.bin"
    cache.write_bytes(b"validated subtitle")
    for case, existing, conflict in [
        ("empty", None, False),
        ("identical", b"validated subtitle", False),
        ("occupied", b"user edited subtitle", True),
    ]:
        root = tmp_path / case
        root.mkdir()
        video = root / "MIDV-123.mp4"
        video.write_bytes(b"video")
        target = root / "MIDV-123.zh-CN.7.srt"
        if existing is not None:
            target.write_bytes(existing)
        library = Library(name="test", path=str(root), video_template="{raw_relpath}")
        metadata = Metadata(number="MIDV-123")
        info = parse_file_info(video)
        paths = resolve_paths(library, metadata, source_path=video, file_info=info)
        result = await execute_file_operations(
            MediaFile(path=str(video), library_id=1),
            metadata,
            paths,
            MoveMode.MOVE,
            resource_store,
            info,
            download_images=False,
            write_nfo=False,
            library=library,
            safe_dirs=None,
            downloaded_subtitles=[DownloadedSubtitleFile(cache, 7, "zh-CN", "srt")],
        )
        assert result.outcome is PlaceOutcome.PLACED
        assert bool(result.subtitle_conflicts) is conflict
        assert target.read_bytes() == (existing or b"validated subtitle")
        assert cache.read_bytes() == b"validated subtitle"


@pytest.mark.asyncio
async def test_downloaded_subtitles_keep_languages_and_versions(resource_store: ResourceStore, tmp_path: Path) -> None:
    video = tmp_path / "MIDV-123-CD2.mp4"
    video.write_bytes(b"video")
    sources: list[DownloadedSubtitleFile] = []
    for subtitle_id, language in [(1, "zh-CN"), (2, "zh-CN"), (3, None)]:
        source = tmp_path / f"cache-{subtitle_id}.bin"
        source.write_bytes(str(subtitle_id).encode())
        sources.append(DownloadedSubtitleFile(source, subtitle_id, language, "srt"))
    library = Library(
        name="test",
        path=str(tmp_path),
        video_template="{raw_relpath}",
        subtitle_template="{link_dir}/{raw_srt_name}.{ext}",
    )
    metadata = Metadata(number="MIDV-123")
    info = parse_file_info(video)
    result = await execute_file_operations(
        MediaFile(path=str(video), library_id=1),
        metadata,
        resolve_paths(library, metadata, source_path=video, file_info=info),
        MoveMode.MOVE,
        resource_store,
        info,
        download_images=False,
        write_nfo=False,
        library=library,
        safe_dirs=None,
        downloaded_subtitles=sources,
    )
    assert result.subtitle_conflicts == []
    assert {path.name for path in tmp_path.glob("*.srt")} == {
        "MIDV-123-CD2.zh-CN.1.srt",
        "MIDV-123-CD2.zh-CN.2.srt",
        "MIDV-123-CD2.und.3.srt",
    }


@pytest.mark.asyncio
async def test_organize_downloaded_subtitles_requires_media_pairing(
    repo: Repository, resource_store: ResourceStore, tmp_path: Path
) -> None:
    library = await repo.create_library(name="test", path=str(tmp_path), video_template="{raw_relpath}")
    metadata = await repo.upsert_metadata(number="MIDV-123")
    assert library.id is not None and metadata.id is not None

    async def produce(path: Path) -> bool:
        path.write_bytes(b"validated subtitle")
        return True

    resource = await resource_store.acquire_derived(
        "https://example.com/sub.srt", "subtitle", "utf8", produce, ext="srt"
    )
    assert resource is not None
    subtitle = await repo.save_subtitle(
        Subtitle(
            metadata_id=metadata.id,
            source="subtitlecat",
            key="candidate",
            name="MIDV-123",
            language="zh-CN",
            format="srt",
            original_locator=resource.url,
            normalized_locator=resource.url,
        )
    )
    assert subtitle.id is not None
    files: list[MediaFile] = []
    for cd in (1, 2):
        video = tmp_path / f"MIDV-123-CD{cd}.mp4"
        video.write_bytes(b"video")
        files.append(await repo.create_media_file(library.id, path=str(video), metadata_id=metadata.id))
    assert files[1].id is not None
    await repo.pair_subtitle_media(subtitle.id, [files[1].id])
    for media in files:
        result = await apply_file_operations(
            repo,
            media.id,
            metadata,
            HotSettings(),
            resource_store,
            write_nfo=False,
            safe_dirs=None,
        )
        assert result is not None and result.outcome is PlaceOutcome.PLACED
        assert result.dest is not None
        await commit_organized_media_file(repo, media, result.dest, tmp_path)
    assert {path.name for path in tmp_path.glob("*.srt")} == {f"MIDV-123-CD2.zh-CN.{subtitle.id}.srt"}
    assert resource_store.full_path(resource).read_bytes() == b"validated subtitle"
    refreshed = [await repo.get_media_file(media.id) for media in files if media.id is not None]
    assert [media.has_external_subtitle for media in refreshed if media is not None] == [False, True]
