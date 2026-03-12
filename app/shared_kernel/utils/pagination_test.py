import pytest

from app.shared_kernel.utils.pagination import calculate_offset, decode_cursor, encode_cursor


def test_offset_first_page() -> None:
    assert calculate_offset(1, 10) == 0


def test_offset_second_page() -> None:
    assert calculate_offset(2, 10) == 10


def test_offset_third_page() -> None:
    assert calculate_offset(3, 25) == 50


def test_offset_invalid_page() -> None:
    with pytest.raises(ValueError):
        calculate_offset(0, 10)


def test_offset_invalid_page_size() -> None:
    with pytest.raises(ValueError):
        calculate_offset(1, 0)


def test_cursor_roundtrip() -> None:
    data = {"id": "abc", "created_at": "2024-01-01"}
    assert decode_cursor(encode_cursor(data)) == data


def test_cursor_empty_dict() -> None:
    assert decode_cursor(encode_cursor({})) == {}


def test_cursor_special_chars() -> None:
    data = {"value": "hello/world+foo=bar"}
    assert decode_cursor(encode_cursor(data)) == data
