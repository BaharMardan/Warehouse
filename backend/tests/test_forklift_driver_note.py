from unittest.mock import MagicMock
import pytest
from pydantic import ValidationError
from app.routers import tally_header as api


@pytest.mark.parametrize('name,expected', [('  راننده  ', 'راننده'), ('', None), (None, None)])
def test_optional_name_is_saved_and_can_be_cleared(monkeypatch, name, expected):
    conn = MagicMock()
    cur = conn.__enter__.return_value.cursor.return_value.__enter__.return_value
    monkeypatch.setattr(api, 'get_connection', lambda: conn)
    lock = MagicMock()
    monkeypatch.setattr(api.receipt_db, 'lock_tally', lock)
    assert api.set_forklift_driver(10, api.ForkliftDriverInput(name=name), {'id': 9}) == {'name': expected}
    lock.assert_called_once_with(cur, 10)
    assert cur.execute.call_args.args[1] == {'id': 10, 'actor': 9, 'name': expected}
    conn.__enter__.return_value.commit.assert_called_once()


def test_name_length_is_limited():
    with pytest.raises(ValidationError):
        api.ForkliftDriverInput(name='a' * 201)


def test_read_note_and_missing_tally(monkeypatch):
    from fastapi import HTTPException
    monkeypatch.setattr(api, 'fetch_one', lambda *a: {'name': None})
    assert api.get_forklift_driver(10) == {'name': None}
    monkeypatch.setattr(api, 'fetch_one', lambda *a: None)
    with pytest.raises(HTTPException) as exc:
        api.get_forklift_driver(10)
    assert exc.value.status_code == 404
