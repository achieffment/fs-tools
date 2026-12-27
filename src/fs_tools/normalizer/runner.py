"""Точка входа режима нормализации: main(argv) + run(root).

Верхнеуровневые импорты намеренно лёгкие (без `Unidecode`), чтобы команда `fs-normalizer`
и диспетчер импортировались без extra `normalizer`. Тяжёлые модули (правила тянут
`Unidecode`) импортируются внутри `run`; при отсутствии пакета — понятное сообщение
в `stderr`, а не трассировка.
"""
from __future__ import annotations

import argparse
import importlib
import sys
from pathlib import Path

from ..shared.cli import dispatch_run, make_parser, resolve_config_file, resolve_root
from .cli_args import add_normalizer_argument

_DESCRIPTION = (
    "Нормализатор имён файлов и папок (рекурсивно). Без аргумента каталог выбирается "
    "интерактивно (диалог проводника на Windows и в WSL, диалог macOS, либо ввод пути "
    "в терминале на обычном Linux). Каталог можно задать аргументом — без диалога."
)
_HEADER = "Выберите каталог для нормализации"
_PROMPT = "Укажите каталог для нормализации."


def _build_parser() -> argparse.ArgumentParser:
    parser = make_parser(
        _DESCRIPTION,
        prog="fs-normalizer",
        path_help="Каталог для нормализации. Если не задан — выбирается интерактивно.",
    )
    add_normalizer_argument(parser)
    return parser


def run(root: Path, *, dry_run: bool = False, config_path: Path | None = None) -> int:
    """Нормализует содержимое каталога. 0 — без реальных ошибок (безопасные конфликты
    входят сюда); 1 — режим недоступен (нет `Unidecode`) либо `.fs-normalizer` есть, но не
    удалось прочитать (фильтр не отключаем молча — прогон останавливается); 2 — часть
    os.rename упала с OSError.

    `config_path` (из `--config`) задаёт фильтр `.fs-normalizer` с произвольным именем; иначе
    он читается как `root/.fs-normalizer`.
    """
    try:
        ignore_mod = importlib.import_module(".ignore", __package__)
        load_fs_ignore = ignore_mod.load_fs_ignore
        FsIgnoreError = ignore_mod.FsIgnoreError
        FsNormalizer = importlib.import_module(".engine", __package__).FsNormalizer
        build_normalizer = importlib.import_module(".name", __package__).build_normalizer
        format_report = importlib.import_module(".report", __package__).format_report
        write_fs_log = importlib.import_module(".log", __package__).write_fs_log
    except ImportError as exc:
        sys.stderr.write(f"{exc}\n")
        return 1
    try:
        fs_ignore = load_fs_ignore(root, config_path=config_path)
    except FsIgnoreError as exc:
        sys.stderr.write(f"Ошибка: {exc}\n")
        return 1
    normalizer = FsNormalizer(build_normalizer(), fs_ignore)
    renamed, skipped = normalizer.apply(root, dry_run=dry_run, config_path=config_path)
    print(format_report(root, normalizer, renamed, skipped, dry_run=dry_run))
    mode = "dry-run" if dry_run else "production"
    # Журнал — вторичный артефакт: план/переименования уже вычислены, поэтому сбой
    # записи не роняем трейсбеком, а лишь предупреждаем. На код возврата это не влияет.
    try:
        log_root = config_path.parent if config_path is not None else root
        log_path = write_fs_log(log_root, normalizer.actions, tool="normalizer", mode=mode)
        print(f"Журнал: {log_path}")
    except OSError as exc:
        sys.stderr.write(f"Не удалось записать журнал .fs-log.log: {exc}\n")
    return 2 if normalizer.errors else 0


def main(argv: list[str] | None = None) -> int:
    """0 — прогон без реальных ошибок; 1 — каталог не выбран/не найден/не каталог
    (либо режим недоступен без `Unidecode`, либо `.fs-normalizer` не удалось прочитать);
    2 — часть os.rename упала с OSError.
    """
    args = _build_parser().parse_args(argv)
    if args.apply_root:
        root = resolve_root(args.apply_root)
        if root is None:
            return 1
        config_path = None
        if args.config:
            config_path = resolve_config_file(args.config)
            if config_path is None:
                return 1
        return run(root, dry_run=args.dry_run, config_path=config_path)

    def _run(root: Path, *, config_path: Path | None) -> int:
        return run(root, dry_run=args.dry_run, config_path=config_path)

    return dispatch_run(args, run=_run, header=_HEADER, prompt=_PROMPT)
