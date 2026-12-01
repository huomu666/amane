"""播放源打包加载、文件可用性与 Jellyfin 番号匹配契约."""

from pathlib import Path
from unittest.mock import AsyncMock

import pytest
from pydantic import ValidationError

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
    UpstreamPlaybackTarget,
)
from amane.plugins.packaging import load_plugin


@pytest.mark.asyncio
async def test_nas_playback(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    loaded = load_plugin("test_randomplay", Path("resources/plugins/nas-playback"))
    plugin = loaded.plugin
    assert isinstance(plugin, PlaybackPlugin)
    web = WebClient(limiters=RateLimiters())
    http = HttpClient(web)
    context = PluginContext(source_id=loaded.descriptor.id, http_client=http, web_client=web, data_dir=tmp_path)
    config = plugin.configuration_model().model_validate({})
    provider = plugin.build_playback(context, config)
    try:
        with pytest.raises(ValidationError):
            plugin.configuration_model().model_validate({"jellyfin_url": "ftp://nas"})
        with pytest.raises(SourceError, match="没有已入库文件"):
            await provider.probe(PlaybackQuery(metadata_id=1, number="TEST-001"))
        with pytest.raises(SourceError, match="番号为空"):
            await provider.probe(PlaybackQuery(metadata_id=1, number=""))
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
            target = await provider.resolve(query)
            assert isinstance(target, FilePlaybackTarget)
            assert target.path == path
        query = PlaybackQuery(metadata_id=1, number="TEST-001", selected_key="unknown")
        with pytest.raises(SourceError, match="未知"):
            await provider.resolve(query)
        response = {
            "Items": [{"Id": "a" * 32, "Name": "TEST-001 movie"}, {"Id": "b" * 32, "Name": "TEST-0010 movie"}],
            "TotalRecordCount": 2,
        }
        get_json = AsyncMock(return_value=response)
        monkeypatch.setattr(http, "get_json", get_json)
        config = plugin.configuration_model().model_validate(
            {"jellyfin_url": "http://jellyfin.test", "api_key": "secret"}
        )
        provider = plugin.build_playback(context, config)
        query = PlaybackQuery(metadata_id=1, number="TEST-001")
        (offer,) = await provider.probe(query)
        assert offer.name == "TEST-001 movie"
        target = await provider.resolve(query.model_copy(update={"selected_key": offer.key}))
        assert isinstance(target, UpstreamPlaybackTarget)
        assert target.url == f"http://jellyfin.test/Videos/{'a' * 32}/stream?Static=true"
        assert target.headers["Authorization"].startswith('MediaBrowser Token="secret"')
        assert "secret" not in get_json.call_args.args[0]
    finally:
        await web.close()
