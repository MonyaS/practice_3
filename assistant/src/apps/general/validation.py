from __future__ import annotations


def merge_metadata(
    client: dict | None, stored: dict | None, reserved: tuple[str, ...]
) -> dict:
    """Client-supplied metadata without the reserved (internal) keys, plus the stored values of those keys.

    Reserved keys carry internal state (pending required_action, message type...): a client must be able
    neither to set them nor to erase them.
    """
    merged = {k: v for k, v in (client or {}).items() if k not in reserved}
    for key in reserved:
        if stored and key in stored:
            merged[key] = stored[key]
    return merged
