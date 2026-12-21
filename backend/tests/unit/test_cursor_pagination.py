from datetime import UTC, datetime
from uuid import uuid4

import pytest

from app.modules.eligibility.rules import decode_tender_cursor, encode_tender_cursor


def test_cursor_roundtrip() -> None:
    ts = datetime(2026, 12, 14, 18, 30, 0, tzinfo=UTC)
    uid = uuid4()
    encoded = encode_tender_cursor(ts, uid)
    decoded_ts, decoded_uid = decode_tender_cursor(encoded)
    assert decoded_ts == ts
    assert decoded_uid == uid


def test_invalid_cursor_raises_value_error() -> None:
    with pytest.raises(ValueError, match="Invalid pagination cursor"):
        decode_tender_cursor("not-a-valid-cursor!!!")
