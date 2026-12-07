"""Unit tests for apps/ai_agent/attachments.py.

No network and no file-server client: the client is created lazily, so the pure
helpers are importable on their own. Only those are covered here — downloading is
exercised by the integration run described in the MR.
"""
import pytest

from apps.ai_agent.attachments import (
    attachments_to_content_blocks,
    attachments_to_files_data,
    extract_text,
    frames_timeline,
)

FRAMES = [
    {"file_url": "https://fs1-dev.itstep.org/api/v1/files/AAA", "mime_type": "image/jpeg",
     "detail": "low", "meta": {"t": 0}},
    {"file_url": "https://fs1-dev.itstep.org/api/v1/files/BBB", "mime_type": "image/jpeg",
     "detail": "low", "meta": {"t": 60}},
]


class TestFilesData:
    def test_links_are_passed_through(self):
        files_data = attachments_to_files_data(FRAMES)

        assert len(files_data) == 2
        assert files_data[0]["file_url"] == FRAMES[0]["file_url"]
        assert files_data[1]["meta"]["t"] == 60

    def test_file_search_attachments_are_dropped(self):
        """A file_id attachment belongs to file_search and means nothing to a provider."""
        files_data = attachments_to_files_data(FRAMES + [{"file_id": "file_1", "tools": ["file_search"]}])

        assert len(files_data) == 2
        assert all("file_id" not in item for item in files_data)

    @pytest.mark.parametrize("value", [None, [], [{}], ["not a dict"]])
    def test_nothing_to_send(self, value):
        assert attachments_to_files_data(value) == []

    def test_absent_keys_are_not_invented(self):
        files_data = attachments_to_files_data([{"file_url": "https://fs/X"}])

        assert files_data == [{"file_url": "https://fs/X"}]


class TestFramesTimeline:
    """The model never sees our JSON — only images and text. Without this line it
    cannot map a frame to a transcript timecode and starts inferring the event
    duration from the number of frames."""

    def test_timeline_lists_every_frame(self):
        timeline = frames_timeline(FRAMES)

        assert "Кадрів: 2" in timeline
        assert "1→0:00" in timeline
        assert "2→1:00" in timeline

    def test_step_is_reported(self):
        assert "≈60 с" in frames_timeline(FRAMES)

    def test_out_of_order_frames_are_sorted(self):
        timeline = frames_timeline(list(reversed(FRAMES)))

        assert timeline.index("1→0:00") < timeline.index("2→1:00")

    def test_no_seconds_gives_empty_string(self):
        assert frames_timeline([{"file_url": "https://fs/X"}]) == ""
        assert frames_timeline(None) == ""

    def test_single_frame_has_no_step(self):
        assert "≈" not in frames_timeline([FRAMES[0]])


class TestContentBlocks:
    def test_no_attachments_returns_text_unchanged(self):
        assert attachments_to_content_blocks("текст", None) == "текст"
        assert attachments_to_content_blocks("текст", []) == "текст"

    def test_ready_base64_is_used_without_download(self):
        blocks = attachments_to_content_blocks("текст", [
            {"base64": "aGk=", "mime_type": "image/png", "detail": "low", "meta": {"t": 30}},
        ])

        assert blocks[0]["image_url"]["url"] == "data:image/png;base64,aGk="
        assert blocks[0]["image_url"]["detail"] == "low"

    def test_images_come_before_text(self):
        """The order recommended by the providers' vision docs."""
        blocks = attachments_to_content_blocks("текст", [{"base64": "aGk="}])

        assert blocks[0]["type"] == "image_url"
        assert blocks[-1]["type"] == "text"

    def test_timeline_is_appended_to_text(self):
        blocks = attachments_to_content_blocks("текст", [{"base64": "aGk=", "meta": {"t": 120}}])

        assert "текст" in blocks[-1]["text"]
        assert "1→2:00" in blocks[-1]["text"]


class TestExtractText:
    """user_input must stay a string: it feeds a ChatPromptTemplate ("{input}"), and a
    block list put there would be stringified, silently dropping the images."""

    def test_string_passes_through(self):
        assert extract_text("просто текст") == "просто текст"

    def test_text_block_is_extracted(self):
        blocks = [
            {"type": "image_url", "image_url": {"url": "data:image/png;base64,aGk="}},
            {"type": "text", "text": "питання"},
        ]

        assert extract_text(blocks) == "питання"

    def test_empty_content(self):
        assert extract_text([]) == ""
        assert extract_text(None) == ""
