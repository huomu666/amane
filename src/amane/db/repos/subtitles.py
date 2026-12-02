from sqlmodel import col, delete, select

from ..models import Metadata, Subtitle, SubtitleMedia
from .base import RepositoryMixinBase, acquire_write_lock


class SubtitlesRepoMixin(RepositoryMixinBase):
    async def allow_subtitle_selection(self, metadata_id: int, source: str, key: str) -> int:
        async with self._session() as session:
            await acquire_write_lock(session)
            statement = select(Subtitle).where(
                Subtitle.metadata_id == metadata_id, Subtitle.source == source, Subtitle.key == key
            )
            value = (await session.exec(statement)).first()
            if value is None:
                return 0
            value.generation += 1
            session.add(value)
            await session.commit()
            return value.generation

    async def list_subtitles(self, metadata_id: int | None = None) -> list[Subtitle]:
        async with self._session() as session:
            statement = select(Subtitle).where(col(Subtitle.deleted).is_(False))
            if metadata_id is not None:
                statement = statement.where(Subtitle.metadata_id == metadata_id)
            return list((await session.exec(statement)).all())

    async def get_subtitle(self, subtitle_id: int) -> Subtitle | None:
        async with self._session() as session:
            return await session.get(Subtitle, subtitle_id)

    async def save_subtitle(self, value: Subtitle, expected_generation: int | None = None) -> Subtitle:
        async with self._session() as session:
            await acquire_write_lock(session)
            if await session.get(Metadata, value.metadata_id) is None:
                raise ValueError("影片已删除")
            existing = (
                await session.exec(
                    select(Subtitle).where(
                        Subtitle.metadata_id == value.metadata_id,
                        Subtitle.source == value.source,
                        Subtitle.key == value.key,
                    )
                )
            ).first()
            if existing is not None:
                if expected_generation is not None and expected_generation != existing.generation:
                    raise ValueError("字幕选择已失效")
                if existing.deleted and expected_generation is None:
                    raise ValueError("字幕选择已删除，请重新选择")
                existing.deleted = False
                existing.original_locator = value.original_locator
                existing.normalized_locator = value.normalized_locator
                value = existing
            session.add(value)
            await session.commit()
            await session.refresh(value)
            return value

    async def delete_subtitle(self, subtitle_id: int) -> None:
        async with self._session() as session:
            value = await session.get(Subtitle, subtitle_id)
            if value is not None:
                value.deleted = True
                value.generation += 1
                session.add(value)
                await session.exec(delete(SubtitleMedia).where(col(SubtitleMedia.subtitle_id) == subtitle_id))
                await session.commit()

    async def subtitle_media_ids(self, subtitle_id: int) -> list[int]:
        async with self._session() as session:
            return list(
                (
                    await session.exec(
                        select(SubtitleMedia.media_file_id).where(col(SubtitleMedia.subtitle_id) == subtitle_id)
                    )
                ).all()
            )

    async def pair_subtitle_media(self, subtitle_id: int, media_file_ids: list[int]) -> None:
        async with self._session() as session:
            await session.exec(delete(SubtitleMedia).where(col(SubtitleMedia.subtitle_id) == subtitle_id))
            for media_file_id in set(media_file_ids):
                session.add(SubtitleMedia(subtitle_id=subtitle_id, media_file_id=media_file_id))
            await session.commit()

    async def subtitles_for_media(self, media_file_id: int) -> list[Subtitle]:
        async with self._session() as session:
            statement = (
                select(Subtitle)
                .join(SubtitleMedia)
                .where(SubtitleMedia.media_file_id == media_file_id, col(Subtitle.deleted).is_(False))
            )
            return list((await session.exec(statement)).all())
