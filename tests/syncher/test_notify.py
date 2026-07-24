"""Тесты syncher.notify."""

import pytest

from fs_tools.syncher import notify


def test_notify_constants() -> None:
    """Проверяет env-ключи и таймаут модуля syncher.notify."""
    assert (notify.URL_KEY, notify.TOKEN_KEY, notify.TIMEOUT) == (
        "FSSYNCHER_WEBHOOK_URL",
        "FSSYNCHER_WEBHOOK_TOKEN",
        2.0,
    )


def test_notify_delegates_to_shared(monkeypatch: pytest.MonkeyPatch) -> None:
    """Проверяет, что обёртка вызывает shared.notify с корректными ключами."""
    called: dict[str, object] = {}

    def _fake_load(url_key: str, token_key: str) -> tuple[str, str]:
        called["load"] = (url_key, token_key)
        return ("https://example.com/hook", "token")

    def _fake_send(text: str, **kwargs: object) -> bool:
        called["send"] = (text, kwargs)
        return True

    monkeypatch.setattr(notify.shared_notify, "load_webhook_config", _fake_load)
    monkeypatch.setattr(notify.shared_notify, "send_webhook", _fake_send)

    assert notify.load_webhook_config() == ("https://example.com/hook", "token")
    assert notify.send_webhook("есть ошибки")
    assert called["load"] == (notify.URL_KEY, notify.TOKEN_KEY)
    text, kwargs = called["send"]
    assert text == "есть ошибки"
    assert kwargs["url_key"] == notify.URL_KEY
    assert kwargs["token_key"] == notify.TOKEN_KEY
