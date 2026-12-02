from unittest.mock import AsyncMock

import pytest

from amane.net.errors import SourceError
from amane.subtitles.sources import SubtitleCatSource, XunleiSource


@pytest.mark.asyncio
async def test_xunlei_filters_mismatches_and_preserves_unknown_language() -> None:
    client = AsyncMock()
    client.get_json.return_value = {
        "code": 0,
        "data": [
            {
                "name": "SSNI-497.srt",
                "url": "https://example.com/1",
                "ext": "srt",
                "cid": "a",
                "languages": ["简体"],
                "duration": 10000,
            },
            {"name": "SSNI-497.srt", "url": "https://example.com/1", "ext": "srt", "cid": "a"},
            {"name": "SSNI-497.ass", "url": "https://example.com/2", "ext": "ass", "cid": "b"},
            {"name": "SSNI-4970.srt", "url": "https://example.com/3", "ext": "srt"},
            {"name": "SSNI-497.exe", "url": "https://example.com/4", "ext": "exe"},
        ],
    }
    result = await XunleiSource(client).search("SSNI-497")
    assert [(x.key, x.language, x.duration_seconds) for x in result] == [("a", "zh-CN", 10), ("b", None, None)]


@pytest.mark.asyncio
async def test_xunlei_reports_api_error() -> None:
    client = AsyncMock()
    client.get_json.return_value = {"code": 1}
    with pytest.raises(SourceError):
        await XunleiSource(client).search("SSNI-497")


@pytest.mark.asyncio
async def test_subtitlecat_uses_matching_details_and_download_links() -> None:
    client = AsyncMock()
    client.get_html.side_effect = [
        '<table><tbody><tr><td><a href="subs/1/SSNI-497.html">SSNI-497</a></td></tr>'
        '<tr><td><a href="subs/2/SSNI-4970.html">SSNI-4970</a></td></tr></tbody></table>',
        '<h2>All language subtitles for SSNI-497</h2><a id="download_zh-CN" href="/subs/1/SSNI-497-zh-CN.srt">Download</a>'
        '<a id="download_en" href="https://other.example/1.srt">Download</a>'
        '<button id="translate_zh-TW">Translate</button>',
    ]
    result = await SubtitleCatSource(client).search("SSNI-497")
    assert [(x.name, x.language, x.url) for x in result] == [
        ("SSNI-497", "zh-CN", "https://www.subtitlecat.com/subs/1/SSNI-497-zh-CN.srt")
    ]
    assert client.get_html.await_count == 2
