"""Тесты общего объявления и проброса CLI-флагов sync."""
from __future__ import annotations

import argparse

from fs_tools.shared.cli import add_config_argument
from fs_tools.syncher.cli_args import add_sync_argument, sync_argv_from_namespace


def _parser() -> argparse.ArgumentParser:
    """Вспомогательная функция для теста (path + --config + флаги режима)."""
    pars = argparse.ArgumentParser()
    pars.add_argument("path", nargs="?")
    add_config_argument(pars)
    add_sync_argument(pars)
    return pars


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
    assert sync_argv_from_namespace(args) == [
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
    assert not sync_argv_from_namespace(args)


def test_sync_argv_with_config() -> None:
    """--config пробрасывается диспетчером в argv режима синхронизации."""
    args = _parser().parse_args(["-c", "/tmp/prod.fs-syn.toml", "--profile", "site"])
    assert sync_argv_from_namespace(args) == [
        "--config",
        "/tmp/prod.fs-syn.toml",
        "--profile",
        "site",
    ]
