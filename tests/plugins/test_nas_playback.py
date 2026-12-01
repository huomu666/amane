"""播放源打包加载与文件可用性契约."""

from pathlib import Path

import pytest

from amane.crawlers.http import HttpClient
from amane.net.http import RateLimiters, WebClient
from amane.parsing import ContentType
from amane.plugin import (
    FilePlaybackTarget,
    PlaybackMediaFile,
    PlaybackPlugin,
    PlaybackQuery,
    PluginContext,
    SourceError,
)
from amane.plugins.packaging import load_plugin


@pytest.mark.asyncio
async def test_nas_playback(tmp_path: Path) -> None:
    loaded = load_plugin("test_randomplay", Path("resources/plugins/nas-playback"))
    plugin = loaded.plugin
    assert isinstance(plugin, PlaybackPlugin)
    web = WebClient(limiters=RateLimiters())
    http = HttpClient(web)
    context = PluginContext(source_id=loaded.descriptor.id, http_client=http, web_client=web, data_dir=tmp_path)
    config = plugin.configuration_model().model_validate({})
    provider = plugin.build_playback(context, config)
    try:
        with pytest.raises(SourceError, match="没有已入库文件"):
            await provider.probe(PlaybackQuery(metadata_id=1, number="TEST-001"))
        for filename, content, reason in [
            ("missing.mp4", None, "文件不可访问"),
            ("empty.mp4", b"", "文件为空"),
            ("valid.mp4", b"video", None),
        ]:
            path = tmp_path / filename
            if content is not None:
                path.write_bytes(content)
            query = PlaybackQuery(
                metadata_id=1,
                number="TEST-001",
                files=(PlaybackMediaFile(id=1, path=str(path), content_type=ContentType.CENSORED, library_id=1),),
            )
            (offer,) = await provider.probe(query)
            assert offer.unavailable == reason
            if reason is None:
                target = await provider.resolve(query)
                assert isinstance(target, FilePlaybackTarget)
                assert target.path == path
        query = PlaybackQuery(metadata_id=1, number="TEST-001", selected_key="unknown")
        with pytest.raises(SourceError, match="未知"):
            await provider.resolve(query)
    finally:
        await web.close()
