"""Тесты общего объявления CLI-флагов normalizer."""
import argparse

from fs_tools.normalizer.cli_args import (
    add_normalizer_argument,
    normalizer_argv_from_namespace,
)
from fs_tools.shared.cli import add_config_argument


def _parser() -> argparse.ArgumentParser:
    """Вспомогательная функция для теста (path + --config + флаги режима)."""
    parser = argparse.ArgumentParser()
    parser.add_argument("path", nargs="?")
    add_config_argument(parser)
    add_normalizer_argument(parser)
    return parser


def test_normalizer_argv_with_dry_run() -> None:
    """Проверяет сценарий: normalizer argv with dry run."""
    args = _parser().parse_args(["/tmp/demo", "--dry-run"])
    assert normalizer_argv_from_namespace(args) == ["/tmp/demo", "--dry-run"]


def test_normalizer_argv_without_flags() -> None:
    """Проверяет сценарий: normalizer argv without flags."""
    args = _parser().parse_args([])
    assert not normalizer_argv_from_namespace(args)


def test_normalizer_argv_with_config() -> None:
    """--config пробрасывается диспетчером в argv режима нормализации."""
    args = _parser().parse_args(["-c", "/tmp/my.fs-normalizer", "--dry-run"])
    assert normalizer_argv_from_namespace(args) == [
        "--config",
        "/tmp/my.fs-normalizer",
        "--dry-run",
    ]


def test_normalizer_argv_with_apply_root() -> None:
    """--apply-root пробрасывается диспетчером в argv режима нормализации."""
    args = _parser().parse_args(
        ["-c", "/tmp/my.fs-normalizer", "--apply-root", "/tmp/GDrive", "--dry-run"]
    )
    assert normalizer_argv_from_namespace(args) == [
        "--config",
        "/tmp/my.fs-normalizer",
        "--apply-root",
        "/tmp/GDrive",
        "--dry-run",
    ]
