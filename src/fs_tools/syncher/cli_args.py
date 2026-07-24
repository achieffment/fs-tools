"""Общие CLI-аргументы режима синхронизации.

Единый источник определения sync-флагов для `fs-syncher` и диспетчера `fs-tools`,
чтобы набор аргументов и проброс в runner не расходились.
"""
from __future__ import annotations

import argparse

from ..shared.cli import base_argv


def add_syncher_argument(parser: argparse.ArgumentParser) -> None:
    """Добавить флаги режима синхронизации в переданный parser."""
    parser.add_argument(
        "--profile",
        action="append",
        metavar="NAME",
        help="Запустить только указанный профиль (флаг повторяемый).",
    )
    parser.add_argument(
        "--all",
        action="store_true",
        help="Явно запустить все профили (поведение по умолчанию).",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Показать план без передачи/удаления (приоритетнее dry_run профиля).",
    )
    parser.add_argument(
        "--force-delete",
        action="store_true",
        help="Снять защиту от массового удаления (delete-guard).",
    )
def syncher_argv_from_namespace(args: argparse.Namespace) -> list[str]:
    """Восстановить argv режима синхронизации из разобранных диспетчером флагов."""
    argv = base_argv(args)
    for name in args.profile or []:
        argv = argv + ["--profile", name]
    if args.all:
        argv.append("--all")
    if args.dry_run:
        argv.append("--dry-run")
    if args.force_delete:
        argv.append("--force-delete")
    return argv
