import pytest
from fastapi import HTTPException

from app.auth.deps import require_permission
from app.core.config import settings


@pytest.mark.parametrize("is_admin", ["yes", "no"])
def test_settings_lock_blocks_even_users_with_permission(monkeypatch, is_admin):
    monkeypatch.setattr(settings, "settings_enabled", False)
    user = {"is_admin": is_admin, "permissions": {"settings.manage"}}
    with pytest.raises(HTTPException) as error:
        require_permission("settings.manage")(user)
    assert error.value.status_code == 403


def test_reopening_preserves_normal_permission_checks(monkeypatch):
    monkeypatch.setattr(settings, "settings_enabled", True)
    user = {"permissions": {"settings.manage"}}
    assert require_permission("settings.manage")(user) is user
    with pytest.raises(HTTPException):
        require_permission("settings.manage")({"permissions": set()})


def test_lock_does_not_block_other_features(monkeypatch):
    monkeypatch.setattr(settings, "settings_enabled", False)
    user = {"permissions": {"invoice.view"}}
    assert require_permission("invoice.view")(user) is user
