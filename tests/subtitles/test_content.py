import pytest

from amane.subtitles.content import normalize_subtitle


@pytest.mark.parametrize("encoding", ["utf-8-sig", "utf-16", "gb18030"])
def test_normalize_subtitle_encodings(encoding: str) -> None:
    text = "1\r\n00:00:01,000 --> 00:00:02,000\r\n字幕\r\n"
    assert normalize_subtitle(text.encode(encoding), "srt") == text.replace("\r\n", "\n").encode()


@pytest.mark.parametrize(
    "text,format",
    [
        ("", "srt"),
        ("<html>error</html>", "srt"),
        ("00:00:03,000 --> 00:00:02,000\ntext", "srt"),
        ("00:62:01,000 --> 00:62:02,000\ntext", "srt"),
        ("00:00:01,000 --> invalid\ntext", "srt"),
        ("00:00:01.000 --> 00:00:02.000\ntext", "vtt"),
        ("[Events]\nFormat: Layer, Start, End, Text", "ass"),
        ("text", "sub"),
        ("[Events]\nFormat: Layer, Start, End, Text\nDialogue: 0,0:00:nan,0:00:02,text", "ass"),
    ],
)
def test_reject_invalid_subtitles(text: str, format: str) -> None:
    with pytest.raises(ValueError):
        normalize_subtitle(text.encode(), format)
