import { test } from "node:test";
import assert from "node:assert/strict";
import { clientPlaybackPath } from "../src/lib/media/external-player.ts";

test("maps complete directories and rejects unusable playlist paths", () => {
  for (const [path, server, client, expected] of [
    ["/media/ABC 123.mp4", "/media", "\\\\nas\\videos", "\\\\nas\\videos\\ABC 123.mp4"],
    ["/media2/a.mp4", "/media", "Z:\\", null],
    ["/media/a.mp4", "", "", null],
    ["C:\\videos\\a.mp4", "", "", "C:\\videos\\a.mp4"],
    ["/media/a\n.mp4", "/media", "Z:\\", null],
    ["/media/a.mp4", "/media/", "", null],
    ["/media/a.mp4", "/media/", "Z:\\", "Z:\\a.mp4"],
    ["/media/中文.mp4", "/media", "/mnt/videos", "/mnt/videos/中文.mp4"],
  ])
    assert.equal(clientPlaybackPath(path, server, client), expected);
});
