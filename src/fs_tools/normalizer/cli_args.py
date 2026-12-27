"""Общие CLI-аргументы режима нормализации.

Единый источник определения normalizer-флагов для `fs-normalizer` и диспетчера
`fs-tools`, чтобы набор аргументов и проброс в runner не расходились.
"""
from __future__ import annotations

import argparse

from ..shared.cli import base_argv


def add_normalizer_argument(parser: argparse.ArgumentParser) -> None:
    """Добавить флаги режима нормализации в переданный parser."""
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Показать план нормализации без переименования объектов.",
    )
    parser.add_argument(
        "--apply-root",
        metavar="PATH",
        help=(
            "Корень нормализации при использовании -c/--config: конфиг читается из --config, "
            "а обрабатывается указанный каталог."
        ),
    )


def normalizer_argv_from_namespace(args: argparse.Namespace) -> list[str]:
    """Восстановить argv режима нормализации из флагов диспетчера."""
    argv = base_argv(args)
    if args.apply_root:
        argv = argv + ["--apply-root", args.apply_root]
    if args.dry_run:
        argv.append("--dry-run")
    return argv
