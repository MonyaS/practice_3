"""Stable one-line log events for Kibana alerting: `MARKER key=value ...`.

The marker (RAG_HEARTBEAT, RAG_ALERT <event>, RAG_SEARCH_ERROR, ...) is what alert rules
match on, so do not rename markers or keys without telling DevOps."""

MAX_VALUE_LENGTH = 200


def _value(value) -> str:
    if value is None:
        return "na"
    text_value = " ".join(str(value).split())[:MAX_VALUE_LENGTH]
    if not text_value or any(ch in text_value for ch in ' "='):
        return '"' + text_value.replace('"', "'") + '"'
    return text_value


def line(marker: str, **fields) -> str:
    """`MARKER key=value ...`; values with spaces are double-quoted, newlines collapsed,
    long values cut to MAX_VALUE_LENGTH, None shown as `na`."""
    return " ".join([marker, *(f"{key}={_value(value)}" for key, value in fields.items())])
