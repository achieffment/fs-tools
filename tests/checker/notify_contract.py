"""Общий контракт тестов checker/syncher notify."""
from __future__ import annotations

import logging
from types import ModuleType
from typing import Any

import pytest


def assert_notify_contract(
    monkeypatch: pytest.MonkeyPatch,
    module: ModuleType,
    *,
    url_key: str,
    token_key: str,
    logger_name: str,
) -> None:
    """Проверить ключи окружения и делегирование в shared.notify."""
    assert module.URL_KEY == url_key
    assert module.TOKEN_KEY == token_key

    captured: dict[str, Any] = {}

    def _fake_load(url_key: str, token_key: str) -> tuple[str, str]:
        captured["url_key"] = url_key
        captured["token_key"] = token_key
        return ("https://example.com/hook", "token")

    monkeypatch.setattr(module.shared_notify, "load_webhook_config", _fake_load)
    assert module.load_webhook_config() == ("https://example.com/hook", "token")
    assert captured == {"url_key": module.URL_KEY, "token_key": module.TOKEN_KEY}

    captured.clear()

    def _fake_send(
        text: str,
        *,
        url_key: str,
        token_key: str,
        logger: logging.Logger,
        timeout: float,
    ) -> bool:
        captured.update(
            text=text,
            url_key=url_key,
            token_key=token_key,
            logger_name=logger.name,
            timeout=timeout,
        )
        return True

    monkeypatch.setattr(module.shared_notify, "send_webhook", _fake_send)
    assert module.send_webhook("есть ошибки") is True
    assert captured == {
        "text": "есть ошибки",
        "url_key": module.URL_KEY,
        "token_key": module.TOKEN_KEY,
        "logger_name": logger_name,
        "timeout": module.TIMEOUT,
    }
