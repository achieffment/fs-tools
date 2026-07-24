"""Тесты общего объявления и проброса CLI-флагов sync."""
from __future__ import annotations

import argparse

from fs_tools.shared.cli import add_config_argument
from fs_tools.syncher.cli_args import add_syncher_argument, syncher_argv_from_namespace


def _parser() -> argparse.ArgumentParser:
    """Вспомогательная функция для теста (path + --config + флаги режима)."""
    parser = argparse.ArgumentParser()
    parser.add_argument("path", nargs="?")
    add_config_argument(parser)
    add_syncher_argument(parser)
    return parser


def test_sync_argv_full_flags() -> None:
    """Проверяет сценарий: sync argv full flags."""
    args = _parser().parse_args(
        [
            "/tmp/root",
            "--profile",
            "site",
            "--profile",
            "vault",
            "--all",
            "--dry-run",
            "--force-delete",
        ]
    )
    assert syncher_argv_from_namespace(args) == [
        "/tmp/root",
        "--profile",
        "site",
        "--profile",
        "vault",
        "--all",
        "--dry-run",
        "--force-delete",
    ]


def test_sync_argv_without_path_and_flags() -> None:
    """Проверяет сценарий: sync argv without path and flags."""
    args = _parser().parse_args([])
    assert not syncher_argv_from_namespace(args)


def test_sync_argv_with_config() -> None:
    """--config пробрасывается диспетчером в argv режима синхронизации."""
    args = _parser().parse_args(["-c", "/tmp/prod.fs-syncher.toml", "--profile", "site"])
    assert syncher_argv_from_namespace(args) == [
        "--config",
        "/tmp/prod.fs-syncher.toml",
        "--profile",
        "site",
    ]
